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

	def test_a_signed_in_user_lands_on_their_dashboard(self):
		"""The site root is the marketing page for a visitor.

		A signed-in user wants their dashboard instead, and the site root is
		the one address they are likely to bookmark.
		"""
		from lms import hooks

		self.assertEqual(hooks.website_user_home_page, [f"/{hooks.get_lms_path()}/home"])
