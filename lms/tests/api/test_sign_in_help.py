# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""What a failed password sign-in tells the learner and mails the account.

The sign-in is driven the way frappe's own auth tests drive it (a staged POST
to /api/method/login), with the hook called by hand so the wrapped `fail` is
exercised exactly as a real request would reach it. No mail goes out: the
helper is patched, and only the decision around it is checked.
"""

import json
from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe import _
from frappe.auth import CookieManager, LoginManager
from frappe.tests import IntegrationTestCase
from frappe.utils import get_url, now_datetime, set_request

from lms.lms.sign_in import SIGN_IN_HELP_MESSAGE, _intro, after_login_locked, before_login

# Three days, the System Setting that governs how long a reset link stays live.
LINK_EXPIRY_SECONDS = 3 * 24 * 3600


class TestSignInHelp(IntegrationTestCase):
	"""Every refused password attempt guides the learner; an account that holds
	no live setup link is mailed one, at most once per cooldown."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.password = "not-the-password-they-remember"
		cls.learner = cls._make_user(f"signin-learner-{hash}@example.com")
		cls.disabled = cls._make_user(f"signin-off-{hash}@example.com", enabled=False)

		cls.original_link_expiry = frappe.db.get_single_value(
			"System Settings", "reset_password_link_expiry_duration"
		)
		frappe.db.set_single_value(
			"System Settings", "reset_password_link_expiry_duration", LINK_EXPIRY_SECONDS
		)
		frappe.clear_cache(doctype="System Settings")
		frappe.db.commit()

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		for email in (cls.learner, cls.disabled):
			frappe.delete_doc("User", email, force=True)
		frappe.db.set_single_value(
			"System Settings", "reset_password_link_expiry_duration", cls.original_link_expiry
		)
		frappe.clear_cache(doctype="System Settings")
		frappe.local.request_ip = None
		frappe.form_dict.clear()
		frappe.local.response = frappe._dict()
		frappe.cache.delete_keys("lms.sign_in_help:*")
		frappe.db.commit()
		super().tearDownClass()

	def setUp(self):
		super().setUp()
		frappe.cache.delete_keys("lms.sign_in_help:*")
		self._stamp_reset_key(self.learner)
		frappe.set_user("Administrator")

	@classmethod
	def _make_user(cls, email, enabled=True):
		doc = frappe.new_doc("User")
		doc.update(
			{
				"email": email,
				"first_name": "Sign In",
				"enabled": 1 if enabled else 0,
				"user_type": "Website User",
				"send_welcome_email": False,
			}
		)
		doc.insert()
		doc.new_password = cls.password
		doc.save()
		return doc.name

	@classmethod
	def _stamp_reset_key(cls, email, age_seconds=None):
		"""Put the User's reset-key fields in a chosen state: no key, or a key
		generated `age_seconds` ago (frappe keeps one key per account)."""
		if age_seconds is None:
			frappe.db.set_value(
				"User", email, {"reset_password_key": "", "last_reset_password_key_generated_on": None}
			)
			return
		frappe.db.set_value(
			"User",
			email,
			{
				"reset_password_key": frappe.generate_hash(length=32),
				"last_reset_password_key_generated_on": now_datetime() - timedelta(seconds=age_seconds),
			},
		)

	def _clear_request_state(self, previous_manager):
		frappe.local.login_manager = previous_manager
		frappe.form_dict.clear()
		frappe.message_log.clear()
		frappe.local.response = frappe._dict()
		frappe.cache.delete_keys("lms.sign_in_help:*")
		frappe.set_user("Administrator")

	def _prepare_sign_in(self, email, password, ip="127.0.0.77"):
		"""Stage a request the way frappe's own auth tests do, and arm the hook
		on a manager that has not signed in."""
		set_request(method="POST", path="/api/method/login")
		frappe.form_dict.usr = email
		frappe.form_dict.pwd = password
		frappe.local.response = frappe._dict()
		frappe.local.request_ip = ip
		frappe.local.cookie_manager = CookieManager()
		manager = LoginManager.__new__(LoginManager)
		manager.user = None
		manager.info = None
		manager.full_name = None
		manager.user_type = None
		manager.resume = False
		self.addCleanup(self._clear_request_state, getattr(frappe.local, "login_manager", None))
		before_login(login_manager=manager)
		return manager

	def _failed_sign_in(self, email, password, ip="127.0.0.77"):
		manager = self._prepare_sign_in(email, password, ip=ip)
		with self.assertRaises(frappe.AuthenticationError):
			manager.login()
		return manager

	# A wrong password mails a fresh link
	# ----------------------------------

	def test_a_wrong_password_mails_the_account_a_setup_link(self):
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			self._failed_sign_in(self.learner, "not-it", ip="127.0.0.82")

		helper.assert_called_once()
		self.assertEqual(helper.call_args.kwargs["user_name"], self.learner)
		self.assertFalse(helper.call_args.kwargs["copy_owner"])
		self.assertEqual(frappe.local.response["message"], SIGN_IN_HELP_MESSAGE)
		entry = json.loads(json.dumps(frappe.message_log[-1]))
		self.assertEqual(entry["message"], SIGN_IN_HELP_MESSAGE)
		self.assertEqual(entry["title"], _("Sign-in"))
		# The sign-in page prints the entry in its banner; frappe's page script also shows
		# every server message, as a blocking dialog unless it is marked as a toast.
		self.assertEqual(entry["toast"], 1)
		self.assertTrue(frappe.cache.get_value(f"lms.sign_in_help:{self.learner}"))

	def test_a_second_failure_within_the_cooldown_mails_once(self):
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			self._failed_sign_in(self.learner, "not-it", ip="127.0.0.83")
			self._failed_sign_in(self.learner, "not-it", ip="127.0.0.83")

		helper.assert_called_once()
		self.assertEqual(frappe.local.response["message"], SIGN_IN_HELP_MESSAGE)

	def test_the_setup_mail_says_the_learner_is_signed_in_at_once(self):
		# Setting the password signs the learner in, so the mail no longer sends them to a
		# sign-in form afterwards; it still says where to sign in the next time.
		paragraph = _intro()
		self.assertIn("you are signed in as soon as it is set", paragraph)
		self.assertIn(f"{get_url().rstrip('/')}/lms", paragraph)
		self.assertIn("Next time, sign in", paragraph)

	# An account already holding a live link is not mailed (the key is singular)
	# --------------------------------------------------------------------------

	def test_an_account_still_holding_a_live_link_is_not_mailed(self):
		# The link may have gone out on WhatsApp, where mail does not arrive:
		# mailing a new one would silently kill it.
		self._stamp_reset_key(self.learner, age_seconds=3600)
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			self._failed_sign_in(self.learner, "not-it", ip="127.0.0.84")

		helper.assert_not_called()
		self.assertEqual(frappe.local.response["message"], SIGN_IN_HELP_MESSAGE)
		entry = json.loads(json.dumps(frappe.message_log[-1]))
		self.assertEqual(entry["message"], SIGN_IN_HELP_MESSAGE)

	def test_an_expired_link_is_replaced_with_a_fresh_mail(self):
		self._stamp_reset_key(self.learner, age_seconds=LINK_EXPIRY_SECONDS + 3600)
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			self._failed_sign_in(self.learner, "not-it", ip="127.0.0.85")

		helper.assert_called_once()
		self.assertEqual(helper.call_args.kwargs["user_name"], self.learner)

	# The message without a mail
	# --------------------------

	def test_an_unknown_email_gets_the_same_message_without_a_mail(self):
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			self._failed_sign_in("missing@example.invalid", "not-it", ip="127.0.0.86")

		helper.assert_not_called()
		self.assertEqual(frappe.local.response["message"], SIGN_IN_HELP_MESSAGE)
		entry = json.loads(json.dumps(frappe.message_log[-1]))
		self.assertEqual(entry["message"], SIGN_IN_HELP_MESSAGE)

	def test_a_disabled_account_is_left_without_a_mail(self):
		# No mail can go to a disabled account, and the framework's own word about a
		# switched-off account stays: it is the useful one, not "the password did not match".
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			self._failed_sign_in(self.disabled, self.password, ip="127.0.0.87")

		helper.assert_not_called()
		self.assertEqual(frappe.local.response["message"], "User disabled or missing")

	# The attempts that must stay untouched
	# -------------------------------------

	def test_an_empty_password_is_left_alone(self):
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			self._failed_sign_in(self.learner, "", ip="127.0.0.88")

		helper.assert_not_called()
		self.assertEqual(frappe.local.response["message"], _("Incomplete login details"))

	def test_a_correct_password_signs_in_without_a_mail(self):
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			manager = self._prepare_sign_in(self.learner, self.password, ip="127.0.0.89")
			manager.login()

		helper.assert_not_called()
		self.assertEqual(manager.user, self.learner)

	# The audit trail's sign-in lock mails the same way
	# -------------------------------------------------

	def test_after_login_locked_mails_only_a_keyless_account(self):
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			after_login_locked("missing@example.invalid")
		helper.assert_not_called()

		self._stamp_reset_key(self.learner, age_seconds=3600)
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			after_login_locked(self.learner)
		helper.assert_not_called()

		self._stamp_reset_key(self.learner)
		with patch("lms.lms.sign_in.send_password_setup_mail") as helper:
			after_login_locked(self.learner)
		helper.assert_called_once()
		self.assertEqual(helper.call_args.kwargs["user_name"], self.learner)
