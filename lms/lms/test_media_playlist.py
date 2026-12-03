# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Standalone tests for lms.lms.media_playlist — no frappe site required.

Runs anywhere from the repo root: ``python3 -m unittest lms.lms.test_media_playlist``.
The playlists below mirror what task B4's ffmpeg ladder actually writes: a master
whose variant URIs are bare ``<name>.m3u8`` lines, and variants whose segment
URIs are bare ``<name>.ts`` lines plus the ``URI="playback"`` key placeholder.
"""

import base64
import json
import unittest
from urllib.parse import parse_qs, urlparse

from lms.lms.media_playlist import (
	FILE_NAME_PATTERN,
	key_url,
	playlist_file_url,
	rewrite_playlist,
	segment_url,
)
from lms.lms.playback_token import sign_token, verify_token

KEY = b"unit-test-signing-key-material"
ASSET = "MA-2026-00042"
TOKEN = sign_token(
	KEY, {"user": "learner@example.com", "asset": ASSET, "sid": "sess-1"}, 300, now=1_800_000_000.0
)

MASTER = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-STREAM-INF:BANDWIDTH=4500000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"
1080p.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720,CODECS="avc1.640028,mp4a.40.2"
720p.m3u8
"""

VARIANT = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-TARGETDURATION:6
#EXT-X-MEDIA-SEQUENCE:0
#EXT-X-PLAYLIST-TYPE:VOD
#EXT-X-KEY:METHOD=AES-128,URI="playback",IV=0x0123456789abcdef0123456789abcdef
#EXTINF:6.000000,
1080p_seg_0000.ts
#EXTINF:6.000000,
1080p_seg_0001.ts
#EXT-X-ENDLIST
"""


def rewritten_lines(text):
	return rewrite_playlist(text, ASSET, TOKEN).splitlines()


class TestURLShapes(unittest.TestCase):
	def test_segment_url_shape(self):
		self.assertEqual(
			segment_url(ASSET, "1080p_seg_0000.ts", TOKEN),
			f"/api/method/lms.lms.api_media.get_media_segment?asset={ASSET}&name=1080p_seg_0000.ts&pt={TOKEN}",
		)

	def test_playlist_file_url_shape(self):
		self.assertEqual(
			playlist_file_url(ASSET, "1080p.m3u8", TOKEN),
			f"/api/method/lms.lms.api_media.get_media_playlist_file?asset={ASSET}&name=1080p.m3u8&pt={TOKEN}",
		)

	def test_key_url_shape_has_no_name_parameter(self):
		self.assertEqual(
			key_url(ASSET, TOKEN),
			f"/api/method/lms.lms.api_media.get_media_key?asset={ASSET}&pt={TOKEN}",
		)


class TestRewriteMaster(unittest.TestCase):
	def test_variant_uris_become_playlist_file_urls(self):
		lines = rewritten_lines(MASTER)
		self.assertIn(playlist_file_url(ASSET, "1080p.m3u8", TOKEN), lines)
		self.assertIn(playlist_file_url(ASSET, "720p.m3u8", TOKEN), lines)

	def test_master_tags_untouched(self):
		rewritten = rewrite_playlist(MASTER, ASSET, TOKEN)
		self.assertIn(
			'#EXT-X-STREAM-INF:BANDWIDTH=4500000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2"',
			rewritten,
		)
		self.assertTrue(rewritten.startswith("#EXTM3U"))
		self.assertIn("#EXT-X-VERSION:3", rewritten)

	def test_no_raw_variant_uri_survives(self):
		rewritten = rewrite_playlist(MASTER, ASSET, TOKEN)
		for line in rewritten.splitlines():
			if not line.startswith("#") and line.strip():
				self.assertTrue(line.startswith("/api/method/lms.lms.api_media."), line)


class TestRewriteVariant(unittest.TestCase):
	def test_segment_uris_become_segment_urls(self):
		lines = rewritten_lines(VARIANT)
		self.assertIn(segment_url(ASSET, "1080p_seg_0000.ts", TOKEN), lines)
		self.assertIn(segment_url(ASSET, "1080p_seg_0001.ts", TOKEN), lines)

	def test_key_placeholder_rewritten_exactly_once(self):
		rewritten = rewrite_playlist(VARIANT, ASSET, TOKEN)
		self.assertNotIn('URI="playback"', rewritten)
		self.assertEqual(rewritten.count(f'URI="{key_url(ASSET, TOKEN)}"'), 1)
		# The rest of the EXT-X-KEY line — method and IV — is untouched.
		key_line = next(line for line in rewritten.splitlines() if line.startswith("#EXT-X-KEY"))
		self.assertIn("METHOD=AES-128", key_line)
		self.assertIn("IV=0x0123456789abcdef0123456789abcdef", key_line)

	def test_unquoted_key_placeholder_also_rewritten(self):
		line = "#EXT-X-KEY:METHOD=AES-128,URI=playback,IV=0x0123"
		rewritten = rewrite_playlist(line, ASSET, TOKEN)
		self.assertEqual(rewritten, f"#EXT-X-KEY:METHOD=AES-128,URI={key_url(ASSET, TOKEN)},IV=0x0123")

	def test_inf_and_other_tags_untouched(self):
		lines = rewritten_lines(VARIANT)
		self.assertIn("#EXTINF:6.000000,", lines)
		self.assertIn("#EXT-X-PLAYLIST-TYPE:VOD", lines)
		self.assertIn("#EXT-X-ENDLIST", lines)


class TestRewriteURIForms(unittest.TestCase):
	def test_absolute_segment_uri_rewritten_by_basename(self):
		line = "https://cdn.example.com/hls/seg-1.ts"
		self.assertEqual(
			rewrite_playlist(line, ASSET, TOKEN),
			segment_url(ASSET, "seg-1.ts", TOKEN),
		)

	def test_relative_segment_uri_with_subdirectory_rewritten_by_basename(self):
		self.assertEqual(
			rewrite_playlist("subdir/seg-1.ts", ASSET, TOKEN),
			segment_url(ASSET, "seg-1.ts", TOKEN),
		)

	def test_quoted_uri_attribute_inside_tag_rewritten(self):
		line = '#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="English",URI="480p.m3u8"'
		rewritten = rewrite_playlist(line, ASSET, TOKEN)
		self.assertEqual(
			rewritten,
			f'#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="English",URI="{playlist_file_url(ASSET, "480p.m3u8", TOKEN)}"',
		)

	def test_quoted_init_segment_uri_inside_tag_rewritten(self):
		line = '#EXT-X-MAP:URI="init-0.ts"'
		self.assertEqual(
			rewrite_playlist(line, ASSET, TOKEN),
			f'#EXT-X-MAP:URI="{segment_url(ASSET, "init-0.ts", TOKEN)}"',
		)

	def test_non_media_uri_line_untouched(self):
		line = "poster.jpg"
		self.assertEqual(rewrite_playlist(line, ASSET, TOKEN), line)

	def test_blank_lines_and_whitespace_preserved_as_lines(self):
		text = "#EXTM3U\n\n1080p.m3u8\n"
		rewritten = rewrite_playlist(text, ASSET, TOKEN)
		self.assertEqual(rewritten.splitlines()[1], "")
		self.assertTrue(rewritten.endswith("\n"))

	def test_trailing_newline_preserved(self):
		self.assertTrue(rewrite_playlist(VARIANT, ASSET, TOKEN).endswith("\n"))
		self.assertFalse(rewrite_playlist("#EXTM3U", ASSET, TOKEN).endswith("\n"))


class TestFailClosedOnUnservableNames(unittest.TestCase):
	def test_unservable_segment_basename_raises(self):
		# Only the basename is ever served, so directory components can never
		# traverse; what must fail closed is a basename no endpoint would accept.
		for hostile in ("a b.ts", "..\\evil.ts", "dir/seg name.ts", "x/..ts", "..%2Fkey.bin.ts", "?q=1.ts"):
			with self.subTest(hostile=hostile):
				with self.assertRaises(ValueError):
					rewrite_playlist(hostile, ASSET, TOKEN)

	def test_unservable_variant_basename_raises(self):
		for hostile in ("mas ter.m3u8", "dir/ev\\il.m3u8", "x/...m3u8"):
			with self.subTest(hostile=hostile):
				with self.assertRaises(ValueError):
					rewrite_playlist(hostile, ASSET, TOKEN)

	def test_unservable_basename_inside_quoted_attribute_raises(self):
		with self.assertRaises(ValueError):
			rewrite_playlist('#EXT-X-MAP:URI="../keys/as set.bin.ts"', ASSET, TOKEN)

	def test_directory_components_flatten_to_a_safe_basename(self):
		# "../evil.ts" cannot traverse: only "evil.ts" (a flat hls-dir name that
		# does not exist) is ever asked of the endpoint, never the path.
		self.assertEqual(
			rewrite_playlist("../evil.ts", ASSET, TOKEN),
			segment_url(ASSET, "evil.ts", TOKEN),
		)

	def test_file_name_pattern_admits_only_endpoint_names(self):
		for good in ("1080p_seg_0000.ts", "master.m3u8", "a..b.ts"):
			with self.subTest(name=good):
				self.assertIsNotNone(FILE_NAME_PATTERN.fullmatch(good))
		for bad in ("../evil.ts", "a/b.ts", "a b.ts", "", "?q=1.ts", "..\\evil.ts"):
			with self.subTest(name=bad):
				self.assertIsNone(FILE_NAME_PATTERN.fullmatch(bad))


class TestTokenRoundTripThroughURL(unittest.TestCase):
	def test_token_appears_verbatim_in_every_url_shape(self):
		# The base64url alphabet has no characters a query string percent-encodes,
		# so the pt parameter always carries the token byte for byte.
		for url in (
			segment_url(ASSET, "s.ts", TOKEN),
			playlist_file_url(ASSET, "v.m3u8", TOKEN),
			key_url(ASSET, TOKEN),
		):
			with self.subTest(url=url.split("?")[0]):
				self.assertIn(f"pt={TOKEN}", url)

	def test_pt_parameter_verifies_back_against_the_asset(self):
		rewritten = rewrite_playlist(VARIANT, ASSET, TOKEN)
		segment_line = next(
			line for line in rewritten.splitlines() if line.startswith("/api/method/") and ".ts" in line
		)
		parsed = urlparse(segment_line)
		self.assertEqual(parsed.path, "/api/method/lms.lms.api_media.get_media_segment")
		query = parse_qs(parsed.query)
		self.assertEqual(query["asset"], [ASSET])
		self.assertEqual(query["name"], ["1080p_seg_0000.ts"])
		self.assertEqual(query["pt"], [TOKEN])
		claims = verify_token(KEY, query["pt"][0], asset=ASSET, now=1_800_000_100.0)
		self.assertEqual(claims["asset"], ASSET)
		# The token that came back through the URL is the token that was minted:
		# payload decodes to exactly the claims sign_token serialised.
		payload_segment = TOKEN.split(".")[0]
		payload = json.loads(base64.urlsafe_b64decode(payload_segment + "=" * (-len(payload_segment) % 4)))
		self.assertEqual(payload, claims)


if __name__ == "__main__":
	unittest.main()
