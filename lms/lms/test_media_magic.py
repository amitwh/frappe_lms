"""Standalone tests for the video magic-byte sniffer — no frappe site required.

``sniff_video_magic`` is a pure function, but it lives in ``lms.lms.api_media``
whose module top level needs ``frappe`` (plus ``frappe.rate_limiter`` and
``werkzeug``, frappe dependencies, since the playback serving half) for the
whitelisted endpoints. Under a bench (or CI) the real ``frappe`` is importable
and the real module is tested. Under bare ``python3`` a minimal stand-in
surface (whitelist + ``_`` + a no-op rate limiter, and a Response class when
werkzeug is absent) is installed just long enough to import the module, then
removed so it can never leak into another test module's imports.
"""

import sys
import types
import unittest


def _install_rate_limiter(frappe_module):
	rate_limiter = types.ModuleType("frappe.rate_limiter")
	rate_limiter.rate_limit = lambda **kwargs: lambda function: function
	sys.modules["frappe.rate_limiter"] = rate_limiter
	frappe_module.rate_limiter = rate_limiter


def _install_werkzeug() -> bool:
	"""Return True when a stand-in was installed (so the caller removes it)."""
	try:
		from werkzeug.wrappers import Response  # noqa: F401

		return False
	except ImportError:
		pass
	werkzeug = types.ModuleType("werkzeug")
	wrappers = types.ModuleType("werkzeug.wrappers")

	class Response:  # only ever instantiated by serving calls this suite never makes
		pass

	wrappers.Response = Response
	werkzeug.wrappers = wrappers
	sys.modules["werkzeug"] = werkzeug
	sys.modules["werkzeug.wrappers"] = wrappers
	return True


def _import_sniffer():
	try:
		import frappe  # noqa: F401
	except ImportError:
		frappe = None

	if frappe is None:
		stand_in = types.ModuleType("frappe")
		stand_in.whitelist = lambda **kwargs: lambda function: function
		stand_in._ = lambda message: message
		sys.modules["frappe"] = stand_in
		_install_rate_limiter(stand_in)
		stubbed_werkzeug = _install_werkzeug()
		try:
			from lms.lms.api_media import sniff_video_magic

			return sniff_video_magic
		finally:
			del sys.modules["frappe"]
			del sys.modules["frappe.rate_limiter"]
			if stubbed_werkzeug:
				del sys.modules["werkzeug"]
				del sys.modules["werkzeug.wrappers"]

	from lms.lms.api_media import sniff_video_magic

	return sniff_video_magic


sniff_video_magic = _import_sniffer()

# Real container headers, trimmed to what the sniffer reads.
MP4_HEAD = b"\x00\x00\x00\x1cftypisom\x00\x00\x02\x00isomiso2avc1mp41" + b"\x00" * 32
MP4V2_HEAD = b"\x00\x00\x00\x14ftypmp42\x00\x00\x00\x08mp42isom" + b"\x00" * 32
QUICKTIME_HEAD = b"\x00\x00\x00\x14ftypqt  \x00\x00\x00\x08qt  " + b"\x00" * 32
MATROSKA_HEAD = b"\x1a\x45\xdf\xa3\x42\x82\x84matroska" + b"\x00" * 32


class TestSniffVideoMagic(unittest.TestCase):
	def test_mp4_ftyp_isom_brand(self):
		self.assertEqual(sniff_video_magic(MP4_HEAD), "video/mp4")

	def test_mp4_ftyp_mp42_brand(self):
		self.assertEqual(sniff_video_magic(MP4V2_HEAD), "video/mp4")

	def test_quicktime_ftyp_qt_brand(self):
		self.assertEqual(sniff_video_magic(QUICKTIME_HEAD), "video/quicktime")

	def test_matroska_ebml_magic(self):
		self.assertEqual(sniff_video_magic(MATROSKA_HEAD), "video/x-matroska")

	def test_mp4_distinguished_from_quicktime_by_brand(self):
		"""Both carry ftyp; the major brand at offset 8 is the discriminator."""
		self.assertNotEqual(sniff_video_magic(MP4_HEAD), sniff_video_magic(QUICKTIME_HEAD))

	def test_sniff_window_is_enough(self):
		"""The sniffer must decide from the first 64 KiB it is given, however short."""
		self.assertEqual(sniff_video_magic(MATROSKA_HEAD[:40]), "video/x-matroska")
		self.assertEqual(sniff_video_magic(MP4_HEAD[:40]), "video/mp4")

	def test_garbage_is_none(self):
		self.assertIsNone(sniff_video_magic(b"BM\x36\x00\x00\x00" + b"\xff" * 64))

	def test_text_is_none(self):
		self.assertIsNone(sniff_video_magic(b"#!/bin/sh\necho hi\n" * 4))

	def test_empty_is_none(self):
		self.assertIsNone(sniff_video_magic(b""))

	def test_short_head_is_none(self):
		self.assertIsNone(sniff_video_magic(b"\x1a\x45"))

	def test_truncated_ftyp_is_none(self):
		"""ftyp at offset 4 but the head ends before the major brand: no verdict."""
		self.assertIsNone(sniff_video_magic(b"\x00\x00\x00\x14ftyp"))


if __name__ == "__main__":
	unittest.main()
