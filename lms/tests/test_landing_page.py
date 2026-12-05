import os
import re

import frappe
from frappe.tests import UnitTestCase


class TestLandingPage(UnitTestCase):
	"""The marketing page at the site root.

	It is a static page, built by the ci-app-homepage skill and shipped inside
	the app: the HTML in lms/www, the stylesheet, fonts and the brochure PDF in
	lms/public/homepage. Frappe renders lms/www/landing.html as a website page,
	so the file has to be safe to hand to Jinja, and everything it points at
	has to be in the app's public folder or the page arrives without its
	stylesheet.
	"""

	def _app_file(self, *parts):
		return os.path.join(frappe.get_app_path("lms"), *parts)

	def _landing_html(self):
		with open(self._app_file("www", "landing.html"), encoding="utf-8") as fh:
			return fh.read()

	def test_the_landing_page_is_shipped(self):
		self.assertTrue(os.path.isfile(self._app_file("www", "landing.html")))
		html = self._landing_html()
		self.assertIn("<!DOCTYPE html>", html)
		self.assertIn("ConcreteInfo LMS", html)

	def test_the_landing_page_is_safe_for_jinja(self):
		"""Frappe renders the file as a website page, so Jinja sees it.

		A stray brace pair in the markup would be read as a template
		expression, and the page would fail to render instead of shipping.
		"""
		self.assertIsNone(
			re.search(r"\{\{|\{%|\{#", self._landing_html()),
			"the landing page holds a Jinja expression",
		)

	def test_the_landing_page_assets_are_shipped(self):
		"""Every asset the page points at has to be in the app's public folder.

		Frappe serves lms/public under /assets/lms, and the page's asset URLs
		are absolute under that prefix.
		"""
		refs = set(re.findall(r'(?:href|src)="(/assets/lms/[^"]+)"', self._landing_html()))
		self.assertTrue(refs, "the landing page points at no assets")
		for ref in refs:
			relative = ref[len("/assets/lms/") :]
			self.assertTrue(
				os.path.isfile(self._app_file("public", *relative.split("/"))),
				f"the landing page points at {ref}, which is not in lms/public",
			)

	def test_the_brochure_is_shipped(self):
		brochures = [
			name for name in os.listdir(self._app_file("public", "homepage")) if name.endswith(".pdf")
		]
		self.assertTrue(brochures, "the brochure PDF is missing from lms/public/homepage")

	def test_every_programme_on_the_page_links_to_its_course(self):
		"""The programme table links into the LMS, and the links are the courses.

		The table names the twelve programmes the way the marketing catalogue
		does; the courses they point at are the ones the seeder writes from the
		programme sources. So a programme that is renamed, or a link that drifts,
		has to fail here rather than on the page.
		"""
		from lms.lms.training_source import parse_programme
		from lms.lms.utils import slugify

		directory = self._app_file("lms", "training")
		self.assertTrue(os.path.isdir(directory), "the programme sources are not in the app")

		expected = {}
		for name in sorted(os.listdir(directory)):
			if not name.endswith(".md") or ".quiz." in name:
				continue
			with open(os.path.join(directory, name), encoding="utf-8") as fh:
				programme = parse_programme(fh.read())
			expected[slugify(programme["title"])] = programme["title"]

		links = set(re.findall(r'href="/lms/courses/([^"]+)"', self._landing_html()))
		self.assertEqual(
			links,
			set(expected),
			"the landing page's programme links do not match the programme courses",
		)

	def test_the_guest_gets_the_marketing_page_and_a_user_their_dashboard(self):
		"""The site root is the front door, and it has to serve two cases.

		frappe reads the website_user_home_page hook before Website
		Settings.home_page, and it applies it to guests as well - only a
		signed-in user who already has a home page from a role or from
		Portal Settings skips it. A hook there would send the guest to the
		SPA, and the marketing page would never reach the site root.

		So the app answers through get_website_user_home_page, which frappe
		hands the session user: a guest gets nothing (and falls through to
		Website Settings.home_page, the marketing page), a signed-in user
		gets their dashboard.
		"""
		self.assertFalse(
			frappe.get_hooks("website_user_home_page"),
			"the app points every visitor, a guest included, at the SPA",
		)

		from lms import hooks

		self.assertIsNone(hooks.site_root_for_user("Guest"))
		self.assertEqual(
			hooks.site_root_for_user("learner@example.com"),
			f"/{hooks.get_lms_path()}/home",
		)
