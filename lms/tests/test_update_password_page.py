# Copyright (c) 2026, FOSS United and Contributors
# See license.txt
"""What the LMS's own /update-password page shows for each link state.

The page is driven the only way this Frappe version allows without an HTTP
test client: form_dict is staged, `get_context` is called on a bare context,
and the result is rendered through the real template. Every read the page
does must leave the reset key in place.
"""

from datetime import timedelta

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import now_datetime, sha256_hash
from frappe.website import router as website_router

from lms.www.update_password import get_context

# The expiry rule reads a System Setting; this run pins its own value so the
# expired-key test cannot depend on what the site happens to be configured
# with.
LINK_EXPIRY_SECONDS = 1200
FIRST_NAME = "Umapati"


class TestUpdatePasswordPage(FrappeTestCase):
	def setUp(self):
		# Unique per run: a crashed earlier run must not leave a User (or a
		# reset_password_key hash) that this one then matches instead.
		self.token = frappe.generate_hash(length=6).lower()
		self.email = f"update-password-{self.token}@example.com"
		self.raw_key = f"set-password-page-{self.token}"

		self.form_dict_backup = frappe.local.form_dict
		frappe.set_user("Administrator")
		frappe.local.form_dict = frappe._dict()

		self.original_link_expiry = frappe.db.get_single_value(
			"System Settings", "reset_password_link_expiry_duration"
		)
		frappe.db.set_single_value(
			"System Settings", "reset_password_link_expiry_duration", LINK_EXPIRY_SECONDS
		)
		frappe.clear_cache(doctype="System Settings")
		if hasattr(frappe.local, "system_settings"):
			del frappe.local.system_settings

		self.user = self.make_user()

	def tearDown(self):
		frappe.set_user("Administrator")
		user = getattr(self, "user", None)
		if user:
			frappe.delete_doc("User", user.name, force=True)
		frappe.db.set_single_value(
			"System Settings", "reset_password_link_expiry_duration", self.original_link_expiry
		)
		frappe.clear_cache(doctype="System Settings")
		if hasattr(frappe.local, "system_settings"):
			del frappe.local.system_settings
		frappe.local.form_dict = self.form_dict_backup

	def make_user(self):
		doc = frappe.new_doc("User")
		doc.update(
			{
				"email": self.email,
				"first_name": FIRST_NAME,
				"enabled": 1,
				"user_type": "Website User",
				"send_welcome_email": False,
			}
		)
		doc.insert()
		# frappe stores the hash of whatever key the mail carried; the raw key
		# itself lives only in the URL.
		frappe.db.set_value(
			"User",
			doc.name,
			{
				"reset_password_key": sha256_hash(self.raw_key),
				"last_reset_password_key_generated_on": now_datetime(),
			},
		)
		return doc

	def get_page_context(self, key=None):
		if key is not None:
			frappe.local.form_dict.key = key
		context = frappe._dict()
		get_context(context)
		return context

	def render(self, context):
		# A real request fills these in outside get_context:
		# base_template_path comes from the renderer
		# (BaseTemplatePage.set_base_template_if_missing, fed by frappe's
		# `base_template` hook) and boot from website's get_boot_data. The
		# base templates read only lang and sysdefaults from it.
		context.base_template_path = "templates/base.html"
		context.boot = frappe._dict(lang=frappe.local.lang or "en", sysdefaults=frappe._dict())
		return frappe.render_template("www/update-password.html", context)

	# A key that lives
	# -----------------

	def test_a_valid_key_is_ready(self):
		context = self.get_page_context(self.raw_key)
		self.assertEqual(context.link_state, "ready")
		self.assertEqual(context.user_email, self.user.name)
		self.assertEqual(context.user_first_name, FIRST_NAME)
		self.assertTrue(context.first_setup)
		self.shows(self.render(context), "Create your password")

	def test_an_invited_participant_is_asked_to_create_a_password(self):
		# The CSV import creates a participant's account with a random password nobody
		# knows. The account holds a password, but for the learner this is a first setup.
		doc = frappe.get_doc("User", self.user.name)
		doc.new_password = "Eastern-Heron-42"
		doc.flags.ignore_password_policy = True
		doc.save()

		context = self.get_page_context(self.raw_key)
		self.assertTrue(context.first_setup)
		html = self.render(context)
		self.shows(html, "Create your password")
		self.hides(html, "Choose a new password")

	def test_someone_who_has_signed_in_is_asked_to_choose_a_new_password(self):
		frappe.db.set_value("User", self.user.name, "last_login", now_datetime(), update_modified=False)

		context = self.get_page_context(self.raw_key)
		self.assertFalse(context.first_setup)
		self.shows(self.render(context), "Choose a new password")

	# A key that never was
	# --------------------

	def test_an_unknown_key_shows_no_account_details(self):
		context = self.get_page_context("never-issued")
		self.assertEqual(context.link_state, "unknown")
		html = self.render(context)
		self.assertNotIn(self.email, html)
		self.assertNotIn(FIRST_NAME, html)

	# A key that has aged out
	# -----------------------

	def test_an_aged_key_is_expired(self):
		frappe.db.set_value(
			"User",
			self.user.name,
			"last_reset_password_key_generated_on",
			now_datetime() - timedelta(seconds=LINK_EXPIRY_SECONDS + 60),
			update_modified=False,
		)
		context = self.get_page_context(self.raw_key)
		self.assertEqual(context.link_state, "expired")
		self.assertEqual(context.user_email, self.user.name)
		self.assertIn("This link has expired.", self.render(context))

	# What the page may print
	# -----------------------

	def test_a_scripted_first_name_is_escaped(self):
		frappe.db.set_value("User", self.user.name, "first_name", "<script>alert(1)</script>")
		context = self.get_page_context(self.raw_key)
		self.assertEqual(context.link_state, "ready")
		html = self.render(context)
		self.assertNotIn("<script>alert(1)</script>", html)
		self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)

	# Asserted through these two rather than assertIn, so a failure names the
	# text at fault instead of printing the whole page.
	def shows(self, html, text):
		self.assertTrue(text in html, f"the page does not show: {text}")

	def hides(self, html, text):
		self.assertFalse(text in html, f"the page shows: {text}")

	def test_an_escaped_first_name_is_shown_escaped_once(self):
		# Accounts the app creates keep their first name HTML-escaped. The page escapes
		# what it prints, so the stored form is unwrapped first; otherwise the reader
		# would see the entity for an apostrophe.
		frappe.db.set_value("User", self.user.name, "first_name", "O&#x27;Brien &amp; Co")
		html = self.render(self.get_page_context(self.raw_key))
		self.shows(html, "Welcome, O&#39;Brien &amp; Co.")
		self.hides(html, "&amp;#39;")
		self.hides(html, "&amp;amp;")

	def test_an_address_with_an_apostrophe_reaches_the_resend_as_typed(self):
		# The expired page's script asks for a new link for the address. HTML escaping
		# is not undone inside a script block, so the address goes in as data and
		# must arrive with its apostrophe, not as an entity.
		address = f"o'brien-{self.token}@example.com"
		extra = frappe.get_doc(
			{
				"doctype": "User",
				"email": address,
				"first_name": "Brien",
				"enabled": 1,
				"user_type": "Website User",
				"send_welcome_email": False,
			}
		).insert()
		self.addCleanup(frappe.delete_doc, "User", extra.name, force=True)
		raw_key = f"apostrophe-{self.token}"
		frappe.db.set_value(
			"User",
			extra.name,
			{
				"reset_password_key": sha256_hash(raw_key),
				"last_reset_password_key_generated_on": now_datetime()
				- timedelta(seconds=LINK_EXPIRY_SECONDS + 60),
			},
		)
		html = self.render(self.get_page_context(raw_key))
		self.shows(html, "This link has expired.")
		# The page's own script is the last one to register a ready handler; the head
		# defines `frappe.ready` itself, and the body above the script is HTML.
		script = html[html.rindex("frappe.ready") :]
		# `tojson` writes the apostrophe as \u0027, which the script reads back as typed.
		self.shows(script, f'const user_email = "o\\u0027brien-{self.token}@example.com";')
		self.hides(script, "&#39;")

	# The framework's old-password flow
	# ---------------------------------

	def test_no_key_as_guest_redirects_to_sign_in(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.Redirect):
			get_context(frappe._dict())
		self.assertEqual(frappe.flags.redirect_location, "/login")

	def test_no_key_as_a_signed_in_user_shows_the_old_password_form(self):
		frappe.set_user(self.user.name)
		context = self.get_page_context()
		self.assertEqual(context.link_state, "old_password")
		self.assertEqual(context.user_email, self.user.name)
		self.assertEqual(context.user_first_name, FIRST_NAME)
		html = self.render(context)
		self.assertIn("Change your password", html)
		self.assertIn("Old Password", html)

	# Reading must cost nothing
	# -------------------------

	def test_reading_the_page_leaves_the_key_in_place(self):
		generated_on = frappe.db.get_value("User", self.user.name, "last_reset_password_key_generated_on")
		context = self.get_page_context(self.raw_key)
		self.assertEqual(context.link_state, "ready")
		self.user.reload()
		self.assertEqual(self.user.reset_password_key, sha256_hash(self.raw_key))
		self.assertEqual(self.user.last_reset_password_key_generated_on, generated_on)

	def test_the_router_serves_the_lms_page(self):
		frappe.cache.delete_value("website_pages")
		pages = website_router.get_pages()
		# frappe v16's page info carries no `app` field; the controller names
		# the winning app, so this fails while the framework's own page still
		# resolves the route.
		self.assertEqual(pages["update-password"]["controller"], "lms.www.update_password")
