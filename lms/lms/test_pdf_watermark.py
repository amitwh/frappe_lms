# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Standalone tests for lms.lms.pdf_watermark -- no frappe site required.

Runs anywhere from the repo root: ``python3 -m unittest lms.lms.test_pdf_watermark -v``.
Needs only pypdf and reportlab (the same deps the module uses).
"""

import io
import unittest

from pypdf import PdfReader
from reportlab.lib.pagesizes import A4, landscape, letter
from reportlab.pdfgen import canvas

from lms.lms.pdf_watermark import build_stamp_pdf, stamp_pdf

NAME_A = "Asha Verma"
EMAIL_A = "asha@example.com"
NAME_B = "Ravi Kumar"
EMAIL_B = "ravi@example.com"


def make_source_pdf(page_count: int, pagesize=A4) -> bytes:
	"""Build a source PDF whose page i carries the marker ``SOURCE PAGE i``."""
	buf = io.BytesIO()
	c = canvas.Canvas(buf, pagesize=pagesize)
	for i in range(page_count):
		c.setFont("Helvetica", 14)
		c.drawString(72, pagesize[1] - 72, f"SOURCE PAGE {i}")
		c.showPage()
	c.save()
	return buf.getvalue()


def page_texts(pdf_bytes: bytes) -> list:
	return [page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf_bytes)).pages]


class TestBuildStamp(unittest.TestCase):
	def test_builds_a_valid_single_page_pdf(self):
		stamp = build_stamp_pdf(NAME_A, EMAIL_A)

		self.assertTrue(stamp.startswith(b"%PDF"))
		reader = PdfReader(io.BytesIO(stamp))
		self.assertEqual(len(reader.pages), 1)
		self.assertIn(NAME_A, page_texts(stamp)[0])
		self.assertIn(EMAIL_A, page_texts(stamp)[0])

	def test_rejects_a_fully_blank_identity(self):
		with self.assertRaises(ValueError):
			build_stamp_pdf("", "")
		with self.assertRaises(ValueError):
			build_stamp_pdf("   ", "\t")

	def test_builds_with_only_one_identity_field(self):
		name_only = page_texts(build_stamp_pdf(NAME_A, ""))[0]
		self.assertIn(NAME_A, name_only)

		email_only = page_texts(build_stamp_pdf("", EMAIL_A))[0]
		self.assertIn(EMAIL_A, email_only)

	def test_two_users_get_different_stamps(self):
		stamp_a = build_stamp_pdf(NAME_A, EMAIL_A)
		stamp_b = build_stamp_pdf(NAME_B, EMAIL_B)

		self.assertNotEqual(stamp_a, stamp_b)


class TestStampPdf(unittest.TestCase):
	def test_merge_changes_the_bytes_and_keeps_the_page_count(self):
		source = make_source_pdf(page_count=2)
		stamped = stamp_pdf(source, build_stamp_pdf(NAME_A, EMAIL_A))

		self.assertTrue(stamped.startswith(b"%PDF"))
		self.assertNotEqual(stamped, source)
		self.assertEqual(
			len(PdfReader(io.BytesIO(stamped)).pages),
			len(PdfReader(io.BytesIO(source)).pages),
		)

	def test_every_page_of_a_multi_page_source_is_stamped(self):
		source = make_source_pdf(page_count=3)
		stamped = stamp_pdf(source, build_stamp_pdf(NAME_A, EMAIL_A))

		self.assertEqual(len(page_texts(stamped)), 3)
		for i, text in enumerate(page_texts(stamped)):
			self.assertIn(NAME_A, text, f"page {i} missing the member name")
			self.assertIn(EMAIL_A, text, f"page {i} missing the member email")
			# The merge overlays; it must not replace the original content.
			self.assertIn(f"SOURCE PAGE {i}", text, f"page {i} lost its original content")

	def test_stamp_scales_to_a_landscape_letter_page(self):
		source = make_source_pdf(page_count=1, pagesize=landscape(letter))
		stamped = stamp_pdf(source, build_stamp_pdf(NAME_A, EMAIL_A))

		self.assertIn(NAME_A, page_texts(stamped)[0])
		self.assertIn(EMAIL_A, page_texts(stamped)[0])

	def test_two_users_derivatives_carry_their_own_identity_only(self):
		source = make_source_pdf(page_count=1)
		derivative_a = stamp_pdf(source, build_stamp_pdf(NAME_A, EMAIL_A))
		derivative_b = stamp_pdf(source, build_stamp_pdf(NAME_B, EMAIL_B))

		text_a = page_texts(derivative_a)[0]
		self.assertIn(EMAIL_A, text_a)
		self.assertNotIn(EMAIL_B, text_a)

		text_b = page_texts(derivative_b)[0]
		self.assertIn(EMAIL_B, text_b)
		self.assertNotIn(EMAIL_A, text_b)


if __name__ == "__main__":
	unittest.main()
