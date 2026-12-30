import json
from unittest.mock import MagicMock, patch

import frappe
from pywebpush import WebPushException

from lms.lms import push
from lms.lms.test_helpers import BaseTestUtils

ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"


class TestPush(BaseTestUtils):
	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		self.user = self._create_user(f"push-{key}@example.com", "Pia", "Sen", ["LMS Student"]).name

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _subscribe(self, endpoint=ENDPOINT, user=None):
		frappe.set_user(user or self.user)
		try:
			push.subscribe(endpoint, "p256", "secret")
		finally:
			frappe.set_user("Administrator")

	def test_only_real_push_services_are_accepted(self):
		for good in (ENDPOINT, "https://web.push.apple.com/x", "https://db5p.notify.windows.com/w/?t=1"):
			self.assertTrue(push.is_push_service(good), good)
		for bad in (
			"http://fcm.googleapis.com/x",
			"https://169.254.169.254/latest",
			"https://fcm.googleapis.com.evil.com/x",
			"https://evilnotify.windows.com/x",
			"https://user@fcm.googleapis.com/x",
			"https://fcm.googleapis.com:8000/x",
		):
			self.assertFalse(push.is_push_service(bad), bad)
		self.assertRaises(frappe.ValidationError, self._subscribe, "https://10.0.0.1/x")

	def test_a_device_moves_to_whoever_signed_in_last(self):
		self._subscribe()
		self._subscribe(user="Administrator")
		self.assertEqual(
			frappe.get_all("LMS Push Subscription", {"endpoint": ENDPOINT}, pluck="member"), ["Administrator"]
		)

	def test_the_key_pair_is_kept(self):
		first = push.get_public_key()
		self.assertEqual(push.get_public_key(), first)
		self.assertGreater(len(first), 80)

	def test_it_sends_and_forgets_a_dead_address(self):
		self._subscribe()
		with patch("pywebpush.webpush") as webpush:
			self.assertEqual(push.send(self.user, "Hello", "//evil.com"), 1)
		self.assertEqual(json.loads(webpush.call_args.kwargs["data"]), {"body": "Hello", "url": ""})

		gone = WebPushException("gone", response=MagicMock(status_code=410))
		with patch("pywebpush.webpush", side_effect=gone):
			self.assertEqual(push.send(self.user, "Hello"), 0)
		self.assertFalse(frappe.db.exists("LMS Push Subscription", {"member": self.user}))
