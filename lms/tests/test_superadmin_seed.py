"""The superadmin seed and the allowlist elevation (ci-superadmin-seed policy).

Every account the tests act as is created here: frappe@example.com does not exist in CI.
"""

import io
import os
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import frappe
from frappe.utils import cint
from frappe.utils.password import check_password, update_password

from lms.lms.superadmin import (
	DEFAULT_SUPERADMIN_PASSWORD,
	SUPERADMIN_ROLES,
	ensure_superadmin_roles,
	is_superadmin_email,
	reset_password_requested,
	seed_superadmin_account,
	superadmin_emails,
	superadmin_seed_password,
	using_default_seed_password,
)
from lms.lms.test_helpers import BaseTestUtils

SEED_EMAIL = "seed-superadmin@example.com"
ALLOWLISTED_EMAIL = "allowlisted-superadmin@example.com"
STRANGER_EMAIL = "stranger-superadmin@example.com"
SEED_PASSWORD = "Seeded!Password!321"
CHANGED_PASSWORD = "Changed!Password!456"
SQUATTER_PASSWORD = "Squatters!Password!999"

# SUPERADMIN_RESET_PASSWORD is cleared here on purpose: the tests below assume the flag is
# off, so they must not inherit it from the machine they run on.
SEED_ENV = {
	"SUPERADMIN_EMAIL": SEED_EMAIL,
	"SUPERADMIN_SEED_PASSWORD": SEED_PASSWORD,
	"SUPERADMIN_RESET_PASSWORD": "",
}


class TestSuperadminSeed(BaseTestUtils):
	"""seed_superadmin_account creates the owner's account and keeps its roles in place;
	ensure_superadmin_roles elevates an allowlisted account as it signs in."""

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")

	def _held_roles(self, email: str) -> list[str]:
		"""The roles the account actually holds, read from the table rather than the cache."""
		return frappe.get_all("Has Role", filters={"parent": email, "parenttype": "User"}, pluck="role")

	def test_seed_creates_the_account_with_the_superadmin_roles(self):
		with patch.dict(os.environ, SEED_ENV, clear=False):
			result = seed_superadmin_account()

		self.assertTrue(result["created"])
		self.assertEqual(result["email"], SEED_EMAIL)
		self.assertFalse(result["password_reset"])

		user = frappe.get_doc("User", SEED_EMAIL)
		self.assertEqual(cint(user.enabled), 1)
		self.assertEqual(user.user_type, "System User")
		self.assertEqual(user.full_name, "Amit Haridas")
		for role in SUPERADMIN_ROLES:
			self.assertIn(role, self._held_roles(SEED_EMAIL))
			self.assertIn(role, frappe.get_roles(SEED_EMAIL))

	def test_seed_sets_the_password_on_creation(self):
		with patch.dict(os.environ, SEED_ENV, clear=False):
			seed_superadmin_account()

		self.assertEqual(check_password(SEED_EMAIL, SEED_PASSWORD), SEED_EMAIL)

	def test_seed_is_idempotent(self):
		with patch.dict(os.environ, SEED_ENV, clear=False):
			first = seed_superadmin_account()
			second = seed_superadmin_account()

		self.assertTrue(first["created"])
		self.assertFalse(second["created"])
		self.assertEqual(frappe.db.count("User", {"email": SEED_EMAIL}), 1)
		for role in SUPERADMIN_ROLES:
			self.assertEqual(self._held_roles(SEED_EMAIL).count(role), 1)

	def test_seed_does_not_change_an_existing_password(self):
		with patch.dict(os.environ, SEED_ENV, clear=False):
			seed_superadmin_account()

		# The owner changes the password after the first deploy.
		update_password(SEED_EMAIL, CHANGED_PASSWORD)

		with patch.dict(os.environ, SEED_ENV, clear=False):
			result = seed_superadmin_account()

		self.assertFalse(result["password_reset"])
		# The account is the one a previous deploy seeded, so it is not claimed again.
		self.assertFalse(result["claimed"])
		self.assertEqual(check_password(SEED_EMAIL, CHANGED_PASSWORD), SEED_EMAIL)
		with self.assertRaises(frappe.AuthenticationError):
			check_password(SEED_EMAIL, SEED_PASSWORD)

	def test_seed_claims_an_account_registered_before_it(self):
		"""Somebody registered the address before the first deploy: the deploy takes it
		over, so the squatter is locked out and never gets the superadmin roles."""
		squatter = self._create_user(SEED_EMAIL, "Some", "Body", [])
		# The sign-up flow leaves the account with a random password of its own.
		update_password(SEED_EMAIL, SQUATTER_PASSWORD)
		self.assertEqual(squatter.user_type, "Website User")
		self.assertEqual(set(self._held_roles(SEED_EMAIL)) & set(SUPERADMIN_ROLES), set())

		with patch.dict(os.environ, SEED_ENV, clear=False):
			result = seed_superadmin_account()

		self.assertTrue(result["claimed"])
		self.assertFalse(result["created"])
		for role in SUPERADMIN_ROLES:
			self.assertIn(role, self._held_roles(SEED_EMAIL))
		self.assertEqual(check_password(SEED_EMAIL, SEED_PASSWORD), SEED_EMAIL)
		# The squatter's own password is gone.
		with self.assertRaises(frappe.AuthenticationError):
			check_password(SEED_EMAIL, SQUATTER_PASSWORD)

	def test_a_created_account_is_not_claimed_on_the_next_seed(self):
		with patch.dict(os.environ, SEED_ENV, clear=False):
			first = seed_superadmin_account()
			second = seed_superadmin_account()

		self.assertTrue(first["created"])
		self.assertFalse(first["claimed"])
		self.assertFalse(second["claimed"])
		self.assertFalse(second["created"])

	def test_reset_password_flag_resets_the_password(self):
		with patch.dict(os.environ, SEED_ENV, clear=False):
			seed_superadmin_account()

		update_password(SEED_EMAIL, CHANGED_PASSWORD)

		with patch.dict(os.environ, {**SEED_ENV, "SUPERADMIN_RESET_PASSWORD": "true"}, clear=False):
			result = seed_superadmin_account()

		self.assertTrue(result["password_reset"])
		self.assertEqual(check_password(SEED_EMAIL, SEED_PASSWORD), SEED_EMAIL)

	def test_the_password_is_neither_printed_nor_returned(self):
		output = io.StringIO()
		with patch.dict(os.environ, SEED_ENV, clear=False):
			with redirect_stdout(output), redirect_stderr(output):
				result = seed_superadmin_account()

		self.assertNotIn(SEED_PASSWORD, output.getvalue())
		self.assertNotIn(SEED_PASSWORD, str(result))
		self.assertEqual(set(result), {"email", "created", "claimed", "password_reset", "roles"})

	def test_ensure_superadmin_roles_elevates_an_allowlisted_account(self):
		user = self._create_user(ALLOWLISTED_EMAIL, "Allow", "Listed", [])

		with patch.dict(os.environ, {"SUPERADMIN_EMAILS": ALLOWLISTED_EMAIL}, clear=False):
			self.assertTrue(ensure_superadmin_roles(user))

		for role in SUPERADMIN_ROLES:
			self.assertIn(role, self._held_roles(ALLOWLISTED_EMAIL))

	def test_ensure_superadmin_roles_leaves_an_outsider_alone(self):
		user = self._create_user(STRANGER_EMAIL, "No", "Body", [])

		with patch.dict(os.environ, {"SUPERADMIN_EMAILS": ALLOWLISTED_EMAIL}, clear=False):
			self.assertFalse(ensure_superadmin_roles(user))

		self.assertEqual(set(self._held_roles(STRANGER_EMAIL)) & set(SUPERADMIN_ROLES), set())

	def test_ensure_superadmin_roles_is_idempotent(self):
		user = self._create_user(ALLOWLISTED_EMAIL, "Allow", "Listed", [])

		with patch.dict(os.environ, {"SUPERADMIN_EMAILS": ALLOWLISTED_EMAIL}, clear=False):
			self.assertTrue(ensure_superadmin_roles(user))
			self.assertFalse(ensure_superadmin_roles(user))

		for role in SUPERADMIN_ROLES:
			self.assertEqual(self._held_roles(ALLOWLISTED_EMAIL).count(role), 1)

	def test_the_allowlist_is_read_from_the_environment(self):
		with patch.dict(
			os.environ, {"SUPERADMIN_EMAILS": " One@Example.com , two@example.com ,, "}, clear=False
		):
			self.assertEqual(superadmin_emails(), {"one@example.com", "two@example.com"})

	def test_the_allowlist_matches_the_email_exactly(self):
		with patch.dict(os.environ, {"SUPERADMIN_EMAILS": "one@example.com"}, clear=False):
			self.assertTrue(is_superadmin_email("ONE@example.com"))
			self.assertTrue(is_superadmin_email(" one@example.com "))
			self.assertFalse(is_superadmin_email("notone@example.com"))
			self.assertFalse(is_superadmin_email("one@example.com.evil.test"))
			self.assertFalse(is_superadmin_email(None))
			self.assertFalse(is_superadmin_email(""))

	def test_the_seed_password_is_the_default_unless_the_environment_says_otherwise(self):
		with patch.dict(os.environ, {"SUPERADMIN_SEED_PASSWORD": ""}, clear=False):
			self.assertEqual(superadmin_seed_password(), DEFAULT_SUPERADMIN_PASSWORD)
			self.assertTrue(using_default_seed_password())

		with patch.dict(os.environ, {"SUPERADMIN_SEED_PASSWORD": "An!Own!Password!321"}, clear=False):
			self.assertEqual(superadmin_seed_password(), "An!Own!Password!321")
			self.assertFalse(using_default_seed_password())

	def test_the_reset_flag_reads_as_off_unless_it_says_otherwise(self):
		for value in ("", "0", "false", "no", "FALSE", "No"):
			with patch.dict(os.environ, {"SUPERADMIN_RESET_PASSWORD": value}, clear=False):
				self.assertFalse(reset_password_requested())

		for value in ("true", "1", "yes"):
			with patch.dict(os.environ, {"SUPERADMIN_RESET_PASSWORD": value}, clear=False):
				self.assertTrue(reset_password_requested())
