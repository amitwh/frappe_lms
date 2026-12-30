import frappe
from frappe.tests import IntegrationTestCase

from lms.lms.offline import get_offline_assets
from lms.page_renderers import ServiceWorkerRenderer


class TestOffline(IntegrationTestCase):
	def test_the_worker_is_served_for_the_whole_site_path(self):
		renderer = ServiceWorkerRenderer("lms-sw.js")
		self.assertTrue(renderer.can_render())
		response = renderer.render()
		self.assertEqual(response.headers["Service-Worker-Allowed"], "/")
		self.assertEqual(response.mimetype, "application/javascript")
		self.assertIn('const LMS_PATH = "/', response.get_data(as_text=True))

	def test_no_other_path_is_answered(self):
		self.assertFalse(ServiceWorkerRenderer("lms/courses").can_render())

	def test_assets_are_only_the_build_files(self):
		for url in get_offline_assets():
			self.assertTrue(url.startswith("/assets/lms/frontend/assets/"), url)
			self.assertTrue(url.endswith((".js", ".css", ".woff2")), url)

	def test_the_asset_list_needs_a_login(self):
		self.assertNotIn(get_offline_assets, frappe.guest_methods)
