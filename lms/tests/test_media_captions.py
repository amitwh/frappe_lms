# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Integration tests for the gated caption endpoints (bench/CI only).

The caption fixtures are the way a learner would see them: an ``LMS Media
Asset`` row in ``Ready`` carrying child ``LMS Media Caption`` rows whose VTT
files are real private uploads on disk. The suite pins what the captions task
owns: the entitlement decision at listing time (``can_play_media``, fail
closed), the one-token-serves-every-row URL shape, and the token-gated
per-language fetch that answers ``text/vtt`` — a caption URL without a valid
``pt`` token, or for an asset the user cannot play, must fail like a segment
does. Serving is asserted on the werkzeug ``Response`` the endpoints return,
the same object frappe's handler passes straight to the wire.
"""

import json
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import frappe
from frappe.utils.file_manager import get_file_path
from werkzeug.wrappers import Response

from lms.lms import api_media
from lms.lms.api_media import get_media_caption, get_media_captions
from lms.lms.test_helpers import BaseTestUtils

# A deterministic site key so token assertions never depend on site config.
TEST_ENCRYPTION_KEY = "unit-test-site-encryption-key-material"

VTT_ENGLISH = b"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nhello\n"
VTT_HINDI = "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nनमस्ते\n".encode()


class CaptionTestUtils(BaseTestUtils):
	"""Users, a Ready asset with attached VTT caption files, and disk cleanup."""

	def setUp(self):
		super().setUp()
		self.author = self._create_user("author-captions@example.com", "Ava", "Author", ["Course Creator"])
		self.learner = self._create_user("learner-captions@example.com", "Lee", "Learner", ["LMS Student"])
		self._require_no_moderators(self.author.email, self.learner.email)
		# Tokens are minted and verified under one key for the whole test; without
		# forcing it, a site lacking encryption_key would fail every case.
		config_patch = patch.dict(frappe.local.conf, {"encryption_key": TEST_ENCRYPTION_KEY})
		config_patch.start()
		self.addCleanup(config_patch.stop)
		self.caption_paths = []

	def tearDown(self):
		# The savepoint rolls the File rows back but not their bytes under
		# private/files; the same leak the playback suite cleans by hand.
		for path in self.caption_paths:
			path.unlink(missing_ok=True)
		super().tearDown()

	def _attach_vtt(self, file_name, content):
		"""One private File doc holding a VTT body; its URL goes on the child row."""
		file_doc = frappe.get_doc(
			{"doctype": "File", "file_name": file_name, "is_private": 1, "content": content}
		).insert()
		self.caption_paths.append(Path(get_file_path(file_doc.file_url)))
		return file_doc.file_url

	def _make_asset(
		self,
		captions=(("en", "English", VTT_ENGLISH), ("hi", "Hindi", VTT_HINDI)),
		owner_user=None,
		is_preview_asset=0,
	):
		"""One Ready LMS Media Asset carrying the given (lang, label, bytes) rows."""
		frappe.set_user("Administrator")  # rows are inserted regardless of the caller
		rows = [
			{
				"language_code": lang,
				"label": label,
				"caption_file": self._attach_vtt(f"captions-{lang}.vtt", content),
			}
			for lang, label, content in captions
		]
		asset_doc = frappe.new_doc("LMS Media Asset")
		asset_doc.update(
			{
				"original_name": "lecture.mp4",
				"mime_type": "video/mp4",
				"status": "Ready",
				"is_preview_asset": is_preview_asset,
				"total_size_bytes": 1000,
				"owner_user": owner_user or self.author.email,
				"captions": rows,
			}
		)
		asset_doc.insert(ignore_permissions=True)
		return asset_doc.name

	def _listing(self, user, asset):
		"""Call get_media_captions as ``user``; return the decoded JSON rows."""
		frappe.set_user(user)
		response = get_media_captions(asset=asset)
		self.assertIsInstance(response, Response)
		self.assertEqual(response.status_code, 200)
		return json.loads(response.data.decode("utf-8"))

	def _token_of(self, listing):
		"""The playback token shared by every listed row's URL."""
		tokens = {parse_qs(urlparse(row["url"]).query)["pt"][0] for row in listing}
		self.assertEqual(len(tokens), 1, "one minted token must serve every row")
		return tokens.pop()

	def _caption_query(self, asset, user):
		"""The asset/lang/pt query of the first listed row, listed as ``user``."""
		return parse_qs(urlparse(self._listing(user, asset)[0]["url"]).query)


class TestGetMediaCaptions(CaptionTestUtils):
	def test_caption_listing_requires_entitlement(self):
		# The asset is owned by the author and is not a preview: neither an
		# unentitled learner nor the anonymous public may list its captions.
		asset = self._make_asset()
		for user in (self.learner.email, "Guest"):
			with self.subTest(user=user):
				with self.assertRaises(frappe.PermissionError):
					self._listing(user, asset)

	def test_caption_list_embeds_tokenized_urls(self):
		asset = self._make_asset()
		listing = self._listing(self.author.email, asset)  # the owner branch

		# One row per child caption row, in stored order.
		self.assertEqual([row["language_code"] for row in listing], ["en", "hi"])
		self.assertEqual([row["label"] for row in listing], ["English", "Hindi"])
		for row, lang in zip(listing, ("en", "hi"), strict=True):
			self.assertIn("/api/method/lms.lms.api_media.get_media_caption?", row["url"])
			query = parse_qs(urlparse(row["url"]).query)
			self.assertEqual(query["asset"], [asset])
			self.assertEqual(query["lang"], [lang])

		# The one token every row shares is a live playback token for this asset.
		api_media._verify_playback_token(asset, self._token_of(listing))


class TestGetMediaCaption(CaptionTestUtils):
	def test_caption_serves_vtt_content_type(self):
		# The enrolled-learner entitlement branch, not the owner shortcut: the
		# listing is minted for a learner, exactly the way a lesson page does it.
		asset = self._make_asset()
		course = self._create_course(title="Caption Serving Course", instructor=self.author.email)
		chapter = self._create_chapter("Caption Serving Chapter", course.name)
		content = json.dumps({"blocks": [{"type": "protected_video", "data": {"asset": asset}}]})
		self._create_lesson(f"Caption serving lesson {asset}", chapter.name, course.name, content)
		self._create_enrollment(self.learner.email, course.name)

		query = self._caption_query(asset, self.learner.email)
		frappe.set_user(self.learner.email)  # the <track> fetch carries the learner's session
		response = get_media_caption(asset=asset, lang="en", pt=query["pt"][0])

		self.assertIsInstance(response, Response)
		self.assertEqual(response.status_code, 200)
		self.assertTrue(response.mimetype.startswith("text/vtt"), response.mimetype)
		self.assertIn("inline", response.headers["Content-Disposition"])
		self.assertEqual(response.data, VTT_ENGLISH)

	def test_caption_requires_valid_token(self):
		asset = self._make_asset()
		for bad in ("", "not-a-token", "a.b.c"):
			with self.subTest(pt=bad):
				frappe.set_user(self.author.email)
				with self.assertRaises(frappe.PermissionError):
					get_media_caption(asset=asset, lang="en", pt=bad)

	def test_unknown_language_404s(self):
		asset = self._make_asset()
		query = self._caption_query(asset, self.author.email)
		with self.assertRaises(frappe.DoesNotExistError):
			get_media_caption(asset=asset, lang="fr", pt=query["pt"][0])

	def test_caption_file_missing_on_disk_404s(self):
		asset = self._make_asset(captions=(("en", "English", VTT_ENGLISH),))
		query = self._caption_query(asset, self.author.email)
		# Drop the attached bytes: the child row stays, the file is gone.
		for path in self.caption_paths:
			path.unlink()
		with self.assertRaises(frappe.DoesNotExistError):
			get_media_caption(asset=asset, lang="en", pt=query["pt"][0])
