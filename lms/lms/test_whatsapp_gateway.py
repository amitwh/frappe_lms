# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt

import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from lms.lms.whatsapp_gateway import WhatsAppError, channel_enabled, send_text


class TestWhatsAppGateway(IntegrationTestCase):
	"""The MCP handshake and the refusal paths. No test calls a real gateway."""

	def test_the_channel_is_off_without_a_url(self):
		with patch.dict(frappe.conf, {"whatsapp_gateway_url": ""}):
			self.assertFalse(channel_enabled())
			with self.assertRaises(WhatsAppError):
				send_text("919876543210", "hello")

	def test_send_text_initialises_and_calls_send_message(self):
		replies = [
			({"result": {"protocolVersion": "2025-03-26"}}, "session-1"),
			({}, "session-1"),
			(
				{"result": {"content": [{"type": "text", "text": json.dumps({"messageId": "gw-9"})}]}},
				"session-1",
			),
		]
		with (
			patch.dict(
				frappe.conf,
				{"whatsapp_gateway_url": "http://gateway:3000/mcp", "whatsapp_gateway_token": "t"},
			),
			patch("lms.lms.whatsapp_gateway._post", side_effect=replies) as post,
		):
			message_id = send_text("+91 98765 43210", "hello")

		self.assertEqual(message_id, "gw-9")
		methods = [call.args[1]["method"] for call in post.call_args_list]
		self.assertEqual(methods, ["initialize", "notifications/initialized", "tools/call"])
		arguments = post.call_args_list[2].args[1]["params"]["arguments"]
		self.assertEqual(arguments["recipient_jid"], "919876543210@s.whatsapp.net")
		self.assertEqual(arguments["message"], "hello")

	def test_a_gateway_error_is_raised_with_its_words(self):
		replies = [
			({"result": {}}, "session-1"),
			({}, "session-1"),
			({"result": {"isError": True, "content": [{"type": "text", "text": "Not linked"}]}}, "s"),
		]
		with (
			patch.dict(frappe.conf, {"whatsapp_gateway_url": "http://gateway/mcp"}),
			patch("lms.lms.whatsapp_gateway._post", side_effect=replies),
		):
			with self.assertRaises(WhatsAppError) as context:
				send_text("919876543210", "hello")
		self.assertIn("Not linked", str(context.exception))
