"""Standalone tests for lms.lms.media_paths — no frappe site required.

Every helper is exercised with an explicit ``base`` so the suite runs anywhere
(``python3 -m unittest lms.lms.test_media_paths`` from the repo root). The
frappe-dependent default (the site's private/media dir) is pinned by the
lazy-import test below and exercised for real by the bench tests of phase B.
"""

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from lms.lms.media_paths import (
	asset_dir,
	hls_dir,
	key_path,
	master_path,
	original_path,
	parts_dir,
	poster_path,
)

ASSET = "MA-2026-00042"


class PathCompositionMixin:
	def setUp(self):
		self.base = Path(tempfile.mkdtemp(prefix="media-paths-"))
		self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)


class TestPathComposition(PathCompositionMixin, unittest.TestCase):
	def test_asset_dir_composition(self):
		self.assertEqual(asset_dir(ASSET, base=self.base), self.base / ASSET)

	def test_parts_dir_composition(self):
		self.assertEqual(parts_dir(ASSET, base=self.base), self.base / ASSET / "parts")

	def test_original_path_keeps_suffix(self):
		self.assertEqual(original_path(ASSET, ".mp4", base=self.base), self.base / ASSET / "original.mp4")

	def test_hls_dir_composition(self):
		self.assertEqual(hls_dir(ASSET, base=self.base), self.base / ASSET / "hls")

	def test_master_playlist_lives_in_hls_dir(self):
		self.assertEqual(master_path(ASSET, base=self.base), self.base / ASSET / "hls" / "master.m3u8")

	def test_poster_lives_in_hls_dir(self):
		self.assertEqual(poster_path(ASSET, base=self.base), self.base / ASSET / "hls" / "poster.jpg")

	def test_key_lives_outside_the_asset_tree(self):
		key = key_path(ASSET, base=self.base)
		self.assertEqual(key, self.base / "keys" / f"{ASSET}.bin")
		asset = asset_dir(ASSET, base=self.base)
		self.assertFalse(key.is_relative_to(asset), "AES key must not sit inside the asset dir")


class TestDirectoryCreation(PathCompositionMixin, unittest.TestCase):
	def test_asset_dir_creates_parents(self):
		self.assertTrue(asset_dir(ASSET, base=self.base).is_dir())

	def test_asset_dir_is_idempotent(self):
		asset_dir(ASSET, base=self.base)
		asset_dir(ASSET, base=self.base)  # must not raise on the second call

	def test_parts_dir_creates_parents(self):
		self.assertTrue(parts_dir(ASSET, base=self.base).is_dir())

	def test_other_helpers_do_not_create_directories(self):
		hls_dir(ASSET, base=self.base)
		master_path(ASSET, base=self.base)
		poster_path(ASSET, base=self.base)
		key_path(ASSET, base=self.base)
		original_path(ASSET, ".mp4", base=self.base)
		self.assertFalse((self.base / ASSET).exists())
		self.assertFalse((self.base / "keys").exists())


class TestAssetNameValidation(unittest.TestCase):
	TRAVERSAL_NAMES = [
		f"../{ASSET}",
		f"{ASSET}/../../etc/passwd",
		f"{ASSET}\\evil",
		"..",
	]
	MALFORMED_NAMES = [
		"",
		"MA-26-00042",  # year must be four digits
		"MA-2026-0042",  # counter must be five digits
		"MA-2026-000042",  # six counter digits
		"ma-2026-00042",  # case sensitive
		f"{ASSET} ",  # trailing space
		f"{ASSET}\n",  # trailing newline
		"LMS Media Asset",  # not an autoname at all
	]

	def test_traversal_names_raise(self):
		for name in self.TRAVERSAL_NAMES:
			with self.assertRaises(ValueError, msg=name):
				asset_dir(name, base=Path(tempfile.gettempdir()))

	def test_malformed_names_raise(self):
		for name in self.MALFORMED_NAMES:
			with self.assertRaises(ValueError, msg=name):
				asset_dir(name, base=Path(tempfile.gettempdir()))

	def test_every_name_taking_helper_validates(self):
		base = Path(tempfile.gettempdir())
		evil = f"{ASSET}/../.."
		for call in (
			lambda: hls_dir(evil, base=base),
			lambda: master_path(evil, base=base),
			lambda: poster_path(evil, base=base),
			lambda: key_path(evil, base=base),
			lambda: parts_dir(evil, base=base),
			lambda: original_path(evil, ".mp4", base=base),
		):
			with self.assertRaises(ValueError):
				call()

	def test_original_path_requires_dot_prefixed_suffix(self):
		base = Path(tempfile.gettempdir())
		for suffix in ("mp4", ".mp4/../../etc", ".\\evil", ""):
			with self.assertRaises(ValueError, msg=suffix):
				original_path(ASSET, suffix, base=base)


class TestFrappeLaziness(unittest.TestCase):
	def test_default_base_imports_frappe_lazily(self):
		"""With no frappe on the path the lazy default raises ImportError —
		proving the module itself never imports frappe. Where frappe is
		importable (bench), the default resolves the real site path instead."""
		if "frappe" in sys.modules or _frappe_importable():
			self.skipTest("frappe importable; default base covered by bench tests")
		with self.assertRaises(ImportError):
			asset_dir(ASSET)


def _frappe_importable() -> bool:
	try:
		__import__("frappe")
	except ImportError:
		return False
	return True


if __name__ == "__main__":
	unittest.main()
