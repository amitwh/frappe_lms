import frappe
from frappe.utils import cint

from lms.lms.test_helpers import BaseTestUtils
from lms.patches.v16_0.sign_in_policy import ATTEMPTS, LINK_EXPIRY, POLICY, execute


def settings_now() -> dict:
	"""The policy fields as ints: frappe hands the expiry back as text, the attempt limit as a number."""
	return {field: cint(frappe.db.get_single_value("System Settings", field)) for field, _, _ in POLICY}


class TestSignInPolicyPatch(BaseTestUtils):
	"""The sign-in policy of the fork reaches the sites that predate it, and only the stock values."""

	def setUp(self):
		super().setUp()
		for field, _, _ in POLICY:
			value = frappe.db.get_single_value("System Settings", field)
			self.addCleanup(frappe.db.set_single_value, "System Settings", field, value)

	def test_stock_values_are_replaced(self):
		for field, stock, _ in POLICY:
			frappe.db.set_single_value("System Settings", field, stock)

		execute()

		self.assertEqual(
			settings_now(),
			{
				"reset_password_link_expiry_duration": LINK_EXPIRY,
				"allow_consecutive_login_attempts": ATTEMPTS,
			},
		)

	def test_an_operators_own_values_are_kept(self):
		frappe.db.set_single_value("System Settings", "reset_password_link_expiry_duration", 3600)
		frappe.db.set_single_value("System Settings", "allow_consecutive_login_attempts", 0)

		execute()

		self.assertEqual(
			settings_now(),
			{"reset_password_link_expiry_duration": 3600, "allow_consecutive_login_attempts": 0},
		)

	def test_a_second_run_changes_nothing(self):
		for field, stock, _ in POLICY:
			frappe.db.set_single_value("System Settings", field, stock)
		execute()
		after_first = settings_now()

		execute()

		self.assertEqual(settings_now(), after_first)
		self.assertEqual(after_first["reset_password_link_expiry_duration"], LINK_EXPIRY)
