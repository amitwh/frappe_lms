import frappe
from frappe.tests import IntegrationTestCase

import lms
from lms.lms.build_info import get_build_info


class TestBuildInfo(IntegrationTestCase):
	def test_it_names_a_version_even_without_a_built_app(self):
		info = get_build_info()
		self.assertTrue(info["version"])
		self.assertEqual(set(info), {"version", "commit", "built_at"})
		self.assertTrue(info["version"].startswith(lms.__version__.split(".")[0]))

	def test_it_needs_a_login(self):
		self.assertNotIn(get_build_info, frappe.guest_methods)
