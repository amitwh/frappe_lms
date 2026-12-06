# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Integration tests for the token-gated playback endpoints (bench/CI only).

The HLS tree is fabricated on disk (master + one variant + one segment + the
AES key) instead of transcoded, so the tests exercise exactly what task B5
owns: the entitlement decision at mint time, the fail-closed token gate at
fetch time, and the playlist rewriting that ties them together. Serving is
asserted on the werkzeug ``Response`` the endpoints return — the same object
frappe's handler passes straight to the wire (frappe/handler.py ``handle``).
"""

import base64
import importlib
import json
import re
import shutil
import sys
import time
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime
from werkzeug.wrappers import Response

from lms.lms import api_media
from lms.lms.api_media import (
	PLAYBACK_TOKEN_TTL,
	can_play_media,
	get_media_key,
	get_media_playlist,
	get_media_playlist_file,
	get_media_segment,
	retry_transcode,
)
from lms.lms.media_paths import hls_dir, key_path, master_path, original_path
from lms.lms.playback_token import sign_token
from lms.lms.test_helpers import BaseTestUtils

# A deterministic site key so token assertions never depend on site config.
TEST_ENCRYPTION_KEY = "unit-test-site-encryption-key-material"

# What a master holds: tags plus bare variant URIs (no segments, no key — the
# #EXT-X-KEY line lives in each variant, so only variant playlists carry the
# key endpoint's URL).
MASTER_FIXTURE = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-STREAM-INF:BANDWIDTH=4500000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"
1080p.m3u8
"""

VARIANT_FIXTURE = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-TARGETDURATION:6
#EXT-X-MEDIA-SEQUENCE:0
#EXT-X-PLAYLIST-TYPE:VOD
#EXT-X-KEY:METHOD=AES-128,URI="playback",IV=0x0123456789abcdef0123456789abcdef
#EXTINF:6.000000,
1080p_seg_0000.ts
#EXT-X-ENDLIST
"""

SEGMENT_BYTES = b"FAKE-ENCRYPTED-TS-SEGMENT-BYTES" * 8
KEY_BYTES = bytes(range(16))


class PlaybackTestUtils(BaseTestUtils):
	"""Users, an asset row with a fabricated HLS tree, and per-test cleanup."""

	def setUp(self):
		super().setUp()
		self.author = self._create_user("author-b5@example.com", "Ava", "Author", ["Course Creator"])
		self.learner = self._create_user("learner-b5@example.com", "Lee", "Learner", ["LMS Student"])
		self._require_no_moderators(self.author.email, self.learner.email)
		self.course = self._create_course(title="Media Playback Course", instructor=self.author.email)
		self.chapter = self._create_chapter("Media Playback Chapter", self.course.name)
		self.assets = []
		# Tokens are minted and verified under one key for the whole test; without
		# forcing it, a site lacking encryption_key would fail every case.
		config_patch = patch.dict(frappe.local.conf, {"encryption_key": TEST_ENCRYPTION_KEY})
		config_patch.start()
		self.addCleanup(config_patch.stop)

	def tearDown(self):
		# The savepoint rolls the rows back but not the files under private/media.
		for asset in self.assets:
			shutil.rmtree(original_path(asset, ".mp4").parent, ignore_errors=True)
			key_path(asset).unlink(missing_ok=True)
		super().tearDown()

	def _make_asset(self, status="Ready", is_preview_asset=0, owner_user=None):
		"""One LMS Media Asset row plus its fabricated HLS tree and AES key."""
		frappe.set_user("Administrator")  # rows are inserted regardless of the caller
		asset_doc = frappe.new_doc("LMS Media Asset")
		asset_doc.update(
			{
				"original_name": "intro.mp4",
				"mime_type": "video/mp4",
				"status": status,
				"is_preview_asset": is_preview_asset,
				"total_size_bytes": 1000,
				"owner_user": owner_user or self.author.email,
			}
		)
		asset_doc.insert(ignore_permissions=True)
		asset = asset_doc.name
		self.assets.append(asset)

		hls_dir(asset).mkdir(parents=True, exist_ok=True)
		master_path(asset).write_text(MASTER_FIXTURE)
		(hls_dir(asset) / "1080p.m3u8").write_text(VARIANT_FIXTURE)
		(hls_dir(asset) / "1080p_seg_0000.ts").write_bytes(SEGMENT_BYTES)
		key_file = key_path(asset)
		key_file.parent.mkdir(parents=True, exist_ok=True)
		key_file.write_bytes(KEY_BYTES)
		return asset

	def _referencing_lesson(self, asset):
		"""A lesson of the course whose content block references the asset."""
		content = json.dumps({"blocks": [{"type": "protected_video", "data": {"asset": asset}}]})
		return self._create_lesson(f"Protected video {asset}", self.chapter.name, self.course.name, content)

	def _enroll_learner(self, member=None):
		"""Enroll `member` (default: the suite's learner) into the course."""
		return self._create_enrollment(member or self.learner.email, self.course.name)

	def _mint(self, user, asset):
		"""Call get_media_playlist as `user`; return the Response."""
		frappe.set_user(user)
		return get_media_playlist(asset=asset)

	def _playlist_text(self, response):
		self.assertIsInstance(response, Response)
		self.assertEqual(response.status_code, 200)
		return response.data.decode("utf-8")

	def _master(self, user, asset):
		return self._playlist_text(self._mint(user, asset))

	def _variant(self, asset):
		"""The variant playlist fetched as a guest with the master's token."""
		query = self._query_of(self._master("Guest", asset), "get_media_playlist_file")
		frappe.set_user("Guest")
		response = get_media_playlist_file(asset=asset, name=query["name"][0], pt=query["pt"][0])
		return self._playlist_text(response)

	def _query_of(self, playlist_text, method):
		"""The parsed query of the first rewritten URL hitting `method`."""
		line = next(line for line in playlist_text.splitlines() if f"api_media.{method}?" in line)
		# The URL is the whole line for a segment or a variant, and an attribute
		# inside a tag for the key URI (#EXT-X-KEY's URI="..."). urlparse reads a
		# tag line as a fragment, so the attribute is taken out first — otherwise
		# the key's query reads as empty and the token with it is lost.
		url = line
		match = re.search(r'URI="([^"]+)"', line)
		if match:
			url = match.group(1)
		return parse_qs(urlparse(url).query)

	def _claims(self, token, asset):
		"""Decode a minted token's payload without verifying (asserts shape)."""
		payload_segment = token.split(".")[0]
		payload = json.loads(base64.urlsafe_b64decode(payload_segment + "=" * (-len(payload_segment) % 4)))
		self.assertEqual(payload["asset"], asset)
		return payload


class TestCanPlayMedia(PlaybackTestUtils):
	def test_missing_asset_is_false(self):
		self.assertFalse(can_play_media("MA-1900-00001", self.learner.email))

	def test_only_ready_status_may_play(self):
		for status in ("Uploading", "Uploaded", "Processing", "Failed"):
			with self.subTest(status=status):
				asset = self._make_asset(status=status)
				self.assertFalse(can_play_media(asset, self.author.email))

	def test_owner_may_play(self):
		asset = self._make_asset()
		self.assertTrue(can_play_media(asset, self.author.email))

	def test_moderator_may_play(self):
		moderator = self._create_user("moderator-b5@example.com", "Mona", "Moderator", ["Moderator"])
		asset = self._make_asset()
		self.assertTrue(can_play_media(asset, moderator.email))

	def test_preview_asset_is_playable_by_anyone_including_guest(self):
		asset = self._make_asset(is_preview_asset=1)
		self.assertTrue(can_play_media(asset, "Guest"))
		self.assertTrue(can_play_media(asset, self.learner.email))

	def test_guest_on_non_preview_asset_is_false(self):
		asset = self._make_asset()
		self.assertFalse(can_play_media(asset, "Guest"))

	def test_enrolled_member_of_published_referencing_course_may_play(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		self._enroll_learner()
		self.assertTrue(can_play_media(asset, self.learner.email))

	def test_expired_enrollment_window_is_false(self):
		# The enrollment row exists and the course is published, but access_until
		# has passed: the gate must consult the window, not the row's existence.
		asset = self._make_asset()
		self._referencing_lesson(asset)
		enrollment = self._enroll_learner()
		frappe.db.set_value("LMS Enrollment", enrollment.name, "access_until", add_days(now_datetime(), -1))
		self.assertFalse(can_play_media(asset, self.learner.email))

	def test_current_enrollment_window_passes(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		enrollment = self._enroll_learner()
		frappe.db.set_value("LMS Enrollment", enrollment.name, "access_until", add_days(now_datetime(), 1))
		self.assertTrue(can_play_media(asset, self.learner.email))

	def test_owner_and_moderator_are_unaffected_by_windows(self):
		# Owner and Moderator pass through branches that never read the
		# enrollment — an expired window of their own must change nothing.
		moderator = self._create_user("moderator-b5w@example.com", "Mona", "Moderator", ["Moderator"])
		asset = self._make_asset()
		self._referencing_lesson(asset)
		for member in (self.author.email, moderator.email):
			enrollment = self._enroll_learner(member)
			frappe.db.set_value(
				"LMS Enrollment", enrollment.name, "access_until", add_days(now_datetime(), -1)
			)
			self.assertTrue(can_play_media(asset, member))

	def test_enrollment_in_course_without_referencing_lesson_is_false(self):
		asset = self._make_asset()
		self._enroll_learner()
		self.assertFalse(can_play_media(asset, self.learner.email))

	def test_enrolled_but_course_unpublished_is_false(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		self._enroll_learner()
		frappe.db.set_value("LMS Course", self.course.name, "published", 0)
		self.assertFalse(can_play_media(asset, self.learner.email))

	def test_revoked_enrollment_is_false_again(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		enrollment = self._enroll_learner()
		self.assertTrue(can_play_media(asset, self.learner.email))
		frappe.delete_doc("LMS Enrollment", enrollment.name)
		self.assertFalse(can_play_media(asset, self.learner.email))

	def test_unenrolled_member_is_false(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		self.assertFalse(can_play_media(asset, self.learner.email))

	def test_instructor_of_referencing_course_may_play(self):
		# The bot-uploader workflow: the bot owns every asset, so without an
		# instructor branch no human instructor could preview their own
		# course's videos.
		bot = self._create_user("bot-uploader-b6@example.com", "Botsy", "Upload", ["Course Creator"])
		asset = self._make_asset(owner_user=bot.email)
		self._referencing_lesson(asset)
		self.assertTrue(can_play_media(asset, self.author.email))

	def test_instructor_of_unpublished_referencing_course_may_play(self):
		# The instructor grant mirrors can_access_lesson: it does not wait for
		# publication — an author must be able to check their draft's videos.
		bot = self._create_user("bot-uploader-b6@example.com", "Botsy", "Upload", ["Course Creator"])
		asset = self._make_asset(owner_user=bot.email)
		self._referencing_lesson(asset)
		frappe.db.set_value("LMS Course", self.course.name, "published", 0)
		self.assertTrue(can_play_media(asset, self.author.email))

	def test_instructor_of_another_course_is_false(self):
		other = self._create_user("instructor-b6@example.com", "Ian", "Other", ["Course Creator"])
		self._create_course(title="Instructor Branch Other Course", instructor=other.email)
		asset = self._make_asset()
		self._referencing_lesson(asset)
		self.assertFalse(can_play_media(asset, other.email))

	def test_learner_enrolled_via_prefix_sibling_asset_is_false(self):
		# The reference join matches the asset name as a quoted JSON token: a
		# lesson that names MA-…-000010 must not grant the distinct asset
		# MA-…-00001 to a learner enrolled in its course.
		asset = self._make_asset()
		self._create_lesson(
			f"Sibling reference {asset}0",
			self.chapter.name,
			self.course.name,
			json.dumps({"blocks": [{"type": "protected_video", "data": {"asset": f"{asset}0"}}]}),
		)
		self._enroll_learner()
		self.assertFalse(can_play_media(asset, self.learner.email))

	def _body_macro_lesson(self, asset):
		"""A legacy-shape lesson: the macro lives in markdown ``body``, and
		``content`` is empty — the join must read the body column to find it."""
		frappe.set_user("Administrator")
		return frappe.get_doc(
			{
				"doctype": "Course Lesson",
				"course": self.course.name,
				"chapter": self.chapter.name,
				"title": f"Legacy macro lesson {asset}",
				"body": f'Details in the video.\n\n{{{{ ProtectedVideo("{asset}") }}}}\n',
				"content": "",
			}
		).insert(ignore_permissions=True)

	def test_legacy_body_macro_lesson_grants_the_enrolled_member(self):
		asset = self._make_asset()
		self._body_macro_lesson(asset)
		self._enroll_learner()
		self.assertTrue(can_play_media(asset, self.learner.email))


class TestRetryTranscode(PlaybackTestUtils):
	"""The Failed → re-enqueue affordance (M6): one claim, one enqueue."""

	@patch("frappe.enqueue")
	def test_owner_retries_a_failed_asset(self, enqueue):
		asset = self._make_asset(status="Failed")
		frappe.set_user(self.author.email)

		retry_transcode(asset)

		self.assertEqual(frappe.db.get_value("LMS Media Asset", asset, "status"), "Uploaded")
		enqueue.assert_called_once()
		kwargs = enqueue.call_args.kwargs
		self.assertEqual(kwargs["queue"], "long")
		# The explicit timeout is the I1 fix: RQ's 1500 s default would kill
		# every transcode of a source past ~25 minutes.
		self.assertEqual(kwargs["timeout"], 14400)
		self.assertEqual(kwargs["asset_name"], asset)

	@patch("frappe.enqueue")
	def test_moderator_may_retry_a_failed_asset(self, enqueue):
		moderator = self._create_user("moderator-b6@example.com", "Mona", "Moderator", ["Moderator"])
		# Writing the User enqueues frappe's own contact creation; the mock sees
		# that too, and the assertion is about the transcode.
		enqueue.reset_mock()
		asset = self._make_asset(status="Failed")
		frappe.set_user(moderator.email)

		retry_transcode(asset)

		enqueue.assert_called_once()

	@patch("frappe.enqueue")
	def test_fellow_instructor_without_ownership_is_refused(self, enqueue):
		# Passes the global upload gate (instructor of some course) but owns
		# nothing here: the asset-level gate must refuse.
		other = self._create_user("instructor-b6@example.com", "Ian", "Other", ["Course Creator"])
		self._create_course(title="Retry Other Course", instructor=other.email)
		# The User write enqueues frappe's own contact creation; the mock sees
		# that too, and the assertion is that no transcode was queued.
		enqueue.reset_mock()
		asset = self._make_asset(status="Failed")
		frappe.set_user(other.email)

		with self.assertRaises(frappe.PermissionError):
			retry_transcode(asset)
		enqueue.assert_not_called()

	@patch("frappe.enqueue")
	def test_learner_is_refused(self, enqueue):
		asset = self._make_asset(status="Failed")
		frappe.set_user(self.learner.email)

		with self.assertRaises(frappe.PermissionError):
			retry_transcode(asset)
		enqueue.assert_not_called()

	@patch("frappe.enqueue")
	def test_only_failed_status_may_retry(self, enqueue):
		frappe.set_user(self.author.email)
		for status in ("Uploading", "Uploaded", "Processing", "Ready"):
			with self.subTest(status=status):
				asset = self._make_asset(status=status)
				with self.assertRaises(frappe.ValidationError):
					retry_transcode(asset)
		enqueue.assert_not_called()

	@patch("frappe.enqueue")
	def test_racing_second_retry_never_double_enqueues(self, enqueue):
		asset = self._make_asset(status="Failed")
		frappe.set_user(self.author.email)

		retry_transcode(asset)
		# The claim already moved the asset off Failed: a retry that raced the
		# first one (or simply repeated it) is refused — only the winner's
		# compare-and-set UPDATE enqueues a job.
		with self.assertRaises(frappe.ValidationError):
			retry_transcode(asset)

		enqueue.assert_called_once()


class TestGetMediaPlaylist(PlaybackTestUtils):
	def test_anonymous_non_preview_is_refused(self):
		asset = self._make_asset()
		with self.assertRaises(frappe.PermissionError):
			self._mint("Guest", asset)

	def test_missing_asset_is_refused_as_permission_error(self):
		# Fail closed: a nonexistent asset must not be told apart from a
		# forbidden one.
		with self.assertRaises(frappe.PermissionError):
			self._mint(self.learner.email, "MA-1900-00001")

	def test_anonymous_preview_serves_tokened_master(self):
		asset = self._make_asset(is_preview_asset=1)
		master = self._master("Guest", asset)

		self.assertIn("#EXTM3U", master)
		variant_query = self._query_of(master, "get_media_playlist_file")
		self.assertEqual(variant_query["asset"], [asset])
		self.assertEqual(variant_query["name"], ["1080p.m3u8"])
		claims = self._claims(variant_query["pt"][0], asset)
		self.assertEqual(claims["user"], "preview")

	def test_enrolled_learner_mints_with_own_identity(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._mint(self.learner.email, asset)
		self.assertEqual(response.mimetype, "application/vnd.apple.mpegurl")
		claims = self._claims(
			self._query_of(self._playlist_text(response), "get_media_playlist_file")["pt"][0], asset
		)
		self.assertEqual(claims["user"], self.learner.email)
		self.assertEqual(len(claims["sid"]), 32)  # uuid4().hex

	def test_two_mints_carry_different_session_ids(self):
		asset = self._make_asset(is_preview_asset=1)
		first = self._claims(
			self._query_of(self._master("Guest", asset), "get_media_playlist_file")["pt"][0], asset
		)
		second = self._claims(
			self._query_of(self._master("Guest", asset), "get_media_playlist_file")["pt"][0], asset
		)
		self.assertNotEqual(first["sid"], second["sid"])

	def test_enrolled_but_unpublished_course_is_refused_at_mint_time(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		self._enroll_learner()
		frappe.db.set_value("LMS Course", self.course.name, "published", 0)
		with self.assertRaises(frappe.PermissionError):
			self._mint(self.learner.email, asset)

	def test_revoked_enrollment_is_refused_on_next_mint(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		enrollment = self._enroll_learner()
		self._master(self.learner.email, asset)
		# The revocation is the administrator's to make; a learner may not
		# delete their own enrolment.
		frappe.set_user("Administrator")
		frappe.delete_doc("LMS Enrollment", enrollment.name)
		with self.assertRaises(frappe.PermissionError):
			self._mint(self.learner.email, asset)

	def test_owner_and_moderator_bypass_enrollment(self):
		moderator = self._create_user("moderator-b5@example.com", "Mona", "Moderator", ["Moderator"])
		asset = self._make_asset()
		self._master(self.author.email, asset)
		self._master(moderator.email, asset)

	def test_non_ready_asset_is_refused(self):
		asset = self._make_asset(status="Processing")
		with self.assertRaises(frappe.PermissionError):
			self._mint(self.author.email, asset)

	def test_ready_asset_without_tree_is_not_found(self):
		asset = self._make_asset()
		shutil.rmtree(hls_dir(asset))
		with self.assertRaises(frappe.DoesNotExistError):
			self._mint(self.author.email, asset)


class TestGetMediaSegment(PlaybackTestUtils):
	def _segment_query(self, asset):
		return self._query_of(self._variant(asset), "get_media_segment")

	def test_serves_segment_bytes_with_video_mp2t(self):
		asset = self._make_asset(is_preview_asset=1)
		query = self._segment_query(asset)

		frappe.set_user("Guest")
		response = get_media_segment(asset=asset, name=query["name"][0], pt=query["pt"][0])
		self.assertIsInstance(response, Response)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "video/mp2t")
		self.assertEqual(response.data, SEGMENT_BYTES)
		self.assertIn("inline", response.headers["Content-Disposition"])

	def test_guest_with_valid_token_plays_anonymous_preview(self):
		asset = self._make_asset(is_preview_asset=1)
		query = self._segment_query(asset)

		frappe.set_user("Guest")
		response = get_media_segment(asset=asset, name=query["name"][0], pt=query["pt"][0])
		self.assertEqual(response.data, SEGMENT_BYTES)

	def test_wrong_asset_token_is_refused(self):
		preview, other = self._make_asset(is_preview_asset=1), self._make_asset(is_preview_asset=1)
		query = self._segment_query(preview)

		with self.assertRaises(frappe.PermissionError):
			get_media_segment(asset=other, name=query["name"][0], pt=query["pt"][0])

	def test_tampered_token_is_refused(self):
		asset = self._make_asset(is_preview_asset=1)
		query = self._segment_query(asset)
		tampered = query["pt"][0][:-4] + ("AAAA" if query["pt"][0][-4:] != "AAAA" else "BBBB")

		with self.assertRaises(frappe.PermissionError):
			get_media_segment(asset=asset, name=query["name"][0], pt=tampered)

	def test_expired_token_is_refused(self):
		asset = self._make_asset(is_preview_asset=1)
		expired = sign_token(
			api_media.playback_hmac_key(),
			{"user": "preview", "asset": asset, "sid": "0" * 32},
			PLAYBACK_TOKEN_TTL,
			now=time.time() - PLAYBACK_TOKEN_TTL - 10,
		)
		with self.assertRaises(frappe.PermissionError):
			get_media_segment(asset=asset, name="1080p_seg_0000.ts", pt=expired)

	def test_missing_or_malformed_token_is_refused(self):
		asset = self._make_asset(is_preview_asset=1)
		for bad in ("", "not-a-token", "a.b.c"):
			with self.subTest(pt=bad):
				with self.assertRaises(frappe.PermissionError):
					get_media_segment(asset=asset, name="1080p_seg_0000.ts", pt=bad)

	def test_traversal_names_are_refused(self):
		asset = self._make_asset(is_preview_asset=1)
		pt = self._segment_query(asset)["pt"][0]
		for hostile in ("../key.bin", "..%2Fkey.bin", "..", "a b.ts", "1080p.m3u8", "hls/1080p_seg_0000.ts"):
			with self.subTest(name=hostile):
				with self.assertRaises(frappe.PermissionError):
					get_media_segment(asset=asset, name=hostile, pt=pt)


class TestGetMediaKey(PlaybackTestUtils):
	def _key_query(self, asset):
		return self._query_of(self._variant(asset), "get_media_key")

	def test_serves_sixteen_raw_bytes_with_no_store(self):
		asset = self._make_asset(is_preview_asset=1)
		query = self._key_query(asset)

		frappe.set_user("Guest")
		response = get_media_key(asset=asset, pt=query["pt"][0])
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "application/octet-stream")
		self.assertEqual(response.headers["Cache-Control"], "no-store")
		self.assertEqual(response.data, KEY_BYTES)

	def test_key_uri_in_variant_targets_the_key_endpoint(self):
		"""The #EXT-X-KEY line carries the tokened get_media_key URL, not the placeholder."""
		asset = self._make_asset(is_preview_asset=1)
		variant = self._variant(asset)
		key_line = next(line for line in variant.splitlines() if line.startswith("#EXT-X-KEY"))
		self.assertIn('URI="/api/method/lms.lms.api_media.get_media_key?', key_line)
		self.assertNotIn('URI="playback"', key_line)

	def test_wrong_asset_token_is_refused(self):
		preview, other = self._make_asset(is_preview_asset=1), self._make_asset(is_preview_asset=1)
		pt = self._key_query(preview)["pt"][0]
		with self.assertRaises(frappe.PermissionError):
			get_media_key(asset=other, pt=pt)


class TestGetMediaPlaylistFile(PlaybackTestUtils):
	def _master_pt(self, asset):
		return self._query_of(self._master("Guest", asset), "get_media_playlist_file")["pt"][0]

	def test_serves_variant_rewritten_under_the_same_token(self):
		asset = self._make_asset(is_preview_asset=1)
		master = self._master("Guest", asset)
		variant_query = self._query_of(master, "get_media_playlist_file")

		frappe.set_user("Guest")
		response = get_media_playlist_file(
			asset=asset, name=variant_query["name"][0], pt=variant_query["pt"][0]
		)
		variant = response.data.decode("utf-8")
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "application/vnd.apple.mpegurl")
		self.assertNotIn('URI="playback"', variant)
		self.assertNotIn("\n1080p_seg_0000.ts\n", variant)

		segment_query = self._query_of(variant, "get_media_segment")
		self.assertEqual(segment_query["asset"], [asset])
		self.assertEqual(segment_query["pt"], variant_query["pt"])

	def test_variant_with_foreign_token_is_refused(self):
		preview, other = self._make_asset(is_preview_asset=1), self._make_asset(is_preview_asset=1)
		pt = self._master_pt(preview)
		with self.assertRaises(frappe.PermissionError):
			get_media_playlist_file(asset=other, name="1080p.m3u8", pt=pt)

	def test_non_m3u8_name_is_refused(self):
		asset = self._make_asset(is_preview_asset=1)
		pt = self._master_pt(asset)
		for hostile in ("1080p_seg_0000.ts", "../master.m3u8", "..%2Fmaster.m3u8", "poster.jpg"):
			with self.subTest(name=hostile):
				with self.assertRaises(frappe.PermissionError):
					get_media_playlist_file(asset=asset, name=hostile, pt=pt)


class TestServingInvariants(PlaybackTestUtils):
	"""The grep-enforced rule: serving code may reach the hls tree and — only in
	get_media_key — the key file; nothing else is ever read."""

	SERVING_FUNCTIONS = (
		get_media_playlist,
		get_media_playlist_file,
		get_media_segment,
		get_media_key,
		can_play_media,
		api_media._mint_playback_token,
		api_media._verify_playback_token,
		api_media._hls_file,
		api_media._media_response,
		api_media.playback_hmac_key,
		api_media._courses_referencing,
		api_media._instructor_of_any,
		api_media._enrolled_in_published_course,
	)

	def test_no_serving_function_references_original_path(self):
		import inspect

		for function in self.SERVING_FUNCTIONS:
			with self.subTest(function=function.__name__):
				self.assertNotIn("original_path", inspect.getsource(function))

	def test_key_path_appears_only_in_get_media_key(self):
		import inspect

		for function in self.SERVING_FUNCTIONS:
			source = inspect.getsource(function)
			if function is get_media_key:
				self.assertIn("key_path", source)
			else:
				self.assertNotIn("key_path", source)
				self.assertNotIn("keys/", source)


class TestRateLimitWiring(IntegrationTestCase):
	"""Playback limiters must key logged-in viewers per user, not per IP.

	frappe's ``rate_limit`` defaults to ``user_based=False`` — the identity is
	the request IP for everyone. At one segment per 6 s of video, an IP-keyed
	budget is shared by every viewer behind one NAT (training rooms, corporate
	proxies) and the 429 fails closed onto the whole cohort. This pins the
	decorator wiring: per-user keying, the IP fallback (default
	``ip_based=True``) left intact for guests, and NAT-tolerant budgets.
	"""

	# Master mint stays tight (the entitlement gate); segments sized for 100
	# concurrent viewers per identity at ~600 fetches/h; variant/key for ABR
	# switching and seeks. Rationale lives with the constants in api_media.
	ENDPOINT_RATES = {
		"get_media_playlist": 60,
		"get_media_playlist_file": 3_600,
		"get_media_segment": 60_000,
		"get_media_key": 3_600,
	}

	def test_limiters_are_user_based_with_nat_tolerant_budgets(self):
		calls = {}

		def capturing_rate_limit(**kwargs):
			def decorator(function):
				calls[function.__name__] = dict(kwargs)
				return function

			return decorator

		# Re-import the module under a capturing rate_limit so the decorator
		# arguments themselves are asserted, then restore the really-decorated
		# module (sys.modules and the package attribute) for everything else.
		saved_module = sys.modules["lms.lms.api_media"]
		try:
			with patch("frappe.rate_limiter.rate_limit", side_effect=capturing_rate_limit):
				sys.modules.pop("lms.lms.api_media", None)
				importlib.import_module("lms.lms.api_media")
		finally:
			sys.modules["lms.lms.api_media"] = saved_module
			sys.modules["lms.lms"].api_media = saved_module

		for endpoint, limit in self.ENDPOINT_RATES.items():
			with self.subTest(endpoint=endpoint):
				kwargs = calls[endpoint]
				self.assertTrue(kwargs["user_based"])
				# Guests (preview assets) key by their IP through ip_based; it
				# must stay on so they never share one global "Guest" bucket.
				self.assertNotEqual(kwargs.get("ip_based"), False)
				self.assertEqual(kwargs["limit"], limit)
				self.assertEqual(kwargs["seconds"], 60 * 60)


class TestContentDispositionHeader(IntegrationTestCase):
	"""The shared header builder: any filename a user ever uploaded must
	produce a value gunicorn will actually put on the wire (latin-1-safe),
	with the real name preserved for browsers that read filename*."""

	def test_folds_non_ascii_into_fallback_and_encodes_filename_star(self):
		from lms.lms.api_media import content_disposition_header

		header = content_disposition_header("inline", "QA — handbook.pdf")
		self.assertTrue(header.isascii(), f"not wire-safe: {header!r}")
		# The em-dash folds to one dash; spaces and the extension survive.
		self.assertIn('filename="QA - handbook.pdf"', header)
		self.assertIn("filename*=utf-8''QA%20%E2%80%94%20handbook.pdf", header)

	def test_ascii_names_get_no_filename_star(self):
		from lms.lms.api_media import content_disposition_header

		header = content_disposition_header("attachment", "plain-report.pdf")
		self.assertEqual(header, 'attachment; filename="plain-report.pdf"')

	def test_quotes_and_crlf_are_defused(self):
		from lms.lms.api_media import content_disposition_header

		header = content_disposition_header("inline", 'we"ird\r\nna*me.pdf')
		self.assertEqual(header.count('"'), 2, header)
		self.assertNotIn("\r", header)
		self.assertNotIn("\n", header)
		self.assertIn("we'ird", header)
		self.assertTrue(header.isascii(), f"not wire-safe: {header!r}")

	def test_empty_name_falls_back_to_document(self):
		from lms.lms.api_media import content_disposition_header

		self.assertEqual(content_disposition_header("inline", ""), 'inline; filename="document"')
