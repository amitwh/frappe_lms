# Copyright (c) 2026, Frappe and Contributors
# See license.txt

import shutil

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime

from lms.lms.media_paths import hls_dir, key_path, original_path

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
		# The stored value, not the document's: a default arrives as the
		# string the doctype holds, and the column is an integer.
		self.assertEqual(frappe.db.get_value("LMS Media Asset", asset.name, "received_bytes"), 0)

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

	def _write_asset_files(self, asset):
		"""The pipeline's on-disk footprint for one asset (no transcoding)."""
		asset_dir = hls_dir(asset).parent
		asset_dir.mkdir(parents=True, exist_ok=True)
		original_path(asset, ".mp4").write_bytes(b"original-bytes")
		hls_dir(asset).mkdir(exist_ok=True)
		(hls_dir(asset) / "master.m3u8").write_text("#EXTM3U\n")
		key_file = key_path(asset)
		key_file.parent.mkdir(parents=True, exist_ok=True)
		key_file.write_bytes(bytes(range(16)))
		# The savepoint rolls rows back, not files: clear them even if the
		# test below fails before the delete.
		self.addCleanup(shutil.rmtree, asset_dir, ignore_errors=True)
		self.addCleanup(key_file.unlink, missing_ok=True)
		return asset_dir

	def test_on_trash_removes_the_asset_tree_and_key(self):
		asset = self._make_asset().name
		asset_dir = self._write_asset_files(asset)

		frappe.delete_doc("LMS Media Asset", asset)

		self.assertFalse(asset_dir.exists())
		self.assertFalse(key_path(asset).exists())

	def test_on_trash_ignores_a_name_off_the_asset_format(self):
		"""The delete guard: a corrupted name must not steer the rmtree."""
		asset = self._make_asset().name
		asset_dir = self._write_asset_files(asset)

		doc = frappe.get_doc("LMS Media Asset", asset)
		doc.name = "../../elsewhere"
		doc.on_trash()

		self.assertTrue(asset_dir.exists())
		self.assertTrue(key_path(asset).exists())
