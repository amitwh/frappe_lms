# Copyright (c) 2026, Frappe and contributors
# See license.txt

"""Owner scope for the protected-asset rows (bench/CI only).

LMS Media Asset and LMS Document Asset are the bookkeeping rows of the
protected-video and protected-document pipelines. Every signed-in learner holds
read, report and export on both, so before this rule any learner could list and
CSV-export the whole inventory of protected media: other people's original file
names, owners, sizes, statuses and private paths.

The rule: an asset row belongs to the account that uploaded it. A Moderator and
a site administrator keep every row. The learner path for protected media never
reads these rows -- it goes through the entitlement-checked endpoints in
api_media.py and api_documents.py -- so only the uploader is narrowed away.
"""

import frappe

from lms.lms.test_helpers import BaseTestUtils

# The two doctypes that hold the protected media and document inventory.
ASSET_DOCTYPES = ("LMS Media Asset", "LMS Document Asset")


class TestAssetPermissions(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6)
		cls.uploader = cls._create_user(f"asset-up-{hash}@example.com", "Up", "Loader", ["LMS Student"])
		cls.other_learner = cls._create_user(f"asset-ot-{hash}@example.com", "Ot", "Other", ["LMS Student"])
		cls.moderator = cls._create_user(f"asset-mo-{hash}@example.com", "Mo", "Derator", ["Moderator"])
		cls.administrator = cls._create_user(f"asset-ad-{hash}@example.com", "Ad", "Min", ["System Manager"])

		# Two rows per doctype: one uploaded by each of two learners.
		cls.assets = {
			doctype: {
				"mine": cls._new_asset(doctype, cls.uploader.name),
				"theirs": cls._new_asset(doctype, cls.other_learner.name),
			}
			for doctype in ASSET_DOCTYPES
		}

	@classmethod
	def _new_asset(cls, doctype, uploader):
		"""One asset row, inserted as its uploader the way the upload pipelines do.

		LMS Media Asset names its uploader in `owner_user`; LMS Document Asset has
		only frappe's standard `owner`, which is the account that inserted the row.
		"""
		original = frappe.session.user
		frappe.set_user(uploader)
		try:
			asset = frappe.new_doc(doctype)
			if doctype == "LMS Media Asset":
				asset.update(
					{
						"original_name": "clip.mp4",
						"mime_type": "video/mp4",
						"status": "Ready",
						"owner_user": uploader,
					}
				)
			else:
				asset.update(
					{
						"original_name": "spec.pdf",
						# The stand-in satisfies the mandatory Attach field. No file
						# is served from here: the row is a permission fixture.
						"source_file": f"/private/files/asset-standin-{frappe.generate_hash(length=8)}.pdf",
						"kind": "pdf",
						"status": "Ready",
					}
				)
			# nosemgrep: lms-unjustified-ignore-permissions - the product path inserts the row this way
			asset.insert(ignore_permissions=True)
			return asset.name
		finally:
			frappe.set_user(original)

	def _as(self, user):
		frappe.set_user(user)
		return user

	def _listed(self, doctype, user=None):
		"""The rows the list endpoint returns for `user`.

		`frappe.get_list` is the permission-respecting call the REST list endpoint
		and the report-view export both go through; `frappe.get_all` deliberately
		ignores permissions and would show every row.
		"""
		if user:
			frappe.set_user(user)
		return {row.name for row in frappe.get_list(doctype, fields=["name"], limit_page_length=0)}

	# The uploader keeps their own row

	def test_the_uploader_may_read_their_own_asset_row(self):
		for doctype, rows in self.assets.items():
			with self.subTest(doctype=doctype):
				asset = frappe.get_doc(doctype, rows["mine"])
				self.assertTrue(frappe.has_permission(doctype, "read", doc=asset, user=self.uploader.name))
				self._as(self.uploader.name)
				asset.check_permission("read")

	def test_the_uploader_lists_their_own_asset_row(self):
		for doctype, rows in self.assets.items():
			with self.subTest(doctype=doctype):
				self.assertIn(rows["mine"], self._listed(doctype, self.uploader.name))

	# Another signed-in learner loses the row

	def test_another_learner_may_not_read_someone_elses_asset_row(self):
		for doctype, rows in self.assets.items():
			with self.subTest(doctype=doctype):
				asset = frappe.get_doc(doctype, rows["mine"])
				self.assertFalse(
					frappe.has_permission(doctype, "read", doc=asset, user=self.other_learner.name)
				)
				self._as(self.other_learner.name)
				with self.assertRaises(frappe.PermissionError):
					asset.check_permission("read")

	def test_each_learner_may_read_the_row_they_uploaded(self):
		for doctype, rows in self.assets.items():
			with self.subTest(doctype=doctype):
				asset = frappe.get_doc(doctype, rows["theirs"])
				self.assertTrue(
					frappe.has_permission(doctype, "read", doc=asset, user=self.other_learner.name)
				)
				self._as(self.other_learner.name)
				asset.check_permission("read")

	def test_another_learner_does_not_list_someone_elses_asset_row(self):
		for doctype, rows in self.assets.items():
			with self.subTest(doctype=doctype):
				listed = self._listed(doctype, self.other_learner.name)
				self.assertNotIn(rows["mine"], listed)
				self.assertIn(rows["theirs"], listed)

	def test_a_plain_learner_lists_exactly_the_rows_they_uploaded(self):
		"""The disclosure itself: the inventory a learner may enumerate is their own."""
		for doctype, rows in self.assets.items():
			with self.subTest(doctype=doctype):
				self.assertEqual(self._listed(doctype, self.uploader.name), {rows["mine"]})

	# The roles that keep every row

	def test_a_moderator_may_read_and_list_every_asset(self):
		for doctype, rows in self.assets.items():
			with self.subTest(doctype=doctype):
				asset = frappe.get_doc(doctype, rows["theirs"])
				self.assertTrue(frappe.has_permission(doctype, "read", doc=asset, user=self.moderator.name))
				self._as(self.moderator.name)
				asset.check_permission("read")
				listed = self._listed(doctype)
				self.assertIn(rows["mine"], listed)
				self.assertIn(rows["theirs"], listed)

	def test_a_site_administrator_may_read_and_list_every_asset(self):
		for doctype, rows in self.assets.items():
			with self.subTest(doctype=doctype):
				asset = frappe.get_doc(doctype, rows["theirs"])
				self.assertTrue(
					frappe.has_permission(doctype, "read", doc=asset, user=self.administrator.name)
				)
				self._as(self.administrator.name)
				asset.check_permission("read")
				listed = self._listed(doctype)
				self.assertIn(rows["mine"], listed)
				self.assertIn(rows["theirs"], listed)

	# The hooks that carry the rule

	def test_both_asset_doctypes_are_gated_by_the_hooks(self):
		for doctype in ASSET_DOCTYPES:
			with self.subTest(doctype=doctype):
				self.assertEqual(
					frappe.get_hooks("has_permission").get(doctype),
					["lms.lms.permissions.asset_has_permission"],
				)
				self.assertEqual(
					frappe.get_hooks("permission_query_conditions").get(doctype),
					["lms.lms.permissions.asset_query_conditions"],
				)
