# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Integration tests for protected-document serving (bench/CI only).

Same contract as lms/lms/test_api_media_playback.py: the files are
fabricated on disk (a real reportlab PDF, a real Pillow PNG, a real
minimal docx zip) instead of uploaded, so the tests exercise exactly what
Task D2 owns — the entitlement decision, the download flag + audit log, and
the per-member stamped derivative (PDFs and images alike) with its
mtime-invalidated cache; no path serves the original bytes. Serving is
asserted on the werkzeug ``Response`` the endpoint returns, the object
frappe's handler passes straight to the wire (frappe/handler.py ``handle``).

The ``TestCreateDocumentAsset`` class is the deferred D1 request-path rider:
a real frappe File row is stood up the way the upload endpoint leaves it,
then ``create_document_asset`` runs against it for real (lookup, move,
re-point, enqueue) — no mocks on the path under test.
"""

import io
import json
import os
import shutil
import threading
import time
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime
from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from werkzeug.wrappers import Response

from lms.lms.api_documents import (
	_cached_derivative,
	build_stamp_pdf,
	can_view_document,
	create_document_asset,
	documents_cache_sweep,
	get_protected_document,
	inject_stamp,
	sniff_document_magic,
	stamp_image,
	stamp_pdf,
	stamped_path,
)
from lms.lms.document_paths import derivative_path, original_path, original_url
from lms.lms.test_helpers import BaseTestUtils

SOURCE_MARKER = "D2 SOURCE MARKER"


def make_source_pdf(marker: str = SOURCE_MARKER, page_count: int = 2) -> bytes:
	"""A real multi-page source PDF whose page i carries ``<marker> PAGE i``.

	``invariant=1`` drops the embedded timestamp, so two builds of the same
	marker are byte-identical and served bytes can be compared for equality.
	"""
	buf = io.BytesIO()
	c = canvas.Canvas(buf, invariant=1)
	for i in range(page_count):
		c.setFont("Helvetica", 14)
		c.drawString(72, 800, f"{marker} PAGE {i}")
		c.showPage()
	c.save()
	return buf.getvalue()


def _encoded_image(fmt: str, fill, size=(600, 400)) -> bytes:
	"""A real single-colour image in ``fmt`` (Pillow output, stable bytes)."""
	buf = io.BytesIO()
	Image.new("RGB", size, fill).save(buf, format=fmt)
	return buf.getvalue()


def make_png() -> bytes:
	"""A real PNG original — the stamping path opens it with Pillow."""
	return _encoded_image("PNG", (200, 30, 30))


def make_gif() -> bytes:
	"""A real GIF original — served as a stamped (transcoded) PNG derivative."""
	return _encoded_image("GIF", (10, 200, 10), size=(60, 40))


def make_docx() -> bytes:
	"""A real minimal OOXML zip the classifier accepts as docx (byte-stable)."""
	buf = io.BytesIO()
	with ZipFile(buf, "w") as archive:
		for name, payload in (("[Content_Types].xml", "<Types/>"), ("word/document.xml", "<document/>")):
			archive.writestr(ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), payload)
	return buf.getvalue()


def make_html(marker: str = SOURCE_MARKER) -> bytes:
	"""A branded standalone HTML original — the html kind's byte-stable fixture."""
	return (
		f'<!DOCTYPE html>\n<html lang="en">\n<head><meta charset="utf-8">'
		f"<title>Mix Design Manual</title></head>\n"
		f"<body>\n<h1>{marker}</h1>\n<p>Chapter 1: the water-cement ratio.</p>\n</body>\n</html>\n"
	).encode()


def pdf_text(pdf_bytes: bytes) -> str:
	"""All extractable text of every page, concatenated."""
	return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf_bytes)).pages)


class DocumentServingTestUtils(BaseTestUtils):
	"""Users, a course, fabricated document assets, and per-test cleanup."""

	def setUp(self):
		super().setUp()
		self.author = self._create_user("author-d2@example.com", "Dina", "Author", ["Course Creator"])
		self.learner = self._create_user("learner-d2@example.com", "Lee", "Learner", ["LMS Student"])
		self.other_learner = self._create_user("learner2-d2@example.com", "Mina", "Mahar", ["LMS Student"])
		self._require_no_moderators(self.author.email, self.learner.email, self.other_learner.email)
		self.course = self._create_course(title="Protected Documents Course", instructor=self.author.email)
		self.chapter = self._create_chapter("Protected Documents Chapter", self.course.name)
		self.assets = []

	def tearDown(self):
		# The savepoint rolls the rows back but not the files under
		# private/documents; original_path composes the asset dir without mkdir-ing.
		for asset in self.assets:
			shutil.rmtree(original_path(asset, ".pdf").parent, ignore_errors=True)
		super().tearDown()

	def _make_asset(
		self,
		kind="pdf",
		status="Ready",
		allow_download=0,
		office_type="",
		data=None,
		owner=None,
		write_derivative=True,
	):
		"""One LMS Document Asset row plus its fabricated files; returns the name."""
		frappe.set_user(owner or "Administrator")  # the row's `owner` is its creator
		suffix = {"pdf": ".pdf", "image": ".png", "office": f".{office_type or 'docx'}", "html": ".html"}[
			kind
		]
		asset_doc = frappe.new_doc("LMS Document Asset")
		asset_doc.update(
			{
				# source_file is rewritten below once the row's name exists; the
				# stand-in value only satisfies the mandatory Attach field.
				"source_file": f"/private/files/d2-standin-{frappe.generate_hash()}.{kind}",
				"original_name": {
					"pdf": "spec.pdf",
					"image": "site.png",
					"office": "spec.docx",
					"html": "module.html",
				}[kind],
				"kind": kind,
				"office_type": office_type,
				"status": status,
				"allow_download": allow_download,
			}
		)
		asset_doc.insert(ignore_permissions=True)
		asset = asset_doc.name
		self.assets.append(asset)

		original = original_path(asset, suffix)
		original.parent.mkdir(parents=True, exist_ok=True)
		if data is None:
			data = {
				"pdf": make_source_pdf(),
				"image": make_png(),
				"office": make_docx(),
				"html": make_html(),
			}[kind]
		original.write_bytes(data)
		frappe.db.set_value("LMS Document Asset", asset, "source_file", original_url(asset, suffix))
		if kind == "office" and write_derivative and status == "Ready":
			derivative_path(asset).write_bytes(make_source_pdf())
		return asset

	def _referencing_lesson(self, asset):
		"""A lesson of the course whose content block references the asset."""
		content = json.dumps({"blocks": [{"type": "protected_document", "data": {"asset": asset}}]})
		# The fixture row is written as the administrator. The session the test
		# left behind is the caller's — often the asset's owner, who is a Course
		# Creator and not the instructor of this course, so it may not create a
		# lesson in it. That refusal is the product's, and correct; it is the
		# fixture that needs the administrator.
		previous = frappe.session.user
		frappe.set_user("Administrator")
		try:
			return self._create_lesson(
				f"Protected document {asset}", self.chapter.name, self.course.name, content
			)
		finally:
			frappe.set_user(previous)

	def _enroll_learner(self, member=None):
		return self._create_enrollment(member or self.learner.email, self.course.name)

	def _serve(self, user, asset, download=0):
		"""Call get_protected_document as `user`; return the Response."""
		frappe.set_user(user)
		return get_protected_document(asset=asset, download=download)

	def _download_logs(self, asset, member=None):
		filters = {"document_asset": asset}
		if member:
			filters["member"] = member
		return frappe.get_all(
			"LMS Download Log", filters=filters, fields=["member", "ip_address", "logged_at"]
		)


class TestCanViewDocument(DocumentServingTestUtils):
	def test_missing_asset_is_false(self):
		self.assertFalse(can_view_document("DA-1900-00001", self.learner.email))

	def test_only_ready_status_may_view(self):
		for status in ("Converting", "Failed"):
			with self.subTest(status=status):
				# The author owns the row, so the status gate is the only thing
				# that can refuse them.
				asset = self._make_asset(status=status, owner=self.author.email)
				self.assertFalse(can_view_document(asset, self.author.email))

	def test_owner_may_view(self):
		# No lesson references the asset, so this passes only through the
		# owner branch: `owner` is the uploading user.
		asset = self._make_asset(owner=self.author.email)
		self.assertTrue(can_view_document(asset, self.author.email))

	def test_moderator_may_view(self):
		moderator = self._create_user("moderator-d2@example.com", "Mona", "Moderator", ["Moderator"])
		asset = self._make_asset()
		self.assertTrue(can_view_document(asset, moderator.email))

	def test_guest_is_false(self):
		# No preview flag exists on a document asset: anonymous is always refused.
		asset = self._make_asset()
		self.assertFalse(can_view_document(asset, "Guest"))

	def test_enrolled_member_of_published_referencing_course_may_view(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		self._enroll_learner()
		self.assertTrue(can_view_document(asset, self.learner.email))

	def test_expired_enrollment_window_is_false(self):
		# The enrollment row exists and the course is published, but access_until
		# has passed: the gate must consult the window, not the row's existence.
		asset = self._make_asset()
		self._referencing_lesson(asset)
		enrollment = self._enroll_learner()
		frappe.db.set_value("LMS Enrollment", enrollment.name, "access_until", add_days(now_datetime(), -1))
		self.assertFalse(can_view_document(asset, self.learner.email))

	def test_current_enrollment_window_passes(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		enrollment = self._enroll_learner()
		frappe.db.set_value("LMS Enrollment", enrollment.name, "access_until", add_days(now_datetime(), 1))
		self.assertTrue(can_view_document(asset, self.learner.email))

	def test_owner_and_moderator_are_unaffected_by_windows(self):
		# Owner and Moderator pass through branches that never read the
		# enrollment — an expired window of their own must change nothing.
		moderator = self._create_user("moderator-d2w@example.com", "Mona", "Moderator", ["Moderator"])
		asset = self._make_asset(owner=self.author.email)
		self._referencing_lesson(asset)
		for member in (self.author.email, moderator.email):
			enrollment = self._enroll_learner(member)
			frappe.db.set_value(
				"LMS Enrollment", enrollment.name, "access_until", add_days(now_datetime(), -1)
			)
			self.assertTrue(can_view_document(asset, member))

	def test_enrollment_without_referencing_lesson_is_false(self):
		asset = self._make_asset()
		self._enroll_learner()
		self.assertFalse(can_view_document(asset, self.learner.email))

	def test_enrolled_but_course_unpublished_is_false(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		self._enroll_learner()
		frappe.db.set_value("LMS Course", self.course.name, "published", 0)
		self.assertFalse(can_view_document(asset, self.learner.email))

	def test_revoked_enrollment_is_false_again(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		enrollment = self._enroll_learner()
		self.assertTrue(can_view_document(asset, self.learner.email))
		frappe.delete_doc("LMS Enrollment", enrollment.name)
		self.assertFalse(can_view_document(asset, self.learner.email))

	def test_unenrolled_member_is_false(self):
		asset = self._make_asset()
		self._referencing_lesson(asset)
		self.assertFalse(can_view_document(asset, self.learner.email))

	def test_instructor_of_referencing_course_may_view(self):
		# The bot-uploader workflow: the bot owns every asset, so without an
		# instructor branch no human instructor could check their own course's
		# documents.
		bot = self._create_user("bot-uploader-d2@example.com", "Botsy", "Upload", ["Course Creator"])
		asset = self._make_asset(owner=bot.email)
		self._referencing_lesson(asset)
		self.assertTrue(can_view_document(asset, self.author.email))

	def test_instructor_of_unpublished_referencing_course_may_view(self):
		# The instructor grant does not wait for publication — an author must
		# be able to check their draft's documents.
		bot = self._create_user("bot-uploader-d2@example.com", "Botsy", "Upload", ["Course Creator"])
		asset = self._make_asset(owner=bot.email)
		self._referencing_lesson(asset)
		frappe.db.set_value("LMS Course", self.course.name, "published", 0)
		self.assertTrue(can_view_document(asset, self.author.email))

	def test_instructor_of_another_course_is_false(self):
		other = self._create_user("instructor-d2@example.com", "Ian", "Other", ["Course Creator"])
		self._create_course(title="Documents Other Course", instructor=other.email)
		asset = self._make_asset()
		self._referencing_lesson(asset)
		self.assertFalse(can_view_document(asset, other.email))

	def test_learner_enrolled_via_prefix_sibling_asset_is_false(self):
		# The reference join matches the asset name as a quoted JSON token: a
		# lesson that names DA-…-000010 must not grant the distinct asset
		# DA-…-00001 to a learner enrolled in its course.
		asset = self._make_asset()
		self._create_lesson(
			f"Sibling reference {asset}0",
			self.chapter.name,
			self.course.name,
			json.dumps({"blocks": [{"type": "protected_document", "data": {"asset": f"{asset}0"}}]}),
		)
		self._enroll_learner()
		self.assertFalse(can_view_document(asset, self.learner.email))

	def test_legacy_body_macro_lesson_grants_the_enrolled_member(self):
		# A legacy lesson keeps the macro in its markdown body, not a content
		# block: the entitlement join must read both columns or these learners
		# 403 on a document their course legitimately ships.
		asset = self._make_asset()
		frappe.set_user("Administrator")
		frappe.get_doc(
			{
				"doctype": "Course Lesson",
				"course": self.course.name,
				"chapter": self.chapter.name,
				"title": f"Legacy document macro lesson {asset}",
				"body": f'Details in the manual.\n\n{{{{ ProtectedDocument("{asset}") }}}}\n',
				"content": "",
			}
		).insert(ignore_permissions=True)
		self._enroll_learner()
		self.assertTrue(can_view_document(asset, self.learner.email))


class TestGetProtectedDocument(DocumentServingTestUtils):
	def test_missing_asset_is_refused_as_permission_error(self):
		# Fail closed: a nonexistent asset must not be told apart from a
		# forbidden one.
		with self.assertRaises(frappe.PermissionError):
			self._serve(self.learner.email, "DA-1900-00001")

	def test_guest_is_refused(self):
		asset = self._make_asset()
		with self.assertRaises(frappe.PermissionError):
			self._serve("Guest", asset)

	def test_flag_blocked_download_is_permission_error_and_unlogged(self):
		asset = self._make_asset(allow_download=0)
		self._referencing_lesson(asset)
		self._enroll_learner()

		with self.assertRaises(frappe.PermissionError):
			self._serve(self.learner.email, asset, download=1)
		self.assertEqual(self._download_logs(asset), [])
		# The original was never routed out: no stamped cache and no log row
		# is the whole trace the attempt leaves.
		self.assertFalse(stamped_path(asset, self.learner.email).exists())

	def test_flagged_download_serves_stamped_bytes_and_logs(self):
		asset = self._make_asset(kind="pdf", allow_download=1, data=make_source_pdf("ORIGINAL"))
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._serve(self.learner.email, asset, download=1)

		self.assertIsInstance(response, Response)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "application/pdf")
		# A flagged download carries the member's stamp too: the original
		# bytes are never what goes out, on any path.
		self.assertNotEqual(response.data, make_source_pdf("ORIGINAL"))
		text = pdf_text(response.data)
		self.assertIn(self.learner.email, text)
		self.assertIn("ORIGINAL", text)  # the content survives under the stamp
		self.assertTrue(response.headers["Content-Disposition"].startswith("attachment"))
		self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
		self.assertEqual(response.headers["Cache-Control"], "private, no-cache, no-store")

		logs = self._download_logs(asset, self.learner.email)
		self.assertEqual(len(logs), 1)
		self.assertIsNotNone(logs[0].logged_at)

	def test_office_flagged_download_serves_the_stamped_pdf(self):
		asset = self._make_asset(kind="office", office_type="docx", allow_download=1)
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._serve(self.learner.email, asset, download=1)

		# The office original (the docx) never leaves the server either: a
		# flagged download serves the stamped PDF derivative of it.
		self.assertEqual(response.mimetype, "application/pdf")
		self.assertNotEqual(response.data, make_docx())
		text = pdf_text(response.data)
		self.assertIn(self.learner.email, text)
		self.assertIn(SOURCE_MARKER, text)
		self.assertTrue(response.headers["Content-Disposition"].startswith("attachment"))
		self.assertIn("spec.pdf", response.headers["Content-Disposition"])

	def test_a_non_ascii_filename_yields_a_wire_safe_header(self):
		"""An em-dash in the uploaded name must not sink the serve: gunicorn
		refuses a header value carrying non-latin1 characters, the connection
		dies with a 502, and the learner sees no attachment at all. The plain
		fallback name is ASCII-only and the real name travels percent-encoded
		in ``filename*`` (RFC 6266/8187), which modern browsers prefer."""
		asset = self._make_asset(kind="pdf", data=make_source_pdf("ORIGINAL"))
		frappe.db.set_value("LMS Document Asset", asset, "original_name", "QA — handbook.pdf")
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._serve(self.learner.email, asset)
		header = response.headers["Content-Disposition"]
		self.assertEqual(response.status_code, 200)
		self.assertTrue(header.startswith("inline"), header)
		self.assertTrue(header.isascii(), f"header is not wire-safe: {header!r}")
		self.assertIn("filename*=utf-8''QA%20%E2%80%94%20handbook.pdf", header)
		# The ascii fallback still names a pdf for a client that ignores
		# filename*.
		self.assertIn(".pdf", header)

	def test_a_quote_or_newline_in_the_filename_is_still_defused(self):
		asset = self._make_asset(kind="pdf", data=make_source_pdf("ORIGINAL"))
		frappe.db.set_value("LMS Document Asset", asset, "original_name", 'we"ird\r\nna*me.pdf')
		self._referencing_lesson(asset)
		self._enroll_learner()

		header = self._serve(self.learner.email, asset).headers["Content-Disposition"]
		# The only quotes left are the delimiters around the fallback name.
		self.assertEqual(header.count('"'), 2, header)
		self.assertNotIn("\r", header)
		self.assertNotIn("\n", header)
		self.assertIn("we'ird", header)
		self.assertTrue(header.isascii(), f"header is not wire-safe: {header!r}")

	def test_revoked_enrollment_blocks_view_and_download(self):
		asset = self._make_asset(allow_download=1)
		self._referencing_lesson(asset)
		enrollment = self._enroll_learner()
		frappe.delete_doc("LMS Enrollment", enrollment.name)

		with self.assertRaises(frappe.PermissionError):
			self._serve(self.learner.email, asset)
		with self.assertRaises(frappe.PermissionError):
			self._serve(self.learner.email, asset, download=1)
		self.assertEqual(self._download_logs(asset), [])

	def test_unpublished_course_blocks_even_with_allow_download(self):
		asset = self._make_asset(allow_download=1)
		self._referencing_lesson(asset)
		self._enroll_learner()
		frappe.db.set_value("LMS Course", self.course.name, "published", 0)

		with self.assertRaises(frappe.PermissionError):
			self._serve(self.learner.email, asset)
		with self.assertRaises(frappe.PermissionError):
			self._serve(self.learner.email, asset, download=1)

	def test_office_before_ready_is_blocked(self):
		# Converting serves nothing — not a view, not a download — to anyone;
		# the owner is the most-entitled viewer, so refusing them pins the
		# status gate itself.
		asset = self._make_asset(
			kind="office", office_type="docx", status="Converting", owner=self.author.email
		)
		with self.assertRaises(frappe.PermissionError):
			self._serve(self.author.email, asset)
		with self.assertRaises(frappe.PermissionError):
			self._serve(self.author.email, asset, download=1)

	def test_ready_office_without_derivative_is_not_found(self):
		asset = self._make_asset(kind="office", office_type="docx", write_derivative=False)
		self._referencing_lesson(asset)
		self._enroll_learner()
		with self.assertRaises(frappe.DoesNotExistError):
			self._serve(self.learner.email, asset)

	def test_pdf_view_is_stamped_with_the_member_identity(self):
		asset = self._make_asset(kind="pdf")
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._serve(self.learner.email, asset)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "application/pdf")
		self.assertTrue(response.headers["Content-Disposition"].startswith("inline"))
		self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
		self.assertEqual(response.headers["Cache-Control"], "private, no-cache, no-store")
		# Attribution: the member's email is in the served bytes, and the
		# content the stamp overlays is still there.
		text = pdf_text(response.data)
		self.assertIn(self.learner.email, text)
		self.assertIn(SOURCE_MARKER, text)
		self.assertNotIn("d2-standin", text)

	def test_image_view_serves_stamped_bytes_inline(self):
		asset = self._make_asset(kind="image")
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._serve(self.learner.email, asset)

		self.assertEqual(response.mimetype, "image/png")
		# The original bytes are never the view: the served png is the
		# member's stamped derivative.
		self.assertNotEqual(response.data, make_png())
		with Image.open(io.BytesIO(response.data)) as served:
			self.assertEqual(served.format, "PNG")
		self.assertTrue(response.headers["Content-Disposition"].startswith("inline"))
		self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
		self.assertEqual(response.headers["Cache-Control"], "private, no-cache, no-store")
		# Same cache pattern as PDFs: one stamped derivative per member,
		# mtime-keyed under the asset's stamped dir.
		cache = stamped_path(asset, self.learner.email, ".png")
		self.assertTrue(cache.is_file())
		self.assertEqual(cache.read_bytes(), response.data)

	def test_image_flagged_download_serves_stamped_attachment_and_logs(self):
		asset = self._make_asset(kind="image", allow_download=1)
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._serve(self.learner.email, asset, download=1)

		self.assertEqual(response.mimetype, "image/png")
		self.assertNotEqual(response.data, make_png())  # stamped, not the original
		self.assertTrue(response.headers["Content-Disposition"].startswith("attachment"))
		self.assertIn("site.png", response.headers["Content-Disposition"])
		logs = self._download_logs(asset, self.learner.email)
		self.assertEqual(len(logs), 1)

	def test_gif_view_serves_a_stamped_png_derivative(self):
		# A gif cannot carry a stamp: it is transcoded, and the STAMPED png
		# derivative is served — the gif original never leaves the server,
		# and the offered filename follows the served bytes.
		asset = self._make_asset(kind="image", data=make_gif())
		frappe.db.set_value("LMS Document Asset", asset, "original_name", "diagram.gif")
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._serve(self.learner.email, asset)

		self.assertEqual(response.mimetype, "image/png")
		self.assertNotEqual(response.data, make_gif())
		self.assertTrue(stamped_path(asset, self.learner.email, ".png").is_file())
		self.assertIn("diagram.png", response.headers["Content-Disposition"])

	def test_stamped_image_cache_is_reused_across_views(self):
		asset = self._make_asset(kind="image")
		self._referencing_lesson(asset)
		self._enroll_learner()

		with patch("lms.lms.api_documents.stamp_image", wraps=stamp_image) as stamp:
			first = self._serve(self.learner.email, asset)
			second = self._serve(self.learner.email, asset)

		self.assertEqual(stamp.call_count, 1)  # the second view hit the cache
		self.assertEqual(first.data, second.data)
		self.assertTrue(stamped_path(asset, self.learner.email, ".png").is_file())

	def test_office_ready_view_serves_stamped_derivative(self):
		asset = self._make_asset(kind="office", office_type="docx", data=make_docx())
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._serve(self.learner.email, asset)

		self.assertEqual(response.mimetype, "application/pdf")
		self.assertIn(self.learner.email, pdf_text(response.data))
		self.assertIn(SOURCE_MARKER, pdf_text(response.data))
		self.assertIn("spec.pdf", response.headers["Content-Disposition"])

	def test_two_members_get_different_stamps(self):
		asset = self._make_asset(kind="pdf")
		self._referencing_lesson(asset)
		self._enroll_learner()
		self._enroll_learner(self.other_learner.email)

		first = self._serve(self.learner.email, asset)
		second = self._serve(self.other_learner.email, asset)

		self.assertNotEqual(first.data, second.data)
		self.assertIn(self.learner.email, pdf_text(first.data))
		self.assertNotIn(self.other_learner.email, pdf_text(first.data))
		self.assertIn(self.other_learner.email, pdf_text(second.data))
		# The cache holds one file per member, keyed on the member hash.
		self.assertNotEqual(
			stamped_path(asset, self.learner.email), stamped_path(asset, self.other_learner.email)
		)

	def test_stamped_cache_is_reused_across_views(self):
		asset = self._make_asset(kind="pdf")
		self._referencing_lesson(asset)
		self._enroll_learner()

		with patch("lms.lms.api_documents.build_stamp_pdf", wraps=build_stamp_pdf) as build:
			first = self._serve(self.learner.email, asset)
			second = self._serve(self.learner.email, asset)

		self.assertEqual(build.call_count, 1)  # the second view hit the cache
		self.assertEqual(first.data, second.data)
		self.assertTrue(stamped_path(asset, self.learner.email).is_file())

	def test_stamped_cache_is_rebuilt_when_the_source_mtime_moves(self):
		asset = self._make_asset(kind="pdf")
		self._referencing_lesson(asset)
		self._enroll_learner()
		self._serve(self.learner.email, asset)  # primes the cache

		original = original_path(asset, ".pdf")
		original.write_bytes(make_source_pdf("REPLACED CONTENT"))
		later = time.time() + 120
		os.utime(original, (later, later))

		text = pdf_text(self._serve(self.learner.email, asset).data)

		self.assertIn("REPLACED CONTENT", text)
		self.assertNotIn(SOURCE_MARKER, text)

	def test_html_view_serves_banner_injected_text_html(self):
		asset = self._make_asset(kind="html")
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._serve(self.learner.email, asset)

		self.assertEqual(response.status_code, 200)
		self.assertEqual(response.mimetype, "text/html")
		# Werkzeug 3 dropped `Response.charset`; the charset is in the header.
		self.assertIn("charset=utf-8", response.headers["Content-Type"].lower())
		self.assertTrue(response.headers["Content-Disposition"].startswith("inline"))
		self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
		self.assertEqual(response.headers["Cache-Control"], "private, no-cache, no-store")

		served = response.data.decode("utf-8")
		# The member's banner is IN the document: identity as text and as the
		# grep-able comment stamp, with the page's own content intact.
		self.assertIn(self.learner.email, served)
		self.assertIn("Lee Learner", served)
		self.assertIn("<!-- ci-stamp:", served)
		self.assertIn(SOURCE_MARKER, served)
		# The unstamped original never leaves the server, html included.
		self.assertNotEqual(response.data, make_html())
		self.assertIn("data-ci-stamp", served)
		# Same stamped-cache pattern as pdf/image: one .html derivative per
		# member under the asset's stamped dir, mtime-keyed.
		cache = stamped_path(asset, self.learner.email, ".html")
		self.assertTrue(cache.is_file())
		self.assertEqual(cache.read_bytes(), response.data)

	def test_html_two_members_get_their_own_banners(self):
		asset = self._make_asset(kind="html")
		self._referencing_lesson(asset)
		self._enroll_learner()
		self._enroll_learner(self.other_learner.email)

		first = self._serve(self.learner.email, asset).data.decode("utf-8")
		second = self._serve(self.other_learner.email, asset).data.decode("utf-8")

		self.assertIn(self.learner.email, first)
		self.assertNotIn(self.other_learner.email, first)
		self.assertIn(self.other_learner.email, second)
		self.assertNotEqual(first, second)

	def test_html_flagged_download_serves_stamped_attachment_and_logs(self):
		asset = self._make_asset(kind="html", allow_download=1)
		self._referencing_lesson(asset)
		self._enroll_learner()

		response = self._serve(self.learner.email, asset, download=1)

		self.assertEqual(response.mimetype, "text/html")
		self.assertNotEqual(response.data, make_html())  # banner-injected, not the original
		self.assertIn(self.learner.email, response.data.decode("utf-8"))
		self.assertTrue(response.headers["Content-Disposition"].startswith("attachment"))
		self.assertIn("module.html", response.headers["Content-Disposition"])
		logs = self._download_logs(asset, self.learner.email)
		self.assertEqual(len(logs), 1)

	def test_html_flag_blocked_download_is_refused_and_unlogged(self):
		asset = self._make_asset(kind="html", allow_download=0)
		self._referencing_lesson(asset)
		self._enroll_learner()

		with self.assertRaises(frappe.PermissionError):
			self._serve(self.learner.email, asset, download=1)
		self.assertEqual(self._download_logs(asset), [])
		self.assertFalse(stamped_path(asset, self.learner.email, ".html").exists())

	def test_html_view_refuses_the_unenrolled(self):
		# The entitlement gate is the kind-agnostic one: html rides the same
		# fail-closed decision every other kind does.
		asset = self._make_asset(kind="html")
		self._referencing_lesson(asset)

		with self.assertRaises(frappe.PermissionError):
			self._serve(self.learner.email, asset)

	def test_stamped_html_cache_is_reused_across_views(self):
		asset = self._make_asset(kind="html")
		self._referencing_lesson(asset)
		self._enroll_learner()

		with patch("lms.lms.api_documents.inject_stamp", wraps=inject_stamp) as inject:
			first = self._serve(self.learner.email, asset)
			second = self._serve(self.learner.email, asset)

		self.assertEqual(inject.call_count, 1)  # the second view hit the cache
		self.assertEqual(first.data, second.data)
		self.assertTrue(stamped_path(asset, self.learner.email, ".html").is_file())


class TestCreateDocumentAsset(DocumentServingTestUtils):
	"""The deferred D1 request-path rider: a real File row, a real move."""

	def _uploaded_file(self, data, filename, owner=None):
		"""A frappe File row the way the standard upload endpoint leaves it —
		owned by whoever uploaded it (``owner`` defaults to the author, since
		the endpoint sets owner to the uploading user)."""
		previous = frappe.session.user
		frappe.set_user(owner or self.author.email)
		files_dir = Path(frappe.get_site_path("private", "files"))
		files_dir.mkdir(parents=True, exist_ok=True)
		stored = files_dir / filename
		stored.write_bytes(data)
		self.addCleanup(stored.unlink, missing_ok=True)
		try:
			return frappe.get_doc(
				{
					"doctype": "File",
					"file_name": filename,
					"file_url": f"/private/files/{filename}",
					"is_private": 1,
				}
			).insert(ignore_permissions=True)
		finally:
			# The uploader is the owner of the row; it is not the session the
			# rest of the test runs as. A Course Creator may not create a User.
			frappe.set_user(previous)

	def _unique(self, stem):
		return f"{stem}-{frappe.generate_hash(length=8)}.bin"

	@patch("frappe.enqueue")
	def test_reuploading_wrapped_bytes_is_not_poisoned_by_the_dedup(self, enqueue):
		"""create_document_asset re-points the upload's File row into the pinned
		documents tree. A later upload of the SAME bytes hash-matches that row,
		frappe's duplicate check adopts the pinned url into the new File doc,
		and frappe's own get_full_path refuses that tree — upload_file dies with
		"Cannot access file path" before this app ever runs. The re-point
		therefore clears the row's content_hash: the dedup never matches the
		pinned tree, and a re-upload writes a fresh file of its own."""
		data = b"<html><body>Module 2 manual</body></html>"
		first = self._uploaded_file(data, self._unique("manual") + ".html")
		frappe.set_user(self.author.email)
		asset = create_document_asset(file_url=first.file_url, allow_download=0)
		self.assets.append(asset)

		# The wrapped row carries no content hash any more.
		wrapped = frappe.db.get_value("File", {"file_url": original_url(asset, ".html")}, "content_hash")
		self.assertIsNone(wrapped)

		# A second author uploads the same manual again: a real File doc with
		# the same bytes runs frappe's duplicate check at save.
		second = frappe.new_doc("File")
		second.file_name = self._unique("manual") + ".html"
		second.is_private = 1
		second.content = data
		second.insert(ignore_permissions=True)  # must not adopt the pinned url
		self.assertTrue(second.file_url.startswith("/private/files/"), second.file_url)

	@patch("frappe.enqueue")
	def test_pdf_upload_wraps_moves_and_repoints(self, enqueue):
		filename = self._unique("spec") + ".pdf"
		file_doc = self._uploaded_file(make_source_pdf(), filename)
		frappe.set_user(self.author.email)  # instructor of a course: may upload

		name = create_document_asset(file_url=file_doc.file_url, allow_download=0)
		self.assets.append(name)

		row = frappe.db.get_value(
			"LMS Document Asset", name, ["kind", "status", "source_file", "allow_download"], as_dict=True
		)
		self.assertEqual(row.kind, "pdf")
		self.assertEqual(row.status, "Ready")
		self.assertEqual(row.source_file, original_url(name, ".pdf"))
		# The move: the pinned original exists, the upload tree copy is gone.
		self.assertTrue(original_path(name, ".pdf").is_file())
		self.assertEqual(original_path(name, ".pdf").read_bytes(), make_source_pdf())
		self.assertFalse(Path(file_doc.get_full_path()).exists())
		# The re-point: the File row follows the bytes it stands for.
		file_row = frappe.db.get_value(
			"File",
			file_doc.name,
			["file_url", "is_private", "attached_to_doctype", "attached_to_name"],
			as_dict=True,
		)
		self.assertEqual(file_row.file_url, original_url(name, ".pdf"))
		self.assertEqual(file_row.is_private, 1)
		self.assertEqual(file_row.attached_to_doctype, "LMS Document Asset")
		self.assertEqual(file_row.attached_to_name, name)
		# A pdf has nothing to convert: nothing may have been enqueued.
		enqueue.assert_not_called()

	@patch("frappe.enqueue")
	def test_office_upload_enqueues_conversion(self, enqueue):
		filename = self._unique("spec") + ".docx"
		file_doc = self._uploaded_file(make_docx(), filename)
		frappe.set_user(self.author.email)

		name = create_document_asset(file_url=file_doc.file_url, allow_download=1)
		self.assets.append(name)

		row = frappe.db.get_value(
			"LMS Document Asset", name, ["kind", "office_type", "status", "allow_download"], as_dict=True
		)
		self.assertEqual(row.kind, "office")
		self.assertEqual(row.office_type, "docx")
		self.assertEqual(row.status, "Converting")
		self.assertEqual(row.allow_download, 1)
		enqueue.assert_called_once()
		kwargs = enqueue.call_args.kwargs
		self.assertEqual(kwargs["queue"], "long")
		self.assertEqual(kwargs["asset_name"], name)

	@patch("frappe.enqueue")
	def test_html_upload_wraps_ready_at_once(self, enqueue):
		# A branded standalone .html page: classified html by its content,
		# nothing to convert, Ready the moment the wrap lands.
		filename = self._unique("module") + ".html"
		file_doc = self._uploaded_file(make_html(), filename)
		frappe.set_user(self.author.email)

		name = create_document_asset(file_url=file_doc.file_url)
		self.assets.append(name)

		row = frappe.db.get_value("LMS Document Asset", name, ["kind", "status", "source_file"], as_dict=True)
		self.assertEqual(row.kind, "html")
		self.assertEqual(row.status, "Ready")
		self.assertEqual(row.source_file, original_url(name, ".html"))
		self.assertTrue(original_path(name, ".html").is_file())
		enqueue.assert_not_called()

	def test_double_wrap_of_the_repointed_url_is_rejected(self):
		file_doc = self._uploaded_file(make_source_pdf(), self._unique("spec") + ".pdf")
		frappe.set_user(self.author.email)

		name = create_document_asset(file_url=file_doc.file_url)
		self.assets.append(name)

		# The re-pointed URL resolves to the live asset's File row; wrapping it
		# again must refuse rather than move the original out from under it.
		with self.assertRaises(frappe.ValidationError):
			create_document_asset(file_url=original_url(name, ".pdf"))
		# And the refusal left the live asset's original in place.
		self.assertTrue(original_path(name, ".pdf").is_file())

	def test_non_numeric_allow_download_is_a_validation_error(self):
		file_doc = self._uploaded_file(make_source_pdf(), self._unique("spec") + ".pdf")
		frappe.set_user(self.author.email)

		with self.assertRaises(frappe.ValidationError):
			create_document_asset(file_url=file_doc.file_url, allow_download="banana")
		self.assertEqual(frappe.db.get_value("File", file_doc.name, "attached_to_doctype"), None)
		self.assertTrue(Path(file_doc.get_full_path()).is_file())

	def test_learner_cannot_create(self):
		file_doc = self._uploaded_file(make_source_pdf(), self._unique("spec") + ".pdf")
		frappe.set_user(self.learner.email)

		with self.assertRaises(frappe.PermissionError):
			create_document_asset(file_url=file_doc.file_url)

	def test_another_author_cannot_wrap_a_foreign_file(self):
		# The upload gate lets every instructor upload, but the wrap moves the
		# file: author B must not be able to name author A's file URL and
		# thereby wrap — and move — A's upload.
		file_doc = self._uploaded_file(make_source_pdf(), self._unique("spec") + ".pdf")
		other = self._create_user("author-d2b@example.com", "Bart", "Other", ["Course Creator"])
		self._create_course(title="Documents Other Author Course", instructor=other.email)
		frappe.set_user(other.email)

		with self.assertRaises(frappe.PermissionError):
			create_document_asset(file_url=file_doc.file_url)
		# The refusal left the file where it was.
		self.assertTrue(Path(file_doc.get_full_path()).is_file())

	def test_moderator_may_wrap_anyones_file(self):
		moderator = self._create_user("moderator-d2c@example.com", "Mona", "Moderator", ["Moderator"])
		file_doc = self._uploaded_file(make_source_pdf(), self._unique("spec") + ".pdf")
		frappe.set_user(moderator.email)

		name = create_document_asset(file_url=file_doc.file_url)
		self.assets.append(name)
		self.assertEqual(frappe.db.get_value("LMS Document Asset", name, "kind"), "pdf")

	def test_encrypted_pdf_is_refused_at_upload(self):
		# A password-protected PDF cannot be stamped without its password: the
		# refusal belongs at upload, not on every later view.
		writer = PdfWriter()
		writer.append(PdfReader(io.BytesIO(make_source_pdf())))
		writer.encrypt("site-secret")
		encrypted = io.BytesIO()
		writer.write(encrypted)

		file_doc = self._uploaded_file(encrypted.getvalue(), self._unique("secret") + ".pdf")
		frappe.set_user(self.author.email)

		with self.assertRaises(frappe.ValidationError) as raised:
			create_document_asset(file_url=file_doc.file_url)
		self.assertIn("Password-protected", str(raised.exception))
		# No asset row was created and the upload is untouched.
		self.assertEqual(frappe.db.get_value("File", file_doc.name, "attached_to_doctype"), None)
		self.assertTrue(Path(file_doc.get_full_path()).is_file())

	def test_corrupt_pdf_is_refused_at_upload(self):
		"""A PDF whose magic is right and whose structure is not never lands.

		The file cannot be stored: frappe reads a PDF as it saves it, to
		look for scripts, and pypdf cannot get through this one. The
		app's own check refuses the encrypted PDFs frappe does store (see
		the test above), and between them an unusable original never
		becomes a document asset.
		"""
		from pypdf.errors import PdfReadError

		corrupt = b"%PDF-1.4\n" + bytes(range(256)) * 40 + b"startxref\n9\n%%EOF"
		self.assertTrue(sniff_document_magic(corrupt[:64]).startswith("application/pdf"))

		filename = self._unique("broken") + ".pdf"
		with self.assertRaises(PdfReadError):
			self._uploaded_file(corrupt, filename)

		self.assertFalse(
			frappe.db.exists("LMS Document Asset", {"original_name": filename}),
			"the corrupt file became a document asset",
		)


class TestDocumentsCacheSweep(DocumentServingTestUtils):
	def _stamped_file(self, asset, member, age_days=None, name=None, ext=".pdf"):
		cache = stamped_path(asset, member, ext)
		if name is not None:
			cache = cache.with_name(name)
		cache.parent.mkdir(parents=True, exist_ok=True)
		cache.write_bytes(b"%PDF-1.4 cached stamp")
		if age_days is not None:
			stale = time.time() - age_days * 24 * 60 * 60
			os.utime(cache, (stale, stale))
		return cache

	def test_prunes_stale_caches_and_keeps_fresh_ones(self):
		asset = self._make_asset(kind="pdf")
		stale = self._stamped_file(asset, self.learner.email, age_days=45)
		stale_png = self._stamped_file(asset, self.learner.email, age_days=45, ext=".png")
		stale_html = self._stamped_file(asset, self.learner.email, age_days=45, ext=".html")
		fresh = self._stamped_file(asset, self.other_learner.email)
		crashtmp = self._stamped_file(asset, self.learner.email, age_days=45, name="orphan.tmp")
		original = original_path(asset, ".pdf")

		documents_cache_sweep()

		self.assertFalse(stale.exists())
		self.assertFalse(stale_png.exists())  # image stamp caches prune too
		self.assertFalse(stale_html.exists())  # html stamp caches prune too
		self.assertFalse(crashtmp.exists())
		self.assertTrue(fresh.exists())
		self.assertTrue(original.is_file())  # originals are never cache

	def test_conf_STAMPED_CACHE_DAYS_overrides_the_default(self):
		asset = self._make_asset(kind="pdf")
		two_days_old = self._stamped_file(asset, self.learner.email, age_days=2)

		with patch.dict(frappe.local.conf, {"STAMPED_CACHE_DAYS": 1}):
			documents_cache_sweep()

		self.assertFalse(two_days_old.exists())

	def test_emptied_stamped_dir_is_removed_and_serving_rebuilds(self):
		asset = self._make_asset(kind="pdf")
		self._referencing_lesson(asset)
		self._enroll_learner()
		stale = self._stamped_file(asset, self.learner.email, age_days=45)

		documents_cache_sweep()

		self.assertFalse(stale.exists())
		self.assertFalse(stale.parent.exists())  # swept empty, dir dropped
		# A swept stamp is only a cache: the next view rebuilds it.
		response = self._serve(self.learner.email, asset)
		self.assertIn(self.learner.email, pdf_text(response.data))

	def test_missing_root_is_a_noop(self):
		documents_cache_sweep()  # must not raise whatever is on disk

	def test_sweep_is_wired_into_the_daily_scheduler(self):
		# The scheduler reads `scheduler_events`, and "daily" is one of its keys --
		# there is no hook called "daily".
		self.assertIn(
			"lms.lms.api_documents.documents_cache_sweep",
			frappe.get_hooks("scheduler_events").get("daily", []),
		)


class TestStampSingleFlight(DocumentServingTestUtils):
	"""The F5a rider: concurrent first views of one (asset, member) run ONE
	stamp build — the second viewer waits on the redis lock and reads the file
	the first wrote — instead of multiplying the pypdf/Pillow memory peak by
	the cohort size inside the backend's memory cap."""

	def test_concurrent_first_views_build_the_stamp_once(self):
		asset = self._make_asset(kind="pdf")
		source = original_path(asset, ".pdf")
		builds = []
		build_gate = threading.Lock()
		results, errors = {}, []
		site = frappe.local.site

		def build() -> bytes:
			with build_gate:
				builds.append(threading.get_ident())
			time.sleep(0.5)  # hold the door so the second viewer must queue
			return stamp_pdf(source.read_bytes(), build_stamp_pdf("Race", "race@example.com"))

		def viewer():
			try:
				# A thread of its own gets a site of its own: frappe.local is
				# thread-local, so the site path and the redis lock the
				# stamp path needs are not there without this.
				frappe.init(site=site)
				frappe.connect()
				try:
					results[threading.get_ident()] = _cached_derivative(
						asset, source, self.learner.email, ".pdf", build
					)
				finally:
					frappe.destroy()
			except Exception as error:  # reported through the asserts below
				errors.append(error)

		threads = [threading.Thread(target=viewer) for _ in range(2)]
		for thread in threads:
			thread.start()
		for thread in threads:
			thread.join()

		self.assertEqual(errors, [])
		self.assertEqual(len(builds), 1)  # one build served both viewers
		self.assertEqual(len(set(results.values())), 1)  # both served the same bytes
		self.assertTrue(stamped_path(asset, self.learner.email).is_file())


class TestDocumentAssetDeletion(DocumentServingTestUtils):
	"""The on_trash guard: an asset with download logs must be refused BEFORE
	any file is touched — delete_doc runs on_trash ahead of its own link
	check, so without the guard the rmtree wins and a later rollback cannot
	bring the files back."""

	def _log_download(self, asset):
		frappe.set_user("Administrator")
		return frappe.get_doc(
			{
				"doctype": "LMS Download Log",
				"member": self.learner.email,
				"document_asset": asset,
			}
		).insert(ignore_permissions=True)

	def test_download_logs_block_trash_and_files_survive(self):
		asset = self._make_asset(kind="pdf")
		self._log_download(asset)

		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("LMS Document Asset", asset)

		# The refusal is the point: both the row and the pinned original are
		# still exactly where they were.
		self.assertTrue(frappe.db.exists("LMS Document Asset", asset))
		self.assertTrue(original_path(asset, ".pdf").is_file())

	def test_trash_without_logs_removes_row_and_files(self):
		asset = self._make_asset(kind="pdf")

		frappe.delete_doc("LMS Document Asset", asset)

		self.assertFalse(frappe.db.exists("LMS Document Asset", asset))
		self.assertFalse(original_path(asset, ".pdf").exists())
