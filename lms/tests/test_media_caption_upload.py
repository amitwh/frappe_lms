# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Integration tests for authoring caption tracks on a media asset (bench/CI only).

Serving is pinned by ``lms.tests.test_media_captions``; this suite pins how a
track gets onto the asset at all. ``add_media_caption`` takes an already
uploaded private File and appends the ``LMS Media Caption`` row onto the asset,
gated by the same asset-access check as every other asset mutation (the
owner, a Moderator or a site admin) — a non-owner, a non-WebVTT upload and a
second track for a language the asset already carries are all refused, and
``remove_media_caption`` takes one row back off by its language code. The
upload path itself is pinned too: a ``.vtt`` must pass ``uploads.upload_file``'s
no-desk-access mimetype allowlist, the endpoint the editor's chunked uploader
calls, so the author the serving tests would never see can actually attach one.
"""

from pathlib import Path

import frappe
from frappe.utils.file_manager import get_file_path

from lms.lms.api_media import add_media_caption, remove_media_caption
from lms.lms.test_helpers import BaseTestUtils
from lms.lms.uploads import upload_file
from lms.tests.api.test_upload_zip import UploadRequests

VTT_ENGLISH = b"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nhello\n"
VTT_HINDI = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nनमस्ते\n".encode()
SRT_NOT_VTT = b"1\n00:00:01.000 --> 00:00:02.000\nhello\n"


class CaptionUploadTestUtils(BaseTestUtils):
	"""Users, a Ready asset, and private File docs with disk cleanup."""

	def setUp(self):
		super().setUp()
		self.author = self._create_user(
			"author-caption-upload@example.com", "Ava", "Author", ["Course Creator"]
		)
		self.learner = self._create_user(
			"learner-caption-upload@example.com", "Lee", "Learner", ["LMS Student"]
		)
		self.moderator = self._create_user(
			"moderator-caption-upload@example.com", "Mo", "Moderator", ["Moderator"]
		)
		# The refusals below must come from the ownership gate, not from a role
		# the fixture's fixed-key users happen to hold.
		self._require_no_moderators(self.author.email, self.learner.email)
		frappe.set_user(self.author.email)
		self.file_paths = []

	def tearDown(self):
		# The savepoint rolls the File rows back but not their bytes under
		# private/files; the same leak the caption-serving suite cleans by hand.
		for path in self.file_paths:
			path.unlink(missing_ok=True)
		super().tearDown()

	def _attach_file(self, file_name, content=VTT_ENGLISH):
		"""One private File doc; its name is what add_media_caption takes."""
		frappe.set_user("Administrator")  # rows are inserted regardless of the caller
		file_doc = frappe.get_doc(
			{"doctype": "File", "file_name": file_name, "is_private": 1, "content": content}
		).insert()
		self.file_paths.append(Path(get_file_path(file_doc.file_url)))
		frappe.set_user(self.author.email)
		return file_doc

	def _make_asset(self, captions=()):
		"""One Ready LMS Media Asset owned by the author, carrying caption rows."""
		frappe.set_user("Administrator")
		rows = [
			{
				"language_code": lang,
				"label": label,
				"caption_file": self._attach_file(f"captions-{lang}.vtt", content).file_url,
			}
			for lang, label, content in captions
		]
		asset_doc = frappe.new_doc("LMS Media Asset")
		asset_doc.update(
			{
				"original_name": "lecture.mp4",
				"mime_type": "video/mp4",
				"status": "Ready",
				"total_size_bytes": 1000,
				"owner_user": self.author.email,
				"captions": rows,
			}
		)
		asset_doc.insert(ignore_permissions=True)
		frappe.set_user(self.author.email)
		return asset_doc.name

	def _row_count(self, asset):
		return frappe.db.count("LMS Media Caption", {"parent": asset, "parenttype": "LMS Media Asset"})


class TestAddMediaCaption(CaptionUploadTestUtils):
	def test_caption_upload_creates_child_row(self):
		asset = self._make_asset()
		file_doc = self._attach_file("captions-en.vtt")

		result = add_media_caption(asset=asset, language_code="en", label="English", file_name=file_doc.name)

		self.assertEqual(result["language_code"], "en")
		self.assertEqual(result["label"], "English")
		row = frappe.db.get_value(
			"LMS Media Caption",
			{"parent": asset, "parenttype": "LMS Media Asset", "language_code": "en"},
			["name", "label", "caption_file"],
			as_dict=True,
		)
		self.assertIsNotNone(row)
		self.assertEqual(row.name, result["name"])
		self.assertEqual(row.label, "English")
		self.assertEqual(row.caption_file, file_doc.file_url)

		# The Moderator arm of the same access gate: not the owner, still allowed.
		file_hi = self._attach_file("captions-hi.vtt", VTT_HINDI)
		frappe.set_user(self.moderator.email)
		result_hi = add_media_caption(asset=asset, language_code="hi", label="Hindi", file_name=file_hi.name)
		self.assertEqual(result_hi["language_code"], "hi")
		self.assertEqual(self._row_count(asset), 2)

	def test_caption_upload_rejected_for_non_owner(self):
		asset = self._make_asset()
		file_doc = self._attach_file("captions-en.vtt")

		for user in (self.learner.email, "Guest"):
			with self.subTest(user=user):
				frappe.set_user(user)
				with self.assertRaises(frappe.PermissionError):
					add_media_caption(
						asset=asset, language_code="en", label="English", file_name=file_doc.name
					)
		self.assertEqual(self._row_count(asset), 0)

		# remove_media_caption runs behind the same gate.
		frappe.set_user(self.learner.email)
		with self.assertRaises(frappe.PermissionError):
			remove_media_caption(asset=asset, language_code="en")

	def test_caption_upload_validates_vtt_extension(self):
		asset = self._make_asset()
		file_doc = self._attach_file("captions-en.srt", SRT_NOT_VTT)

		frappe.set_user(self.author.email)
		with self.assertRaises(frappe.ValidationError) as raised:
			add_media_caption(asset=asset, language_code="en", label="English", file_name=file_doc.name)
		self.assertIn("WebVTT", str(raised.exception))
		self.assertEqual(self._row_count(asset), 0)

	def test_caption_upload_requires_language_and_label(self):
		asset = self._make_asset()
		file_doc = self._attach_file("captions-en.vtt")

		for language_code, label in (("", "English"), ("   ", "English"), ("en", ""), ("en", "   ")):
			with self.subTest(language_code=language_code, label=label):
				with self.assertRaises(frappe.ValidationError):
					add_media_caption(
						asset=asset, language_code=language_code, label=label, file_name=file_doc.name
					)
		self.assertEqual(self._row_count(asset), 0)

	def test_caption_upload_rejects_duplicate_language(self):
		asset = self._make_asset()
		file_doc = self._attach_file("captions-en.vtt")
		add_media_caption(asset=asset, language_code="en", label="English", file_name=file_doc.name)

		# Whitespace is trimmed before the check, exactly as it is on the way in.
		with self.assertRaises(frappe.ValidationError):
			add_media_caption(
				asset=asset, language_code=" en ", label="English again", file_name=file_doc.name
			)
		self.assertEqual(self._row_count(asset), 1)

	def test_caption_upload_rejects_unknown_file(self):
		asset = self._make_asset()
		with self.assertRaises(frappe.DoesNotExistError):
			add_media_caption(
				asset=asset, language_code="en", label="English", file_name="File/never-existed"
			)
		self.assertEqual(self._row_count(asset), 0)


class TestRemoveMediaCaption(CaptionUploadTestUtils):
	def test_caption_remove_removes_child_row(self):
		asset = self._make_asset(captions=(("en", "English", VTT_ENGLISH), ("hi", "Hindi", VTT_HINDI)))

		remove_media_caption(asset=asset, language_code="hi")

		remaining = frappe.get_all(
			"LMS Media Caption",
			filters={"parent": asset, "parenttype": "LMS Media Asset"},
			fields=["language_code"],
			order_by="idx asc",
		)
		self.assertEqual([row.language_code for row in remaining], ["en"])

		with self.assertRaises(frappe.DoesNotExistError):
			remove_media_caption(asset=asset, language_code="fr")


class TestCaptionUploadAllowlist(UploadRequests, BaseTestUtils):
	"""A .vtt must pass uploads.upload_file's no-desk-access mimetype allowlist.

	Every LMS role uploads without desk access (that is why this endpoint
	exists), so the mimetype gate decides whether an author can attach captions
	at all. Python 3.13+ reports text/vtt for .vtt; frappe's list lacks it.
	"""

	upload_method = staticmethod(upload_file)

	def setUp(self):
		super().setUp()
		self.author = self._create_user("author-caption-vtt@example.com", "Ava", "Author", ["Course Creator"])
		frappe.cache.delete_keys("rl:lms.lms.uploads.upload_file")
		self.file_paths = []

	def tearDown(self):
		for path in self.file_paths:
			path.unlink(missing_ok=True)
		super().tearDown()

	def test_a_vtt_file_passes_the_no_desk_allowlist(self):
		# Course Creator carries no desk_access, so the mimetype gate really runs;
		# text/vtt is only on this endpoint's own extended list.
		saved = self._upload_as(self.author.name, VTT_ENGLISH, "captions-en.vtt", is_private=1)

		self.assertEqual(saved.is_private, 1)
		self.assertTrue(saved.file_name.endswith(".vtt"))
		self.file_paths.append(Path(get_file_path(saved.file_url)))

	def test_a_caption_file_cannot_be_attached_to_the_asset(self):
		# Attaching to the asset row would need a write role on its doctype,
		# which no LMS author holds. This is why the editor uploads the file
		# unattached and add_media_caption links it by URL instead.
		asset = frappe.new_doc("LMS Media Asset")
		asset.update(
			{
				"original_name": "lecture.mp4",
				"mime_type": "video/mp4",
				"status": "Ready",
				"total_size_bytes": 1000,
				"owner_user": self.author.name,
			}
		)
		asset.insert(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			self._upload_as(
				self.author.name,
				VTT_ENGLISH,
				"captions-en.vtt",
				is_private=1,
				doctype="LMS Media Asset",
				docname=asset.name,
			)
