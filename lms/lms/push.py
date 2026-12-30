"""Web push: the app's own notifications, delivered to a device that asked.

The browser names the address to send to, so only the push services browsers
actually use are accepted: otherwise the server could be pointed anywhere.
"""

import base64
import hashlib
import json
from urllib.parse import urlsplit

import frappe
from frappe import _
from frappe.utils import strip_html
from frappe.utils.synchronization import filelock

PUSH_HOSTS = (
	"fcm.googleapis.com",
	"updates.push.services.mozilla.com",
	".notify.windows.com",
	".push.apple.com",
)
MAX_DEVICES = 10
CONTACT = "mailto:noreply@concreteinfo.co.in"


def is_push_service(endpoint: str) -> bool:
	parts = urlsplit(endpoint)
	host = (parts.hostname or "").lower()
	if parts.scheme != "https" or parts.username or parts.port not in (None, 443):
		return False
	return any(host.endswith(h) if h.startswith(".") else host == h for h in PUSH_HOSTS)


def _b64(data: bytes) -> str:
	return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _keys() -> tuple[str, str]:
	"""The site's own signing pair, made the first time it is needed."""
	from frappe.utils.password import get_decrypted_password

	public = frappe.db.get_single_value("LMS Settings", "push_public_key")
	private = get_decrypted_password(
		"LMS Settings", "LMS Settings", "push_private_key", raise_exception=False
	)
	if public and private:
		return public, private
	# One pair per site, however many first visitors arrive together.
	with filelock("lms_push_keys"):
		return _make_keys()


def _make_keys() -> tuple[str, str]:
	from cryptography.hazmat.primitives import serialization
	from cryptography.hazmat.primitives.asymmetric import ec
	from frappe.utils.password import set_encrypted_password

	key = ec.generate_private_key(ec.SECP256R1())
	private = _b64(key.private_numbers().private_value.to_bytes(32, "big"))
	public = _b64(
		key.public_key().public_bytes(
			serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
		)
	)
	frappe.db.set_single_value("LMS Settings", "push_public_key", public, update_modified=False)
	set_encrypted_password("LMS Settings", "LMS Settings", private, "push_private_key")
	return public, private


@frappe.whitelist(methods=["POST"])
def get_public_key() -> str:
	return _keys()[0]


def _hash(endpoint: str) -> str:
	return hashlib.sha256(endpoint.encode()).hexdigest()


@frappe.whitelist(methods=["POST"])
def subscribe(endpoint: str, p256dh: str, auth: str) -> None:
	if not all(isinstance(v, str) and v for v in (endpoint, p256dh, auth)) or not is_push_service(endpoint):
		frappe.throw(_("This browser's push service is not supported."))
	user = frappe.session.user
	# A device belongs to whoever signed in on it last.
	frappe.db.delete("LMS Push Subscription", {"endpoint_hash": _hash(endpoint)})
	mine = frappe.get_all("LMS Push Subscription", {"member": user}, pluck="name", order_by="creation desc")
	for name in mine[MAX_DEVICES - 1 :]:
		frappe.db.delete("LMS Push Subscription", {"name": name})
	# nosemgrep: lms-unjustified-ignore-permissions - the caller registers their own device
	frappe.get_doc(
		{
			"doctype": "LMS Push Subscription",
			"member": user,
			"endpoint": endpoint,
			"endpoint_hash": _hash(endpoint),
			"p256dh": p256dh[:200],
			"auth": auth[:100],
		}
	).insert(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def unsubscribe(endpoint: str) -> None:
	frappe.db.delete(
		"LMS Push Subscription", {"endpoint_hash": _hash(str(endpoint)), "member": frappe.session.user}
	)


def on_notification(doc, method=None) -> None:
	"""Queue a push for a new in-app notification, if its reader has a device."""
	if not doc.for_user or not frappe.db.exists("LMS Push Subscription", {"member": doc.for_user}):
		return
	frappe.enqueue(
		send,
		queue="short",
		enqueue_after_commit=True,
		member=doc.for_user,
		body=strip_html(doc.subject or "")[:200],
		link=doc.link or "",
	)


def send(member: str, body: str, link: str = "") -> int:
	from pywebpush import WebPushException, webpush

	private = _keys()[1]
	# Only a path on this site is opened from a notification.
	url = link if link.startswith("/") and not link.startswith("//") else ""
	payload = json.dumps({"body": body, "url": url})
	sent = 0
	for row in frappe.get_all(
		"LMS Push Subscription", {"member": member}, ["name", "endpoint", "p256dh", "auth"]
	):
		if not is_push_service(row.endpoint):
			continue
		try:
			webpush(
				{"endpoint": row.endpoint, "keys": {"p256dh": row.p256dh, "auth": row.auth}},
				data=payload,
				vapid_private_key=private,
				vapid_claims={"sub": CONTACT},
				timeout=10,
				ttl=60 * 60 * 24,
			)
			sent += 1
		except WebPushException as error:
			status = getattr(error.response, "status_code", None)
			if status in (404, 410):
				# The browser has let this address go.
				frappe.db.delete("LMS Push Subscription", {"name": row.name})
			else:
				frappe.log_error(title="web-push", message=f"{member}: {status}")
	return sent
