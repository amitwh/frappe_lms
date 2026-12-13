# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt
"""The WhatsApp gateway client.

The gateway is `mcp-whatsapp-web` (Baileys) behind a token-checking proxy. It
speaks the MCP Streamable HTTP transport: `initialize`, then
`notifications/initialized`, then `tools/call` of `send_message`. The channel
is off unless `whatsapp_gateway_url` is set in the site config, so an estate
that has not deployed the gateway queues nothing and fails no job.

Only one function talks to the network (`_post`), which the tests replace.
Nothing here retries: the outbox owns attempts, spacing and the error text.
"""

import json

import frappe
import requests

from lms.lms.organisation_members import normalise_phone

# The gateway and the proxy in front of it are on the compose network; a hung
# connection must not hold the queue job.
REQUEST_TIMEOUT_SECONDS = 30
PROTOCOL_VERSION = "2025-03-26"


class WhatsAppError(Exception):
	"""The gateway refused or could not be reached; the text is its own words."""


def gateway_config() -> tuple[str, str]:
	url, token = frappe.conf.get("whatsapp_gateway_url"), frappe.conf.get("whatsapp_gateway_token")
	return (url or "").rstrip("/"), token or ""


def channel_enabled() -> bool:
	return bool(gateway_config()[0])


def send_text(phone: str, text: str) -> str:
	"""Send `text` to `phone`; returns the gateway's message id.

	Raises `WhatsAppError` when the channel is off, the number is not one, or
	the gateway refuses. A caller that must keep going catches it and records
	the reason on the outbox row.
	"""
	url, _ = gateway_config()
	if not url:
		raise WhatsAppError("The WhatsApp channel is off.")
	digits = normalise_phone(phone)
	if not digits:
		raise WhatsAppError("The recipient has no usable phone number.")

	session = None
	initialise = {
		"jsonrpc": "2.0",
		"id": 1,
		"method": "initialize",
		"params": {
			"protocolVersion": PROTOCOL_VERSION,
			"capabilities": {},
			"clientInfo": {"name": "cilms", "version": "1.0"},
		},
	}
	reply, session = _post(url, initialise)
	_error_or_raise(reply)

	# A notification has no id and no result; the gateway answers 202.
	_post(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session)

	call = {
		"jsonrpc": "2.0",
		"id": 2,
		"method": "tools/call",
		"params": {
			"name": "send_message",
			"arguments": {
				"recipient_jid": f"{digits}@s.whatsapp.net",
				"message": text,
			},
		},
	}
	reply, _ = _post(url, call, session)
	_error_or_raise(reply)

	result = reply.get("result") or {}
	content = result.get("content") or []
	words = content[0].get("text", "") if content else ""
	if result.get("isError"):
		raise WhatsAppError(words or "The gateway refused the message.")
	try:
		payload = json.loads(words)
	except (TypeError, ValueError):
		return ""
	return payload.get("messageId") or ""


def _error_or_raise(reply: dict) -> None:
	if reply.get("error"):
		error = reply["error"]
		raise WhatsAppError(error.get("message") or str(error))


def _post(url: str, payload: dict, session: str | None = None) -> tuple[dict, str | None]:
	"""One JSON-RPC POST to the gateway, returning the decoded reply and session.

	The transport may answer JSON or an SSE stream; both are decoded to a dict.
	"""
	_, token = gateway_config()
	headers = {
		"Content-Type": "application/json",
		"Accept": "application/json, text/event-stream",
	}
	if token:
		headers["Authorization"] = f"Bearer {token}"
	if session:
		headers["Mcp-Session-Id"] = session
		headers["MCP-Protocol-Version"] = PROTOCOL_VERSION
	try:
		response = requests.post(url, json=payload, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS)
	except requests.RequestException as error:
		raise WhatsAppError(f"Could not reach the WhatsApp gateway: {error}") from error
	if response.status_code >= 400:
		raise WhatsAppError(f"The WhatsApp gateway answered {response.status_code}: {response.text[:300]}")

	return _decode(response), response.headers.get("Mcp-Session-Id") or session


def _decode(response) -> dict:
	content_type = (response.headers.get("Content-Type") or "").lower()
	if "text/event-stream" in content_type:
		for line in (response.text or "").splitlines():
			if line.startswith("data:"):
				data = line[5:].strip()
				if data:
					try:
						return json.loads(data)
					except ValueError as error:
						raise WhatsAppError(f"The gateway sent unreadable data: {error}") from error
		return {}
	if not (response.text or "").strip():
		# notifications/initialized answers 202 with no body.
		return {}
	try:
		return response.json()
	except ValueError as error:
		raise WhatsAppError(f"The gateway sent unreadable JSON: {error}") from error
