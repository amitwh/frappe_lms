# Copyright (c) 2026, Frappe and Contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime

# On IntegrationTestCase, the doctype test records and all
# link-field test record dependencies are recursively loaded
# Use these module variables to add/remove to/from that list
EXTRA_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]
IGNORE_TEST_RECORD_DEPENDENCIES = []  # eg. ["User"]


class IntegrationTestLMSMediaAsset(IntegrationTestCase):
	"""Schema-level behaviour of LMS Media Asset (bench only — pending CI)."""

	def _make_asset(self, **values):
		return frappe.get_doc(
			{
				"doctype": "LMS Media Asset",
				"original_name": "site-walkthrough.mp4",
				"mime_type": "video/mp4",
				"total_size_bytes": 4_294_967_296,  # beyond int32: pins Long Int
				"owner_user": frappe.session.user,
				**values,
			}
		).insert()

	def test_insert_with_mandatory_fields(self):
		asset = self._make_asset()
		self.assertRegex(asset.name, r"^MA-\d{4}-\d{5}$")
		self.assertEqual(asset.status, "Uploading")
		self.assertEqual(asset.is_preview_asset, 0)
		self.assertEqual(asset.received_bytes, 0)

	def test_autoname_is_year_stamped_and_unique(self):
		first = self._make_asset()
		second = self._make_asset(original_name="second-upload.mov", mime_type="video/quicktime")
		self.assertNotEqual(first.name, second.name)
		year = now_datetime().year
		self.assertTrue(first.name.startswith(f"MA-{year}-"), first.name)

	def test_status_is_a_free_string(self):
		"""Status transitions belong to api_media/media_transcode (asserted by
		the B2/B4 behaviour tests); the controller must not constrain them —
		not even a 'backwards' one."""
		asset = self._make_asset()
		for status in ("Uploaded", "Processing", "Ready", "Uploading", "Failed"):
			asset.status = status
			asset.save()
			self.assertEqual(frappe.db.get_value("LMS Media Asset", asset.name, "status"), status)
