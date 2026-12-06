# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Bench tests for the enqueued transcode job lms.lms.media_transcode.

The ffmpeg/ffprobe subprocesses are faked (they create the output tree the
real ladder would); everything around them — the status machine, the staging
directory swap, the key material under private/media/keys, the failure
surfacing — runs for real against the site DB and filesystem. Real-binary
behaviour is covered by lms/lms/test_ffmpeg_ladder.py, which runs ffmpeg.
"""

import shutil
import stat
from unittest.mock import patch

import frappe

from lms.lms import media_transcode
from lms.lms.ffmpeg_ladder import LADDER, MASTER_NAME, POSTER_NAME
from lms.lms.media_paths import asset_dir, hls_dir, key_path, original_path
from lms.lms.media_transcode import transcode_asset
from lms.lms.test_helpers import BaseTestUtils

ASSET_PARAMS = {
	"doctype": "LMS Media Asset",
	"original_name": "intro.mp4",
	"mime_type": "video/mp4",
	"status": "Uploaded",
	"total_size_bytes": 9,
	"owner_user": frappe.session.user,
}


class MediaTranscodeTestUtils(BaseTestUtils):
	def setUp(self):
		super().setUp()
		self.asset = frappe.get_doc(dict(ASSET_PARAMS)).insert(ignore_permissions=True)
		# The private media root without touching it: original_path composes
		# without mkdir-ing, unlike asset_dir.
		self.base = original_path(self.asset.name, ".mp4").parent.parent

	def tearDown(self):
		# The savepoint rolls the rows back but not the files under private/media.
		# original_path composes without mkdir-ing, unlike asset_dir.
		shutil.rmtree(original_path(self.asset.name, ".mp4", base=self.base).parent, ignore_errors=True)
		key_path(self.asset.name, base=self.base).unlink(missing_ok=True)
		# A failed transcode commits the Failed marker before it re-raises -
		# frappe's job runner rolls a failed job back - and that commit takes
		# the savepoint and the fixture row with it. The row goes here, and
		# a fresh savepoint goes down so the base teardown still has one to
		# roll back.
		if frappe.db.exists("LMS Media Asset", self.asset.name):
			frappe.delete_doc("LMS Media Asset", self.asset.name, ignore_permissions=True, force=True)
			frappe.db.commit()
		frappe.db.savepoint("lms_test")
		super().tearDown()

	def _write_original(self):
		original = original_path(self.asset.name, ".mp4", base=self.base)
		original.parent.mkdir(parents=True, exist_ok=True)
		original.write_bytes(b"\x00\x00\x00\x18ftypisomfake-video-bytes")
		return original

	def _fake_ladder(self):
		"""Create the tree the real ladder would and report a fake duration."""

		def run(original, staging_dir, key_info_path):
			self.observed_status = frappe.db.get_value("LMS Media Asset", self.asset.name, "status")
			self.observed_key_info = key_info_path.read_text()
			# Pins the staging-swap contract mid-run: the ladder builds only
			# into the .tmp staging dir, never the served path — which the job
			# has already cleared. A regression to direct-build-into-hls/ fails
			# every test that uses this fake.
			self.assertTrue(staging_dir.name.endswith(media_transcode.HLS_TMP_SUFFIX))
			self.assertFalse(hls_dir(self.asset.name, base=self.base).exists())
			staging_dir.mkdir(parents=True, exist_ok=True)
			(staging_dir / MASTER_NAME).write_text("#EXTM3U\nfake-master\n")
			for name, _height, _bitrate in LADDER:
				(staging_dir / f"{name}.m3u8").write_text(f"#EXT-X-KEY fake {name}\n")
				(staging_dir / f"{name}_seg_0000.ts").write_bytes(b"\x47" + b"\x00" * 187)
			(staging_dir / POSTER_NAME).write_bytes(b"fake-poster")
			return {"duration_seconds": 7.5}

		return run


class TestTranscodeAsset(MediaTranscodeTestUtils):
	def test_uploaded_asset_becomes_ready_with_duration_and_tree(self):
		self._write_original()
		with patch.object(media_transcode.ffmpeg_ladder, "transcode", side_effect=self._fake_ladder()):
			transcode_asset(self.asset.name)

		row = frappe.db.get_value(
			"LMS Media Asset", self.asset.name, ["status", "duration_seconds", "error"], as_dict=True
		)
		self.assertEqual(row.status, "Ready")
		self.assertEqual(row.duration_seconds, 7.5)
		self.assertEqual(row.error, "")
		# The job observed itself mid-flight, after the Processing write.
		self.assertEqual(self.observed_status, "Processing")
		# The staging dir landed at the real hls dir in one rename.
		target = hls_dir(self.asset.name, base=self.base)
		self.assertTrue((target / MASTER_NAME).is_file())
		self.assertTrue((target / POSTER_NAME).is_file())
		self.assertFalse(target.with_name(target.name + media_transcode.HLS_TMP_SUFFIX).exists())

	def test_key_material_lands_outside_asset_tree_and_key_info_is_cleaned_up(self):
		self._write_original()
		with patch.object(media_transcode.ffmpeg_ladder, "transcode", side_effect=self._fake_ladder()):
			transcode_asset(self.asset.name)

		key = key_path(self.asset.name, base=self.base)
		self.assertEqual(len(key.read_bytes()), 16)
		self.assertEqual(stat.S_IMODE(key.stat().st_mode), 0o600)
		self.assertFalse(key.is_relative_to(asset_dir(self.asset.name, base=self.base)))
		self.assertFalse((asset_dir(self.asset.name, base=self.base) / "key_info").exists())

	def test_key_info_points_at_the_written_key_file(self):
		self._write_original()
		with patch.object(media_transcode.ffmpeg_ladder, "transcode", side_effect=self._fake_ladder()):
			transcode_asset(self.asset.name)

		key = key_path(self.asset.name, base=self.base)
		lines = self.observed_key_info.splitlines()
		self.assertEqual(lines[0], "playback")
		self.assertEqual(lines[1], str(key))
		self.assertEqual(len(lines[2]), 32)

	def test_ready_asset_is_a_noop(self):
		self._write_original()
		frappe.db.set_value("LMS Media Asset", self.asset.name, {"status": "Ready", "duration_seconds": 3.5})
		fake = self._fake_ladder()
		with patch.object(media_transcode.ffmpeg_ladder, "transcode", side_effect=fake):
			transcode_asset(self.asset.name)

		row = frappe.db.get_value(
			"LMS Media Asset", self.asset.name, ["status", "duration_seconds"], as_dict=True
		)
		self.assertEqual(row.status, "Ready")
		self.assertEqual(row.duration_seconds, 3.5)
		self.assertFalse(hasattr(self, "observed_status"), "the ladder must not run for a Ready asset")

	def test_ladder_failure_marks_failed_with_error_and_clears_the_tree(self):
		self._write_original()

		def explode(original, staging_dir, key_info_path):
			staging_dir.mkdir(parents=True, exist_ok=True)
			(staging_dir / MASTER_NAME).write_text("#EXTM3U partial\n")
			raise RuntimeError("ffmpeg exploded: unknown encoder")

		with (
			patch.object(media_transcode.ffmpeg_ladder, "transcode", side_effect=explode),
			self.assertRaises(RuntimeError),
		):
			transcode_asset(self.asset.name)

		row = frappe.db.get_value("LMS Media Asset", self.asset.name, ["status", "error"], as_dict=True)
		self.assertEqual(row.status, "Failed")
		self.assertIn("ffmpeg exploded: unknown encoder", row.error)
		target = hls_dir(self.asset.name, base=self.base)
		self.assertFalse(target.exists(), "a failed transcode must leave no partial hls tree")
		self.assertFalse(target.with_name(target.name + media_transcode.HLS_TMP_SUFFIX).exists())

	def test_stale_tree_from_an_earlier_run_is_cleared(self):
		self._write_original()
		target = hls_dir(self.asset.name, base=self.base)
		target.mkdir(parents=True)
		(target / MASTER_NAME).write_text("#EXTM3U STALE\n")
		(target / "stale_seg_0000.ts").write_bytes(b"stale")

		with patch.object(media_transcode.ffmpeg_ladder, "transcode", side_effect=self._fake_ladder()):
			transcode_asset(self.asset.name)

		self.assertNotIn("STALE", (target / MASTER_NAME).read_text())
		self.assertFalse((target / "stale_seg_0000.ts").exists())

	def test_failed_asset_can_retry_to_ready(self):
		self._write_original()
		frappe.db.set_value(
			"LMS Media Asset", self.asset.name, {"status": "Failed", "error": "earlier crash"}
		)
		with patch.object(media_transcode.ffmpeg_ladder, "transcode", side_effect=self._fake_ladder()):
			transcode_asset(self.asset.name)

		row = frappe.db.get_value("LMS Media Asset", self.asset.name, ["status", "error"], as_dict=True)
		self.assertEqual(row.status, "Ready")
		self.assertEqual(row.error, "")


class TestTranscodeAssetGuards(MediaTranscodeTestUtils):
	def test_missing_asset_raises_does_not_exist(self):
		with self.assertRaises(frappe.DoesNotExistError):
			transcode_asset("MA-2099-99999")

	def test_unsupported_mime_type_fails_the_asset(self):
		frappe.db.set_value("LMS Media Asset", self.asset.name, "mime_type", "video/x-flv")
		self._write_original()
		with (
			patch.object(media_transcode.ffmpeg_ladder, "transcode", side_effect=self._fake_ladder()),
			self.assertRaises(Exception),
		):
			transcode_asset(self.asset.name)

		row = frappe.db.get_value("LMS Media Asset", self.asset.name, ["status", "error"], as_dict=True)
		self.assertEqual(row.status, "Failed")
		self.assertIn("video/x-flv", row.error)
