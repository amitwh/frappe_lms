"""Every mail the LMS sends carries the ConcreteInfo branding.

The wrapper, the helper and the `default_mail_footer` hook are checked here,
together with a sweep of the app's send sites: a bare `frappe.sendmail(` outside
the helper, or a green title bar, means an unbranded mail can still go out.
"""

import ast
import os
import re
import unittest
from unittest.mock import patch

import frappe

from lms.lms import branded_mail
from lms.lms.branded_mail import (
	BCC_COPY_TO,
	BRAND_COLOUR,
	DEFAULT_SUPPORT_EMAIL,
	PREBUILT_WRAPPER,
	WORDMARK_PATH,
	WRAPPER,
	branded_body,
	branded_footer_lines,
	branding,
	send_branded_mail,
)
from lms.lms.test_helpers import BaseTestUtils

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
# The app's python package, which is where its templates and hooks live.
PACKAGE_DIR = os.path.dirname(TESTS_DIR)
TEMPLATES_DIR = os.path.join(PACKAGE_DIR, "templates", "emails")
HOOKS_FILE = os.path.join(PACKAGE_DIR, "hooks.py")
HELPER_FILE = os.path.join(PACKAGE_DIR, "lms", "branded_mail.py")


def read(path: str) -> str:
	with open(path) as handle:
		return handle.read()


class TestBrandedWrapper(unittest.TestCase):
	"""The wrapper is a plain file, so it can be checked without a site."""

	def setUp(self):
		self.source = read(os.path.join(TEMPLATES_DIR, os.path.basename(WRAPPER)))

	def test_the_wrapper_exists(self):
		self.assertTrue(os.path.exists(os.path.join(TEMPLATES_DIR, os.path.basename(WRAPPER))))

	def test_the_wrapper_carries_the_brand_colour(self):
		self.assertIn(BRAND_COLOUR, self.source)

	def test_the_wrapper_embeds_the_wordmark(self):
		"""`embed=` is what Frappe turns into a `cid:` reference."""
		self.assertIn(f'embed="{WORDMARK_PATH}"', self.source)

	def test_the_wrapper_has_the_content_and_the_footer(self):
		self.assertIn("{{ content }}", self.source)
		self.assertIn("{{ footer }}", self.source)

	def test_the_wrapper_uses_no_external_stylesheet(self):
		self.assertNotIn("<link", self.source)
		self.assertNotIn("@media", self.source)


class TestDefaultMailFooterHook(unittest.TestCase):
	"""The hook is what the framework's own mails carry, so it has to stand
	on its own: a literal list of HTML strings."""

	def setUp(self):
		self.footer = self._hook_value()

	def _hook_value(self):
		"""Read the value out of `hooks.py` without importing it."""
		for node in ast.parse(read(HOOKS_FILE)).body:
			if isinstance(node, ast.Assign) and any(
				getattr(target, "id", None) == "default_mail_footer" for target in node.targets
			):
				return ast.literal_eval(node.value)
		return None

	def test_the_hook_is_a_non_empty_list_of_strings(self):
		self.assertIsInstance(self.footer, list)
		self.assertTrue(self.footer)
		for line in self.footer:
			self.assertIsInstance(line, str)

	def test_the_hook_names_the_brand_and_the_support_address(self):
		joined = " ".join(self.footer)
		self.assertIn("ConcreteInfo", joined)
		self.assertIn(DEFAULT_SUPPORT_EMAIL, joined)

	def test_the_hook_embeds_the_wordmark(self):
		self.assertIn(f'embed="{WORDMARK_PATH}"', " ".join(self.footer))


class TestSendSiteSweep(unittest.TestCase):
	"""A send site that reaches for `frappe.sendmail` itself, or asks for the
	green title bar, sends an unbranded mail."""

	def _sources(self):
		for root, dirs, files in os.walk(PACKAGE_DIR):
			dirs[:] = [name for name in dirs if name not in ("tests", "__pycache__")]
			for name in files:
				if name.endswith(".py"):
					path = os.path.join(root, name)
					yield path, read(path)

	def test_no_bare_sendmail_outside_the_helper(self):
		offenders = [
			os.path.relpath(path, PACKAGE_DIR)
			for path, source in self._sources()
			if "frappe.sendmail(" in source and path != HELPER_FILE
		]
		self.assertEqual(offenders, [])

	def test_no_send_site_asks_for_a_green_title_bar(self):
		"""Frappe's own mails carry a coloured title bar when the sender asks for one.

		The argument is a `[title, colour]` pair, so the colour is what marks it out.
		A report's own column-header list is a different thing and is not matched.
		"""
		offenders = [
			os.path.relpath(path, PACKAGE_DIR)
			for path, source in self._sources()
			if re.search(
				r"(?<![A-Za-z0-9_])header\s*=\s*\[[^\]]*[\"'](?:green|orange|red|blue)[\"']",
				source,
			)
		]
		self.assertEqual(offenders, [])

	def test_no_email_template_carries_the_upstream_logo(self):
		offenders = []
		for name in os.listdir(TEMPLATES_DIR):
			if not name.endswith(".html"):
				continue
			source = read(os.path.join(TEMPLATES_DIR, name))
			if "lms-logo.png" in source or "frappe-framework-logo" in source:
				offenders.append(name)
		self.assertEqual(offenders, [])

	def test_the_notification_messages_carry_the_masthead(self):
		"""The framework sends these itself, so they cannot lean on the wrapper."""
		for folder, name in (
			(os.path.join(PACKAGE_DIR, "lms", "notification"), "certificate_request_reminder"),
			(os.path.join(PACKAGE_DIR, "job", "notification"), "new_job_alert"),
		):
			with self.subTest(notification=name):
				source = read(os.path.join(folder, name, name + ".html"))
				self.assertIn(f'embed="{WORDMARK_PATH}"', source)
				self.assertIn(BRAND_COLOUR, source)


class TestBrandedMail(BaseTestUtils):
	def test_the_wrapper_renders_the_wordmark_the_content_and_the_footer(self):
		html = frappe.render_template(
			WRAPPER,
			{
				"subject": "A branded subject",
				"content": "<p>The message body.</p>",
				"footer": "<div>The branded footer.</div>",
			},
		)
		self.assertIn(f'embed="{WORDMARK_PATH}"', html)
		self.assertIn("The message body.", html)
		self.assertIn("The branded footer.", html)

	def test_the_mail_goes_out_through_the_branded_wrapper(self):
		with patch("frappe.sendmail") as sendmail:
			send_branded_mail(
				recipients=["learner@example.com"],
				subject="A branded subject",
				template="progress_reminder",
				args={"student_name": "Asha", "title": "Concrete technology", "route": "courses/x"},
			)

		kwargs = sendmail.call_args.kwargs
		self.assertEqual(kwargs["wrapper"], WRAPPER)
		self.assertIsNone(kwargs["header"])
		self.assertIn("Concrete technology", kwargs["content"])
		self.assertEqual(kwargs["reply_to"], branding()["support_email"])

	def test_the_mail_carries_the_brand_in_the_template_context(self):
		with patch("frappe.sendmail") as sendmail:
			send_branded_mail(
				recipients=["learner@example.com"],
				subject="A branded subject",
				template="progress_reminder",
				args={"student_name": "Asha", "title": "Concrete technology", "route": "courses/x"},
			)

		content = sendmail.call_args.kwargs["content"]
		self.assertIn(branding()["site_url"], content)

	def test_the_course_interest_mail_names_the_app(self):
		"""`System Settings` has no `app_name`, so the old context was empty
		and the mail said the course was available on nothing."""
		with patch("frappe.sendmail") as sendmail:
			send_branded_mail(
				recipients=["learner@example.com"],
				subject="A course is available",
				template="lms_course_interest",
				args={
					"title": "Concrete technology",
					"course_link": "/lms/courses/x",
					"first_name": "Asha",
				},
			)

		content = sendmail.call_args.kwargs["content"]
		self.assertIn(branding()["app_name"], content)
		self.assertNotIn("available on .", content)

	def test_a_prebuilt_body_goes_out_as_it_is(self):
		"""A body that is already a complete branded document must not be
		wrapped a second time."""
		with patch("frappe.sendmail") as sendmail:
			send_branded_mail(
				recipients=["learner@example.com"],
				subject="A branded subject",
				content=branded_body("<p>The message body.</p>"),
				wrapper=PREBUILT_WRAPPER,
			)

		kwargs = sendmail.call_args.kwargs
		self.assertEqual(kwargs["wrapper"], PREBUILT_WRAPPER)
		self.assertIn("The message body.", kwargs["content"])
		self.assertIn(f'embed="{WORDMARK_PATH}"', kwargs["content"])

	def test_the_owner_copy_rides_along_by_default(self):
		"""The standing BCC rule: every mail also lands in the owner's inbox."""
		with patch("frappe.sendmail") as sendmail:
			send_branded_mail(
				recipients=["learner@example.com"],
				subject="A branded subject",
				template="progress_reminder",
				args={"student_name": "Asha", "title": "Concrete technology", "route": "courses/x"},
			)

		self.assertIn(BCC_COPY_TO, sendmail.call_args.kwargs["recipients"])

	def test_a_credential_link_mail_can_skip_the_owner_copy(self):
		"""A password-setup or sign-in link is a live credential, so the owner's
		copy would hold it too; those senders pass copy_owner=False."""
		with patch("frappe.sendmail") as sendmail:
			send_branded_mail(
				recipients=["learner@example.com"],
				subject="Set a new password",
				message="<p>Set a new password with the button below.</p>",
				copy_owner=False,
			)

		self.assertEqual(sendmail.call_args.kwargs["recipients"], ["learner@example.com"])

	def test_an_empty_owner_copy_address_means_no_copy(self):
		"""An empty BCC_COPY_TO opts a test, or a site, out of the standing copy:
		the recipients are exactly the ones the caller passed, and no empty
		address is appended."""
		with (
			patch("frappe.sendmail") as sendmail,
			patch.object(branded_mail, "BCC_COPY_TO", ""),
		):
			send_branded_mail(
				recipients=["learner@example.com"],
				subject="A branded subject",
				message="<p>The message body.</p>",
			)

		self.assertEqual(sendmail.call_args.kwargs["recipients"], ["learner@example.com"])

	def test_the_site_url_is_absolute(self):
		self.assertTrue(
			branding()["site_url"].startswith("http://") or branding()["site_url"].startswith("https://")
		)

	def test_the_footer_names_the_brand_the_site_and_the_support_address(self):
		footer = " ".join(branded_footer_lines())
		self.assertIn("ConcreteInfo", footer)
		self.assertIn(branding()["site_url"], footer)
		self.assertIn(branding()["support_email"], footer)
		self.assertIn(f'embed="{WORDMARK_PATH}"', footer)

	def test_the_branded_body_carries_the_masthead_and_the_footer(self):
		html = branded_body("<p>The message body.</p>")
		self.assertIn(f'embed="{WORDMARK_PATH}"', html)
		self.assertIn("The message body.", html)
		self.assertIn(branding()["site_url"], html)

	def test_the_wordmark_path_matches_the_brand(self):
		self.assertEqual(branding()["logo_path"], WORDMARK_PATH)


class TestUntrustedContent(BaseTestUtils):
	"""A mail body is written by a learner, an instructor or an applicant.

	Frappe's Jinja does not escape what it renders, and `Communication` does not
	sanitise what it stores, so the app has to do both itself: plain text is
	escaped and rich text is reduced to an allowlist.
	"""

	HOSTILE = '<script>alert("x")</script><img src=x onerror="alert(1)">'

	def test_a_plain_text_body_is_escaped(self):
		"""The default is plain text, so the markup cannot run.

		The text of the tag survives as text - it is the angle brackets and the
		quotes that are escaped, so nothing can open a tag or an attribute.
		"""
		html = branded_body(self.HOSTILE)
		self.assertNotIn("<script>", html)
		self.assertNotIn('onerror="', html)
		self.assertIn("&lt;script&gt;", html)
		self.assertIn("&quot;", html)

	def test_rich_text_is_reduced_to_an_allowlist(self):
		html = branded_body(
			"<p>Hello</p><script>alert('x')</script><iframe src='http://x'></iframe>", is_html=True
		)
		self.assertIn("<p>Hello</p>", html)
		self.assertNotIn("<script>", html)
		self.assertNotIn("<iframe", html)

	def test_rich_text_keeps_its_images(self):
		"""The images a learner attaches must survive the sanitising."""
		html = branded_body('<p>See this</p><img src="/files/picture.png" alt="a">', is_html=True)
		self.assertIn('src="/files/picture.png"', html)

	def test_the_job_alert_escapes_its_plain_fields(self):
		"""A job poster writes the company name, and every subscriber reads it."""
		template = read(
			os.path.join(PACKAGE_DIR, "job", "notification", "new_job_alert", "new_job_alert.html")
		)
		self.assertIn("{{ doc.company_name | e }}", template)
		self.assertIn("{{ doc.job_title | e }}", template)
		self.assertIn("{{ doc.location | e }}", template)
		self.assertNotIn("{{ doc.company_name }}", template)

	def test_the_job_alert_sanitises_its_rich_field(self):
		template = read(
			os.path.join(PACKAGE_DIR, "job", "notification", "new_job_alert", "new_job_alert.html")
		)
		self.assertIn("{{ doc.description | sanitize_html }}", template)

	def test_a_hostile_job_alert_does_not_carry_markup(self):
		rendered = frappe.render_template(
			read(os.path.join(PACKAGE_DIR, "job", "notification", "new_job_alert", "new_job_alert.html")),
			{
				"doc": frappe._dict(
					company_name='<script>alert("x")</script>',
					job_title="A title",
					location="A place",
					description="<p>A description</p><script>alert('y')</script>",
				)
			},
		)
		# The plain-text field is escaped, so what is left is text: the tag
		# cannot open. The rich-text field's script is taken out altogether.
		self.assertNotIn("<script>", rendered)
		self.assertIn("&lt;script&gt;", rendered)
		self.assertNotIn("alert('y')", rendered)
		self.assertIn("A description", rendered)

	def test_the_sanitising_filter_is_registered(self):
		"""The Notification template needs the filter to exist.

		Frappe reads the `jinja` hook, not a hook of its own name, so the filter
		has to sit in that dictionary.
		"""
		hooks = read(HOOKS_FILE)
		self.assertIn("jinja = {", hooks)
		self.assertIn('"lms.lms.branded_mail.sanitize_html"', hooks)

	def test_the_filter_reduces_markup_to_an_allowlist(self):
		from lms.lms.branded_mail import sanitize_html

		self.assertNotIn("<script>", sanitize_html("<p>ok</p><script>alert('x')</script>"))
		self.assertIn("<p>ok</p>", sanitize_html("<p>ok</p><script>alert('x')</script>"))


class TestWordmarkPublication(BaseTestUtils):
	"""The wordmark has to be on disk before the first mail goes out.

	The `default_mail_footer` hook points at it, and the framework's own mails
	carry that footer without going through the app's send sites.
	"""

	def test_the_wordmark_is_published_into_the_site(self):
		import os

		from lms.lms.branded_mail import publish_wordmark

		path = publish_wordmark()
		self.assertEqual(path, WORDMARK_PATH)
		on_disk = os.path.join(frappe.get_site_path("public", "files"), os.path.basename(WORDMARK_PATH))
		self.assertTrue(os.path.exists(on_disk))
		self.assertGreater(os.path.getsize(on_disk), 0)

	def test_publishing_twice_is_harmless(self):
		from lms.lms.branded_mail import publish_wordmark

		self.assertEqual(publish_wordmark(), publish_wordmark())

	def test_the_migrate_hook_publishes_it(self):
		hooks = read(HOOKS_FILE)
		self.assertIn("lms.lms.branded_mail.publish_wordmark", hooks)


class TestTemplateEscaping(unittest.TestCase):
	"""Frappe's Jinja does not escape what it renders.

	A name or a title that a user wrote would otherwise reach the mail as live
	markup, so the templates escape the plain-text fields themselves.
	"""

	# The fields that are plain text by nature: a person's name, a course title,
	# a status. The rich-text fields are markup by design and are left alone.
	PLAIN_FIELDS = [
		"action",
		"author",
		"batch",
		"billing_name",
		"course",
		"evaluator",
		"first_name",
		"instructor.full_name",
		"full_name",
		"job_title",
		"member_name",
		"message.author",
		"reason",
		"sender",
		"sender_name",
		"site_name",
		"status",
		"student_name",
		"timezone",
		"title",
		"type",
		"up_next",
		"user",
	]

	def test_no_template_leaves_a_plain_field_unescaped(self):
		for name in sorted(os.listdir(TEMPLATES_DIR)):
			if not name.endswith(".html"):
				continue
			source = read(os.path.join(TEMPLATES_DIR, name))
			for field in self.PLAIN_FIELDS:
				# A bare interpolation of the field, and a format argument that is
				# the field on its own, both have to be escaped.
				self.assertNotIn(f"{{{{ {field} }}}}", source, f"{name} leaves {field} unescaped")
				self.assertNotIn(f".format({field})", source, f"{name} leaves {field} unescaped")

	def test_the_rich_fields_are_left_as_they_are(self):
		"""The markup fields are markup on purpose."""
		source = read(os.path.join(TEMPLATES_DIR, "lms_message.html"))
		self.assertIn("{{ message }}", source)
