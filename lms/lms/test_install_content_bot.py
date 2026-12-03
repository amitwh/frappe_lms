import frappe

from lms.install import create_content_bot
from lms.lms.test_helpers import BaseTestUtils


class TestCreateContentBot(BaseTestUtils):
	"""create_content_bot: the operator-side provisioning behind the distribution
	repo's scripts/create-content-bot.sh. Every test acts as a user it created
	itself, per the CI rule that frappe@example.com does not exist there."""

	BOT_EMAIL = "content-bot@example.com"

	def test_first_call_creates_the_bot(self):
		frappe.set_user("Administrator")
		result = create_content_bot(self.BOT_EMAIL)

		self.assertEqual(set(result), {"email", "api_key", "api_secret"})
		self.assertEqual(result["email"], self.BOT_EMAIL)
		self.assertTrue(result["api_key"])
		self.assertTrue(result["api_secret"])
		self.assertNotEqual(result["api_key"], result["api_secret"])

		self.assertTrue(frappe.db.exists("User", self.BOT_EMAIL))
		roles = frappe.get_roles(self.BOT_EMAIL)
		self.assertIn("Moderator", roles)
		# The User before_insert hook adds it on create; the bot must not lose it.
		self.assertIn("LMS Student", roles)
		user = frappe.get_doc("User", self.BOT_EMAIL)
		self.assertEqual(user.user_type, "Website User")
		self.assertFalse(user.send_welcome_email)
		# api_secret is a Password field: its plaintext only comes back through
		# get_password, so this proves the returned pair is exactly what was
		# stored — not a post-save mask and not an unsaved local.
		self.assertEqual(result["api_key"], user.api_key)
		self.assertEqual(result["api_secret"], user.get_password("api_secret"))

	def test_repeat_call_rotates_without_duplicating(self):
		frappe.set_user("Administrator")
		first = create_content_bot(self.BOT_EMAIL)
		second = create_content_bot(self.BOT_EMAIL)

		self.assertNotEqual(first["api_key"], second["api_key"])
		self.assertNotEqual(first["api_secret"], second["api_secret"])
		self.assertEqual(frappe.db.count("User", {"email": self.BOT_EMAIL}), 1)

	def test_refuses_non_system_managers(self):
		frappe.set_user("Administrator")
		plain = self._create_user("plain-user@example.com", "Plain", "User", [])
		self.assertNotIn("System Manager", frappe.get_roles(plain.name))
		frappe.set_user(plain.name)
		with self.assertRaises(frappe.PermissionError):
			create_content_bot(self.BOT_EMAIL)
