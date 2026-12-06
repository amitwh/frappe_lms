"""Tests for the protected-document conversion pipeline (Task D1).

The pure parts run standalone — ``python3 -m unittest
lms.lms.test_document_convert`` from the repo root needs no frappe site,
the same contract as lms/lms/test_media_paths.py and test_media_magic.py:

- ``build_soffice_cmd`` argv shape (soffice is never executed locally);
- document classification from magic bytes (pdf / image / docx / pptx /
  xlsx; everything else rejects);
- the private-documents path guards of lms.lms.document_paths.

The ``TestConvertDocumentJob`` class exercises the enqueued job against
the site DB and filesystem with a faked ``subprocess.run`` — pending-CI:
it loads only where frappe is importable and runs under the bench suites.
No suite in this file ever runs soffice.
"""

import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from lms.lms.document_paths import (
	derivative_path,
	derivative_url,
	original_path,
	original_url,
)

ASSET = "DA-2026-00042"


def _load_pipeline_modules():
	"""Import the pipeline modules, standing in for frappe where it is absent.

	Under a bench (or CI) the real frappe is importable and the real
	modules load. Under bare python3 a minimal stand-in (``whitelist`` and
	``_``, all their module top levels need) is installed just long enough
	to import, then removed so it can never leak into another test module's
	imports — the same trick as lms/lms/test_media_magic.py.
	"""
	try:
		import frappe  # noqa: F401
	except ImportError:
		frappe = None

	if frappe is not None:
		from lms.lms import api_documents, document_convert

		return api_documents, document_convert

	stand_in = types.ModuleType("frappe")
	stand_in.whitelist = lambda **kwargs: lambda function: function
	stand_in._ = lambda message: message
	sys.modules["frappe"] = stand_in
	try:
		from lms.lms import api_documents, document_convert

		return api_documents, document_convert
	finally:
		del sys.modules["frappe"]


api_documents, document_convert = _load_pipeline_modules()
build_soffice_cmd = document_convert.build_soffice_cmd
profile_dir_of = document_convert.profile_dir_of
sniff_document_magic = api_documents.sniff_document_magic
office_type_of = api_documents.office_type_of
looks_like_html = api_documents.looks_like_html

# Real format headers, trimmed to what the sniffer reads.
PDF_HEAD = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3" + b"\x00" * 32
PNG_HEAD = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + b"\x00" * 32
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + b"\x00" * 32
GIF_HEAD = b"GIF89a\x01\x00\x01\x00" + b"\x00" * 32
WEBP_HEAD = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 32
WAV_HEAD = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 32
ZIP_HEAD = b"PK\x03\x14\x00\x00\x00\x08\x00" + b"\x00" * 32
DOCX_ZIP = b"PK\x03\x04\x14\x00\x00\x00\x08\x00" + b"\x00" * 32
HTML_HEAD = b'<!DOCTYPE html>\n<html lang="en">\n<head><meta charset="utf-8"></head>\n<body>'


class TestBuildSofficeCmd(unittest.TestCase):
	def setUp(self):
		self.outdir = Path(tempfile.mkdtemp(prefix="soffice-out-"))
		self.addCleanup(shutil.rmtree, self.outdir, ignore_errors=True)
		self.source = Path(f"/private/documents/{ASSET}/original.docx")
		self.cmd = build_soffice_cmd(self.source, self.outdir)

	def _claim_profile_cleanup(self, cmd):
		"""Register the per-job profile dir for removal; return it."""
		profile = profile_dir_of(cmd)
		self.addCleanup(shutil.rmtree, profile, ignore_errors=True)
		return profile

	def test_first_token_is_soffice(self):
		self.assertEqual(self.cmd[0], "soffice")

	def test_headless_conversion_to_pdf(self):
		self.assertIn("--headless", self.cmd)
		self.assertEqual(self.cmd[self.cmd.index("--convert-to") + 1], "pdf")

	def test_outdir_pair_carries_the_requested_directory(self):
		self.assertEqual(self.cmd[self.cmd.index("--outdir") + 1], str(self.outdir))

	def test_source_is_the_last_argument(self):
		self.assertEqual(self.cmd[-1], str(self.source))

	def test_user_installation_points_at_a_created_temp_profile(self):
		"""soffice cannot run concurrent profiles, so every call builds a
		fresh one under the system temp root."""
		profile = self._claim_profile_cleanup(self.cmd)
		env = next(argument for argument in self.cmd if argument.startswith("-env:UserInstallation="))
		self.assertTrue(env.split("=", 1)[1].startswith("file://"), env)
		self.assertTrue(profile.is_dir(), "the profile dir must exist before soffice runs")
		self.assertTrue(profile.is_relative_to(Path(tempfile.gettempdir())))

	def test_profile_dir_is_per_job(self):
		"""Two calls must never share a profile, same source and outdir or not."""
		first = self._claim_profile_cleanup(build_soffice_cmd(self.source, self.outdir))
		second = self._claim_profile_cleanup(build_soffice_cmd(self.source, self.outdir))
		self.assertNotEqual(first, second)
		self.assertTrue(first.is_dir() and second.is_dir())


class TestSniffDocumentMagic(unittest.TestCase):
	def test_pdf(self):
		self.assertEqual(sniff_document_magic(PDF_HEAD), "application/pdf")

	def test_png(self):
		self.assertEqual(sniff_document_magic(PNG_HEAD), "image/png")

	def test_jpeg(self):
		self.assertEqual(sniff_document_magic(JPEG_HEAD), "image/jpeg")

	def test_gif(self):
		self.assertEqual(sniff_document_magic(GIF_HEAD), "image/gif")

	def test_webp(self):
		self.assertEqual(sniff_document_magic(WEBP_HEAD), "image/webp")

	def test_riff_without_webp_is_not_an_image(self):
		"""WebP is RIFF + WEBP at offset 8; a WAV shares the RIFF magic alone."""
		self.assertIsNone(sniff_document_magic(WAV_HEAD))

	def test_office_formats_share_the_zip_magic(self):
		"""docx/pptx/xlsx all start with the ZIP local-file-header magic; the
		flavours are told apart by office_type_of, not by these bytes."""
		self.assertEqual(sniff_document_magic(DOCX_ZIP), "application/zip")

	def test_garbage_is_none(self):
		self.assertIsNone(sniff_document_magic(b"\x00\x01\x02\x03" + b"\xff" * 64))

	def test_text_is_none(self):
		self.assertIsNone(sniff_document_magic(b"#!/bin/sh\necho hi\n" * 4))

	def test_empty_is_none(self):
		self.assertIsNone(sniff_document_magic(b""))

	def test_truncated_magic_is_none(self):
		self.assertIsNone(sniff_document_magic(b"\x89PN"))
		self.assertIsNone(sniff_document_magic(b"PK"))
		self.assertIsNone(sniff_document_magic(b"%PD"))


class TestLooksLikeHtml(unittest.TestCase):
	"""The html half of the classification: text, so there are no magic bytes
	— the sniff is the doctype or root-element signature in the first KB."""

	def test_doctype_document(self):
		self.assertTrue(looks_like_html(HTML_HEAD))

	def test_case_and_whitespace_do_not_matter(self):
		self.assertTrue(looks_like_html(b"   <!doctype HTML\n><html>"))
		self.assertTrue(looks_like_html(b"\n\n\t<html lang=en>"))

	def test_a_preamble_before_the_root_element_is_still_html(self):
		self.assertTrue(looks_like_html(b"<!-- build 2026 --><!-- vendor -->" * 20 + b"<html>"))

	def test_marker_beyond_the_first_kb_is_not(self):
		preamble = b"<!-- " + b"x" * 1100 + b" -->"
		self.assertFalse(looks_like_html(preamble + b"<html>"))

	def test_binary_kinds_never_reach_the_html_sniff(self):
		# The magic checks keep priority: these heads sniff as pdf/png/zip, so
		# the html probe only ever sees what they rejected. Asserted here so
		# the priority contract is pinned next to the probe itself.
		for head in (PDF_HEAD, PNG_HEAD, JPEG_HEAD, GIF_HEAD, WEBP_HEAD, DOCX_ZIP):
			with self.subTest(head=head[:8]):
				self.assertIsNotNone(sniff_document_magic(head))

	def test_plain_text_is_not_html(self):
		self.assertFalse(looks_like_html(b"# Mix Design Manual\n\nChapter 1\n" * 4))
		self.assertFalse(looks_like_html(b"#!/bin/sh\necho hi\n" * 4))
		self.assertFalse(looks_like_html(b""))

	def test_a_mention_late_in_a_text_file_is_not_html(self):
		# A markdown lesson that *embeds* an html snippet in its middle is
		# not an html document; the probe looks at the opening, not anywhere.
		text = b"# Title\n\n" + b"paragraph text\n" * 100 + b"\n<html>snippet</html>\n"
		self.assertFalse(looks_like_html(text))


class TestOfficeTypeOf(unittest.TestCase):
	def _zip(self, names):
		path = Path(tempfile.mkdtemp(prefix="office-zip-")) / "probe.zip"
		self.addCleanup(shutil.rmtree, path.parent, ignore_errors=True)
		with ZipFile(path, "w") as archive:
			for name in names:
				archive.writestr(name, b"payload")
		return path

	def test_docx(self):
		path = self._zip(["[Content_Types].xml", "word/document.xml"])
		self.assertEqual(office_type_of(path), "docx")

	def test_pptx(self):
		path = self._zip(["[Content_Types].xml", "ppt/presentation.xml"])
		self.assertEqual(office_type_of(path), "pptx")

	def test_xlsx(self):
		path = self._zip(["[Content_Types].xml", "xl/workbook.xml"])
		self.assertEqual(office_type_of(path), "xlsx")

	def test_plain_zip_is_rejected(self):
		self.assertIsNone(office_type_of(self._zip(["readme.txt"])))

	def test_odf_is_rejected(self):
		"""An ODT is a zip with a mimetype entry — not a supported office kind."""
		self.assertIsNone(office_type_of(self._zip(["mimetype", "content.xml"])))

	def test_non_zip_is_rejected(self):
		path = Path(tempfile.mkdtemp(prefix="office-zip-")) / "plain.txt"
		self.addCleanup(shutil.rmtree, path.parent, ignore_errors=True)
		path.write_text("definitely not a zip")
		self.assertIsNone(office_type_of(path))


class TestDocumentPathGuards(unittest.TestCase):
	def test_composition(self):
		base = Path(tempfile.gettempdir())
		self.assertEqual(original_path(ASSET, ".docx", base=base), base / ASSET / "original.docx")
		self.assertEqual(derivative_path(ASSET, base=base), base / ASSET / "derivative.pdf")
		self.assertEqual(original_url(ASSET, ".xlsx"), f"/private/documents/{ASSET}/original.xlsx")
		self.assertEqual(derivative_url(ASSET), f"/private/documents/{ASSET}/derivative.pdf")

	def test_malformed_and_traversal_names_raise(self):
		base = Path(tempfile.gettempdir())
		for name in [
			"",
			f"../{ASSET}",
			f"{ASSET}/../../etc/passwd",
			f"{ASSET}\\evil",
			"..",
			"DA-26-00042",  # year must be four digits
			"DA-2026-0042",  # counter must be five digits
			"DA-2026-000042",  # six counter digits
			"da-2026-00042",  # case sensitive
			f"{ASSET} ",  # trailing space
			f"{ASSET}\n",  # trailing newline
			"MA-2026-00042",  # a MEDIA asset name, not a document one
			"LMS Document Asset",
		]:
			for call in (
				lambda: original_path(name, ".pdf", base=base),
				lambda: derivative_path(name, base=base),
				lambda: original_url(name, ".pdf"),
				lambda: derivative_url(name),
			):
				with self.assertRaises(ValueError, msg=name):
					call()

	def test_bad_suffixes_raise(self):
		base = Path(tempfile.gettempdir())
		for suffix in ("pdf", ".pdf/../../etc", ".\\evil", ""):
			with self.assertRaises(ValueError, msg=suffix):
				original_path(ASSET, suffix, base=base)
			with self.assertRaises(ValueError, msg=suffix):
				original_url(ASSET, suffix)

	def test_helpers_do_not_create_directories(self):
		base = Path(tempfile.mkdtemp(prefix="document-paths-"))
		self.addCleanup(shutil.rmtree, base, ignore_errors=True)
		original_path(ASSET, ".pdf", base=base)
		derivative_path(ASSET, base=base)
		self.assertFalse((base / ASSET).exists())


try:
	import frappe  # noqa: F401

	from lms.lms.test_helpers import BaseTestUtils

	HAVE_FRAPPE = True
except ImportError:
	HAVE_FRAPPE = False

if HAVE_FRAPPE:
	ASSET_PARAMS = {
		"doctype": "LMS Document Asset",
		# source_file is mandatory on the doctype; the job never reads it
		# (it composes paths from the name), so a stand-in URL satisfies it.
		"source_file": "/private/files/spec-d1-test.docx",
		"original_name": "spec.docx",
		"kind": "office",
		"office_type": "docx",
		"status": "Converting",
	}

	class DocumentConvertTestUtils(BaseTestUtils):
		def setUp(self):
			super().setUp()
			self.asset = frappe.get_doc(dict(ASSET_PARAMS)).insert(ignore_permissions=True)
			# The private documents root without touching it: original_path
			# composes without mkdir-ing, unlike asset_dir.
			self.base = original_path(self.asset.name, ".docx").parent.parent

		def tearDown(self):
			# The savepoint rolls the row back but not the files under
			# private/documents; original_path composes without mkdir-ing.
			shutil.rmtree(original_path(self.asset.name, ".docx", base=self.base).parent, ignore_errors=True)
			# A failed conversion commits the Failed marker before it
			# re-raises - frappe's job runner rolls a failed job back - and
			# that commit takes the savepoint and the fixture row with it.
			# The row goes here, and a fresh savepoint goes down so the base
			# teardown still has one to roll back.
			if frappe.db.exists("LMS Document Asset", self.asset.name):
				frappe.delete_doc("LMS Document Asset", self.asset.name, ignore_permissions=True, force=True)
				frappe.db.commit()
			frappe.db.savepoint("lms_test")
			super().tearDown()

		def _write_original(self):
			original = original_path(self.asset.name, ".docx", base=self.base)
			original.parent.mkdir(parents=True, exist_ok=True)
			original.write_bytes(DOCX_ZIP)
			return original

		def _soffice_success(self):
			"""Fake subprocess.run: write the PDF the real soffice would."""

			def run(cmd, **kwargs):
				self.observed_cmd = cmd
				produced = Path(cmd[-2]) / f"{Path(cmd[-1]).stem}.pdf"
				produced.write_bytes(b"%PDF-1.4 fake derivative")
				return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

			return run

	class TestConvertDocumentJob(DocumentConvertTestUtils):
		def test_missing_asset_raises_does_not_exist(self):
			with self.assertRaises(frappe.DoesNotExistError):
				document_convert.convert_document("DA-2099-99999")

		def test_non_office_kind_skips_conversion(self):
			"""pdf/image originals are served as-is; a mis-enqueued job must
			not run soffice on them."""
			frappe.db.set_value(
				"LMS Document Asset", self.asset.name, {"kind": "pdf", "office_type": "", "status": "Ready"}
			)
			with patch.object(document_convert.subprocess, "run") as run:
				document_convert.convert_document(self.asset.name)
			run.assert_not_called()
			self.assertEqual(frappe.db.get_value("LMS Document Asset", self.asset.name, "status"), "Ready")

		def test_existing_derivative_is_a_noop(self):
			"""Idempotency: the derivative already on disk wins; soffice must
			not run again, and a crashed pre-Ready row is repaired."""
			self._write_original()
			derivative_path(self.asset.name, base=self.base).write_bytes(b"%PDF-1.4 earlier run")
			with patch.object(document_convert.subprocess, "run") as run:
				document_convert.convert_document(self.asset.name)
			run.assert_not_called()
			row = frappe.db.get_value(
				"LMS Document Asset",
				self.asset.name,
				["status", "pdf_derivative_path", "error"],
				as_dict=True,
			)
			self.assertEqual(row.status, "Ready")
			self.assertEqual(row.pdf_derivative_path, derivative_url(self.asset.name))
			self.assertEqual(row.error, "")

		def test_conversion_lands_derivative_and_ready(self):
			self._write_original()
			with patch.object(document_convert.subprocess, "run", side_effect=self._soffice_success()):
				document_convert.convert_document(self.asset.name)

			row = frappe.db.get_value(
				"LMS Document Asset",
				self.asset.name,
				["status", "pdf_derivative_path", "error"],
				as_dict=True,
			)
			self.assertEqual(row.status, "Ready")
			self.assertEqual(row.pdf_derivative_path, derivative_url(self.asset.name))
			self.assertEqual(row.error, "")
			derivative = derivative_path(self.asset.name, base=self.base)
			self.assertTrue(derivative.is_file())
			self.assertIn(b"%PDF", derivative.read_bytes())
			# soffice's stem-named output must have been renamed away
			self.assertFalse((derivative.parent / "original.pdf").exists())
			# the per-job profile dir must not outlive the job
			self.assertFalse(profile_dir_of(self.observed_cmd).exists())

		def test_timeout_marks_failed_then_reenqueue_recovers(self):
			self._write_original()

			def hang(cmd, **kwargs):
				self.observed_cmd = cmd
				raise subprocess.TimeoutExpired(cmd, document_convert.SOFFICE_TIMEOUT_SECONDS)

			with (
				patch.object(document_convert.subprocess, "run", side_effect=hang),
				self.assertRaises(subprocess.TimeoutExpired),
			):
				document_convert.convert_document(self.asset.name)

			row = frappe.db.get_value(
				"LMS Document Asset", self.asset.name, ["status", "error"], as_dict=True
			)
			self.assertEqual(row.status, "Failed")
			self.assertIn("TimeoutExpired", row.error)
			self.assertFalse(derivative_path(self.asset.name, base=self.base).exists())
			self.assertFalse(profile_dir_of(self.observed_cmd).exists())

			# Re-enqueue is allowed: a Failed status must not block a re-run.
			with patch.object(document_convert.subprocess, "run", side_effect=self._soffice_success()):
				document_convert.convert_document(self.asset.name)
			self.assertEqual(frappe.db.get_value("LMS Document Asset", self.asset.name, "status"), "Ready")
			self.assertTrue(derivative_path(self.asset.name, base=self.base).is_file())

		def test_soffice_failure_marks_failed_with_stderr(self):
			self._write_original()

			def fail(cmd, **kwargs):
				self.observed_cmd = cmd
				return subprocess.CompletedProcess(
					cmd, 1, stdout=b"", stderr=b"Error: source file could not be loaded"
				)

			with (
				patch.object(document_convert.subprocess, "run", side_effect=fail),
				self.assertRaises(RuntimeError),
			):
				document_convert.convert_document(self.asset.name)

			row = frappe.db.get_value(
				"LMS Document Asset", self.asset.name, ["status", "error"], as_dict=True
			)
			self.assertEqual(row.status, "Failed")
			self.assertIn("source file could not be loaded", row.error)
			self.assertIn("soffice exited 1", row.error)

		def test_missing_original_marks_failed(self):
			with self.assertRaises(FileNotFoundError):
				document_convert.convert_document(self.asset.name)
			row = frappe.db.get_value(
				"LMS Document Asset", self.asset.name, ["status", "error"], as_dict=True
			)
			self.assertEqual(row.status, "Failed")
			self.assertIn("original.docx", row.error)

		def test_unsupported_office_type_marks_failed(self):
			frappe.db.set_value("LMS Document Asset", self.asset.name, "office_type", "doc")
			self._write_original()
			with self.assertRaises(ValueError):
				document_convert.convert_document(self.asset.name)
			self.assertEqual(frappe.db.get_value("LMS Document Asset", self.asset.name, "status"), "Failed")


if __name__ == "__main__":
	unittest.main()
