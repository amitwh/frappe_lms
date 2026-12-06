# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Integration tests for the chunked media upload endpoints (bench/CI only).

The HTTP transport is stubbed — ``frappe.local.request`` carries the raw or
multipart body a real request would — while everything behind it (permission
gates, part files under private/media, received_bytes accounting, magic-byte
validation, the transcode enqueue) runs for real against the site DB.
"""

import io
import shutil
from contextlib import contextmanager
from unittest.mock import patch

import frappe

from lms.lms import api_media
from lms.lms.api_media import (
	MAX_CHUNK_BYTES,
	MAX_TOTAL_BYTES,
	can_upload_media,
	complete_media_upload,
	init_media_upload,
	put_media_chunk,
)
from lms.lms.media_paths import asset_dir, original_path
from lms.lms.test_helpers import BaseTestUtils

MP4_HEAD = b"\x00\x00\x00\x1cftypisom\x00\x00\x02\x00isomiso2avc1mp41"
QUICKTIME_HEAD = b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x08qt  "
MATROSKA_HEAD = b"\x1a\x45\xdf\xa3\x42\x82\x84matroska"


class _FakeRequest:
	"""The werkzeug request surface put_media_chunk reads: files, get_data."""

	def __init__(self, data=b"", files=None):
		self._data = data
		self.files = files if files is not None else {}
		self.content_type = "application/octet-stream"

	def get_data(self):
		return self._data


@contextmanager
def _request(**kwargs):
	"""Stand in for frappe.local.request, restoring whatever was there before."""
	original = getattr(frappe.local, "request", None)
	frappe.local.request = _FakeRequest(**kwargs)
	try:
		yield
	finally:
		frappe.local.request = original


def _raw_body(data):
	return _request(data=data)


def _multipart_body(data):
	return _request(files={"file": io.BytesIO(data)})


def _video_bytes(mime: str, size: int) -> bytes:
	"""Exactly `size` bytes that sniff as `mime` (needs ≥ 12 for ftyp, ≥ 4 for EBML)."""
	head = {
		"video/mp4": MP4_HEAD,
		"video/quicktime": QUICKTIME_HEAD,
		"video/x-matroska": MATROSKA_HEAD,
	}[mime]
	return head[:size] + b"\x00" * max(size - len(head), 0)


class MediaUploadTestUtils(BaseTestUtils):
	"""Users and per-test cleanup shared by the upload endpoint tests."""

	def setUp(self):
		super().setUp()
		self.author = self._create_user("author-b2@example.com", "Ava", "Author", ["Course Creator"])
		self.learner = self._create_user("learner-b2@example.com", "Lee", "Learner", ["LMS Student"])
		self._require_no_moderators(self.author.email, self.learner.email)
		self.course = self._create_course(title="Media Upload Course", instructor=self.author.email)
		self.assets = []

	def tearDown(self):
		# The savepoint rolls the rows back but not the files under private/media.
		for asset in self.assets:
			# original_path composes without mkdir-ing; asset_dir would resurrect
			# the directory just so rmtree could remove it again.
			shutil.rmtree(original_path(asset, ".mp4").parent, ignore_errors=True)
		super().tearDown()

	def _init(self, user, **overrides):
		"""Init an upload as `user`, defaulting to a valid 9-byte MP4."""
		frappe.set_user(user)
		defaults = {
			"file_name": "intro.mp4",
			"total_size": 9,
			"content_type": "video/mp4",
		}
		defaults.update(overrides)
		asset = init_media_upload(**defaults)
		self.assets.append(asset)
		return asset

	def _put(self, user, asset, seq, data):
		frappe.set_user(user)
		with _raw_body(data):
			return put_media_chunk(asset=asset, seq=seq)

	def _put_all(self, user, asset, payload, chunk_size):
		chunks = [payload[i : i + chunk_size] for i in range(0, len(payload), chunk_size)]
		last = None
		for seq, chunk in enumerate(chunks):
			last = self._put(user, asset, seq, chunk)
		return last


class TestCanUploadMedia(MediaUploadTestUtils):
	def test_bare_learner_cannot_upload(self):
		frappe.set_user(self.learner.email)
		self.assertFalse(can_upload_media())

	def test_course_instructor_can_upload(self):
		frappe.set_user(self.author.email)
		self.assertTrue(can_upload_media())

	def test_moderator_can_upload(self):
		moderator = self._create_user("moderator-b2@example.com", "Mona", "Moderator", ["Moderator"])
		frappe.set_user(moderator.email)
		self.assertTrue(can_upload_media())


class TestInitMediaUpload(MediaUploadTestUtils):
	def test_init_creates_uploading_asset(self):
		asset = self._init(self.author.email, total_size=1024, file_name="safety.mp4")

		self.assertRegex(asset, r"^MA-\d{4}-\d{5}$")
		row = frappe.db.get_value(
			"LMS Media Asset",
			asset,
			["original_name", "mime_type", "status", "total_size_bytes", "owner_user", "received_bytes"],
			as_dict=True,
		)
		self.assertEqual(row.original_name, "safety.mp4")
		self.assertEqual(row.mime_type, "video/mp4")
		self.assertEqual(row.status, "Uploading")
		self.assertEqual(row.total_size_bytes, 1024)
		self.assertEqual(row.owner_user, self.author.email)
		self.assertEqual(row.received_bytes, 0)

	def test_init_accepts_every_whitelisted_mime(self):
		for mime in ("video/quicktime", "video/x-matroska"):
			with self.subTest(mime=mime):
				asset = self._init(self.author.email, content_type=mime)
				self.assertEqual(frappe.db.get_value("LMS Media Asset", asset, "mime_type"), mime)

	def test_init_rejects_unsupported_mime(self):
		frappe.set_user(self.author.email)
		for content_type in ("video/x-msvideo", "application/pdf", ""):
			with self.subTest(content_type=content_type):
				with self.assertRaises(frappe.ValidationError):
					init_media_upload(file_name="f", total_size=10, content_type=content_type)

	def test_init_rejects_size_out_of_bounds(self):
		frappe.set_user(self.author.email)
		for total_size in (0, -1, MAX_TOTAL_BYTES + 1):
			with self.subTest(total_size=total_size):
				with self.assertRaises(frappe.ValidationError):
					init_media_upload(file_name="f.mp4", total_size=total_size, content_type="video/mp4")

	def test_init_rejects_learner(self):
		frappe.set_user(self.learner.email)
		with self.assertRaises(frappe.PermissionError):
			init_media_upload(file_name="f.mp4", total_size=10, content_type="video/mp4")


class TestPutMediaChunk(MediaUploadTestUtils):
	def test_chunk_writes_part_and_accounts_bytes(self):
		asset = self._init(self.author.email, total_size=len(MP4_HEAD) + len(b"tail!!"))
		first = self._put(self.author.email, asset, 0, MP4_HEAD)
		second = self._put(self.author.email, asset, 1, b"tail!!")

		self.assertEqual(first, {"received_seqs": [0]})
		self.assertEqual(second, {"received_seqs": [0, 1]})
		self.assertTrue((asset_dir(asset) / "parts" / "part-00000").exists())
		self.assertTrue((asset_dir(asset) / "parts" / "part-00001").exists())
		self.assertEqual(
			frappe.db.get_value("LMS Media Asset", asset, "received_bytes"), len(MP4_HEAD) + len(b"tail!!")
		)

	def test_chunk_multipart_fallback(self):
		"""A single multipart `file` field rides the same path; seq arrives as a string."""
		asset = self._init(self.author.email, total_size=4)
		frappe.set_user(self.author.email)
		with _multipart_body(MP4_HEAD[:4]):
			result = put_media_chunk(asset=asset, seq="0")

		self.assertEqual(result, {"received_seqs": [0]})
		self.assertEqual((asset_dir(asset) / "parts" / "part-00000").read_bytes(), MP4_HEAD[:4])

	def test_chunk_rejects_non_owner(self):
		asset = self._init(self.author.email, total_size=4)
		with self.assertRaises(frappe.PermissionError):
			self._put(self.learner.email, asset, 0, b"data")

	def test_chunk_allows_moderator_on_foreign_asset(self):
		moderator = self._create_user("moderator-b2@example.com", "Mona", "Moderator", ["Moderator"])
		asset = self._init(self.author.email, total_size=4)
		result = self._put(moderator.email, asset, 0, b"data")
		self.assertEqual(result, {"received_seqs": [0]})

	def test_chunk_rejects_unknown_asset(self):
		self._init(self.author.email, total_size=4)
		with self.assertRaises(frappe.DoesNotExistError):
			self._put(self.author.email, "MA-1900-00001", 0, b"data")

	def test_chunk_rejects_seq_out_of_bounds(self):
		asset = self._init(self.author.email, total_size=8)
		for seq in (-1, 100_001):
			with self.subTest(seq=seq):
				with self.assertRaises(frappe.ValidationError):
					self._put(self.author.email, asset, seq, b"data")
		# A sequence that is not a number never reaches the body: the
		# framework's own type gate refuses the call.
		with self.subTest(seq="abc"):
			with self.assertRaises(frappe.exceptions.FrappeTypeError):
				self._put(self.author.email, asset, "abc", b"data")

	def test_chunk_rejects_oversized_body(self):
		asset = self._init(self.author.email, total_size=MAX_CHUNK_BYTES + 1)
		with self.assertRaises(frappe.ValidationError):
			self._put(self.author.email, asset, 0, b"\x00" * (MAX_CHUNK_BYTES + 1))

	def test_chunk_rejects_bytes_beyond_declared_total(self):
		"""total_size is a ceiling enforced at put time, not only at complete."""
		asset = self._init(self.author.email, total_size=10)
		self._put(self.author.email, asset, 0, b"0123456789")  # exactly the declaration
		with self.assertRaises(frappe.ValidationError):
			self._put(self.author.email, asset, 1, b"x")  # one byte past it

		# A re-sent part replaces the old one, so its previous size must leave
		# the running total: an equal re-send fits, a larger one does not.
		self._put(self.author.email, asset, 0, b"0123456789")
		with self.assertRaises(frappe.ValidationError):
			self._put(self.author.email, asset, 0, b"0123456789!")

		self.assertEqual(frappe.db.get_value("LMS Media Asset", asset, "received_bytes"), 10)
		self.assertFalse((asset_dir(asset) / "parts" / "part-00001").exists())
		self.assertEqual((asset_dir(asset) / "parts" / "part-00000").read_bytes(), b"0123456789")

	def test_chunk_rejects_empty_body(self):
		asset = self._init(self.author.email, total_size=4)
		with self.assertRaises(frappe.ValidationError):
			self._put(self.author.email, asset, 0, b"")

	def test_chunk_rejects_asset_past_upload_stage(self):
		asset = self._init(self.author.email, total_size=4)
		frappe.db.set_value("LMS Media Asset", asset, "status", "Ready")
		with self.assertRaises(frappe.ValidationError):
			self._put(self.author.email, asset, 0, b"data")


class TestCompleteMediaUpload(MediaUploadTestUtils):
	def _complete(self, user, asset):
		frappe.set_user(user)
		with patch("frappe.enqueue") as enqueue:
			returned = complete_media_upload(asset=asset)
		return returned, enqueue

	def test_happy_path_assembles_enqueues_and_cleans_parts(self):
		payload = _video_bytes("video/mp4", 50_000)
		asset = self._init(self.author.email, total_size=len(payload))
		self._put_all(self.author.email, asset, payload, 16 * 1024)

		returned, enqueue = self._complete(self.author.email, asset)

		self.assertEqual(returned, asset)
		enqueue.assert_called_once_with(
			"lms.lms.media_transcode.transcode_asset",
			queue="long",
			enqueue_after_commit=True,
			timeout=14400,
			asset_name=asset,
		)
		self.assertEqual(frappe.db.get_value("LMS Media Asset", asset, "status"), "Uploaded")
		self.assertEqual((asset_dir(asset) / "original.mp4").read_bytes(), payload)
		self.assertFalse((asset_dir(asset) / "parts").exists())

	def test_happy_path_for_every_whitelisted_mime(self):
		for mime, suffix in (
			("video/quicktime", ".mov"),
			("video/x-matroska", ".mkv"),
		):
			with self.subTest(mime=mime):
				payload = _video_bytes(mime, 9_000)
				asset = self._init(
					self.author.email,
					total_size=len(payload),
					content_type=mime,
					file_name=f"video{suffix}",
				)
				self._put_all(self.author.email, asset, payload, 4 * 1024)
				self._complete(self.author.email, asset)
				self.assertEqual((asset_dir(asset) / f"original{suffix}").read_bytes(), payload)

	def test_complete_twice_returns_name_without_reenqueueing(self):
		"""A second complete after Uploaded is an idempotent no-op."""
		payload = _video_bytes("video/mp4", 12)
		asset = self._init(self.author.email, total_size=len(payload))
		self._put_all(self.author.email, asset, payload, 6)

		frappe.set_user(self.author.email)
		with patch("frappe.enqueue") as enqueue:
			first = complete_media_upload(asset=asset)
			second = complete_media_upload(asset=asset)

		self.assertEqual(first, asset)
		self.assertEqual(second, asset)
		self.assertEqual(enqueue.call_count, 1)

	def test_complete_that_loses_the_claim_does_not_assemble(self):
		"""Two racers both read status Uploading; only the one whose conditional
		UPDATE flips it assembles — the loser returns the name untouched."""
		payload = _video_bytes("video/mp4", 12)
		asset = self._init(self.author.email, total_size=len(payload))
		self._put_all(self.author.email, asset, payload, 6)

		received_seqs = api_media._received_seqs

		def winner_commits_mid_request(asset_arg):
			# Interposed between this request's status read and its claim, the
			# winning request's transaction commits.
			frappe.db.set_value("LMS Media Asset", asset, "status", "Uploaded")
			return received_seqs(asset_arg)

		frappe.set_user(self.author.email)
		with (
			patch("frappe.enqueue") as enqueue,
			patch("lms.lms.api_media._received_seqs", side_effect=winner_commits_mid_request),
		):
			returned = complete_media_upload(asset=asset)

		self.assertEqual(returned, asset)
		enqueue.assert_not_called()
		# The loser assembled no original of its own and left the parts alone.
		self.assertFalse((asset_dir(asset) / "original.mp4").exists())
		self.assertTrue((asset_dir(asset) / "parts").exists())

	def test_complete_rejects_seq_gap_and_stays_resumable(self):
		payload = _video_bytes("video/mp4", 12)
		asset = self._init(self.author.email, total_size=len(payload))
		self._put(self.author.email, asset, 0, payload[:6])
		# The last chunk is short, so filling the gap never puts more than
		# the declared size on disk: the ceiling is on the bytes that land.
		self._put(self.author.email, asset, 2, payload[6:10])

		with self.assertRaises(frappe.ValidationError):
			self._complete(self.author.email, asset)

		self.assertEqual(frappe.db.get_value("LMS Media Asset", asset, "status"), "Uploading")
		# The gap is fillable: the upload resumes instead of restarting.
		self._put(self.author.email, asset, 1, payload[6:8])
		self._put(self.author.email, asset, 2, payload[8:])
		self._complete(self.author.email, asset)
		self.assertEqual(frappe.db.get_value("LMS Media Asset", asset, "status"), "Uploaded")

	def test_complete_rejects_size_mismatch(self):
		payload = _video_bytes("video/mp4", 12)
		asset = self._init(self.author.email, total_size=len(payload) + 5)
		self._put_all(self.author.email, asset, payload, 6)

		with self.assertRaises(frappe.ValidationError):
			self._complete(self.author.email, asset)

		self.assertEqual(frappe.db.get_value("LMS Media Asset", asset, "status"), "Uploading")
		self.assertFalse((asset_dir(asset) / ".assembling").exists())

	def test_complete_rejects_magic_mismatch_and_marks_failed(self):
		asset = self._init(self.author.email, total_size=12)
		self._put_all(self.author.email, asset, b"PNG whatever!!"[:12], 6)

		# The endpoint commits the Failed marker so it survives the request
		# rollback; a real commit here would dissolve the suite's savepoint.
		with patch.object(frappe.db, "commit"):
			with self.assertRaises(frappe.ValidationError):
				self._complete(self.author.email, asset)

		row = frappe.db.get_value("LMS Media Asset", asset, ["status", "error"], as_dict=True)
		self.assertEqual(row.status, "Failed")
		self.assertIn("video/mp4", row.error)
		self.assertFalse((asset_dir(asset) / ".assembling").exists())

	def test_complete_rejects_cross_container_lie(self):
		"""A matroska declared as mp4 fails magic validation, not just junk bytes."""
		payload = _video_bytes("video/x-matroska", 12)
		asset = self._init(self.author.email, total_size=len(payload), content_type="video/mp4")
		self._put_all(self.author.email, asset, payload, 6)

		with patch.object(frappe.db, "commit"):
			with self.assertRaises(frappe.ValidationError):
				self._complete(self.author.email, asset)
		self.assertEqual(frappe.db.get_value("LMS Media Asset", asset, "status"), "Failed")

	def test_complete_rejects_non_owner(self):
		asset = self._init(self.author.email, total_size=12)
		self._put_all(self.author.email, asset, _video_bytes("video/mp4", 12), 6)
		frappe.set_user(self.learner.email)
		with self.assertRaises(frappe.PermissionError):
			complete_media_upload(asset=asset)

	def test_complete_rejects_empty_upload(self):
		asset = self._init(self.author.email, total_size=12)
		frappe.set_user(self.author.email)
		with self.assertRaises(frappe.ValidationError):
			complete_media_upload(asset=asset)

	def test_complete_rejects_asset_past_upload_stage(self):
		payload = _video_bytes("video/mp4", 12)
		asset = self._init(self.author.email, total_size=len(payload))
		self._put_all(self.author.email, asset, payload, 6)
		frappe.db.set_value("LMS Media Asset", asset, "status", "Ready")
		frappe.set_user(self.author.email)
		with self.assertRaises(frappe.ValidationError):
			complete_media_upload(asset=asset)
