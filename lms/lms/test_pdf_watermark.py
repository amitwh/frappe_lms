# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Standalone tests for lms.lms.pdf_watermark -- no frappe site required.

Runs anywhere from the repo root: ``python3 -m unittest lms.lms.test_pdf_watermark -v``.
Needs only pypdf, reportlab and Pillow (the same deps the module uses).
"""

import io
import unittest

from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4, landscape, letter
from reportlab.pdfgen import canvas

from lms.lms.pdf_watermark import (
	HTML_STAMP_MARKER,
	build_stamp_image,
	build_stamp_pdf,
	inject_stamp,
	stamp_image,
	stamp_pdf,
)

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


def encoded_image(image: Image, fmt: str) -> bytes:
	"""Serialise a Pillow image in fmt; the fixture builder for stamp_image."""
	buf = io.BytesIO()
	image.save(buf, format=fmt, quality=95)
	return buf.getvalue()


def opened(data: bytes) -> Image:
	"""A loaded Pillow image from bytes (the tests' assertion lens)."""
	with Image.open(io.BytesIO(data)) as image:
		image.load()
		return image


def make_png(fill=(255, 255, 255, 255), size=(600, 400)) -> bytes:
	return encoded_image(Image.new("RGBA", size, fill), "PNG")


def make_jpeg(fill=(255, 255, 255), size=(600, 400)) -> bytes:
	return encoded_image(Image.new("RGB", size, fill), "JPEG")


class TestBuildStampImage(unittest.TestCase):
	def test_builds_a_valid_stamp_in_each_format(self):
		for fmt, pil_format in (("png", "PNG"), ("jpeg", "JPEG")):
			with self.subTest(fmt=fmt):
				stamp = opened(build_stamp_image(NAME_A, EMAIL_A, fmt))
				self.assertEqual(stamp.format, pil_format)
				self.assertEqual(stamp.size, (595, 842))

	def test_png_stamp_is_an_alpha_layer(self):
		# The png form is the compositable overlay: an alpha band whose base
		# is fully transparent, with the text ink the only opacity.
		stamp = opened(build_stamp_image(NAME_A, EMAIL_A, "png"))
		self.assertIn("A", stamp.getbands())
		self.assertEqual(stamp.getextrema()[3][0], 0)  # transparent base present
		# VISIBLE ink, not just present: an alpha floor guards the invisible
		# stamp class (a naive paste of an RGBA tile through itself as mask
		# renders the contract's 31/255 ink at ~4/255 -- technically nonzero).
		self.assertGreaterEqual(stamp.getextrema()[3][1], 20)

	def test_jpeg_stamp_is_flattened_on_a_white_free_base(self):
		# A jpeg cannot carry alpha; the artifact flattens onto BLACK, so no
		# pixel may approach white (a white base would imply a white page).
		stamp = opened(build_stamp_image(NAME_A, EMAIL_A, "jpeg")).convert("RGB")
		self.assertLessEqual(stamp.getextrema()[0][1], 60)
		self.assertLessEqual(stamp.getextrema()[1][1], 60)
		self.assertLessEqual(stamp.getextrema()[2][1], 60)

	def test_rejects_a_fully_blank_identity(self):
		with self.assertRaises(ValueError):
			build_stamp_image("", "", "png")
		with self.assertRaises(ValueError):
			build_stamp_image("   ", "\t", "jpeg")

	def test_builds_with_only_one_identity_field(self):
		name_only = build_stamp_image(NAME_A, "", "png")
		email_only = build_stamp_image("", EMAIL_A, "png")
		self.assertNotEqual(name_only, email_only)

	def test_two_users_get_different_stamps(self):
		for fmt in ("png", "jpeg"):
			with self.subTest(fmt=fmt):
				self.assertNotEqual(
					build_stamp_image(NAME_A, EMAIL_A, fmt), build_stamp_image(NAME_B, EMAIL_B, fmt)
				)

	def test_rejects_an_unknown_format(self):
		with self.assertRaises(ValueError):
			build_stamp_image(NAME_A, EMAIL_A, "gif")


class TestStampImage(unittest.TestCase):
	def test_png_round_trip_returns_png_and_changes_the_bytes(self):
		source = make_png()
		stamped, out_fmt = stamp_image(source, NAME_A, EMAIL_A)

		self.assertEqual(out_fmt, "png")
		self.assertEqual(opened(stamped).format, "PNG")
		self.assertNotEqual(stamped, source)

	def test_jpeg_round_trip_stays_jpeg(self):
		source = make_jpeg()
		stamped, out_fmt = stamp_image(source, NAME_A, EMAIL_A)

		self.assertEqual(out_fmt, "jpeg")
		self.assertEqual(opened(stamped).format, "JPEG")
		self.assertNotEqual(stamped, source)

	def test_jpeg_stamp_flattens_onto_the_actual_image(self):
		# Grey 115 at ~12% over a white jpeg blends to ~238: the background
		# must stay untouched white, the text must stay that light (proving
		# the alpha flattened onto the image, not onto a white or black box).
		stamped, _ = stamp_image(make_jpeg(), NAME_A, EMAIL_A)
		image = opened(stamped).convert("RGB")

		for band in image.getextrema():
			self.assertGreaterEqual(band[0], 230)  # nothing darker than ~12% grey
		# The stamp must actually DARKEN somewhere: a visible ink reaches
		# ~238 on white, while the invisible-stamp regression (alpha ~4/255,
		# e.g. a naive paste of an RGBA tile through itself as mask) never
		# dips below ~253 and would pass every one-sided assertion above.
		self.assertLessEqual(min(band[0] for band in image.getextrema()), 245)
		pixels = image.size[0] * image.size[1]
		# Every pixel is either background (R=255) or grey stamp ink, so the
		# R histogram counts the untouched background exactly.
		unchanged = image.histogram()[255]
		self.assertGreater(unchanged, pixels // 2)  # background untouched
		self.assertLess(unchanged, pixels)  # the stamp really drew something

	def test_png_transparency_survives_the_stamp(self):
		source = make_png(fill=(0, 0, 0, 0))  # fully transparent
		stamped, _ = stamp_image(source, NAME_A, EMAIL_A)
		image = opened(stamped)

		self.assertEqual(image.mode, "RGBA")
		alpha = image.getchannel("A")
		self.assertGreater(alpha.histogram()[0], alpha.size[0] * alpha.size[1] // 2)  # base still transparent
		# Same visibility floor as the artifact test: opacity the eye can
		# actually see, not merely > 0 (guards the ~4/255 invisible paste).
		self.assertGreaterEqual(alpha.getextrema()[1], 20)

	def test_two_users_get_different_stamped_outputs(self):
		source = make_png()
		stamped_a, _ = stamp_image(source, NAME_A, EMAIL_A)
		stamped_b, _ = stamp_image(source, NAME_B, EMAIL_B)

		self.assertNotEqual(stamped_a, stamped_b)
		# Both differ from the source, and (png being lossless) the diff is
		# a real pixel difference, not just re-encoding noise.
		self.assertNotEqual(stamped_a, source)
		self.assertNotEqual(stamped_b, source)

	def test_rejects_non_png_jpeg_formats(self):
		for fmt in ("GIF", "WEBP", "BMP"):
			with self.subTest(fmt=fmt):
				source = encoded_image(Image.new("RGB", (60, 40), (9, 9, 9)), fmt)
				with self.assertRaises(ValueError):
					stamp_image(source, NAME_A, EMAIL_A)

	def test_blank_identity_is_refused_through_the_serving_entry(self):
		with self.assertRaises(ValueError):
			stamp_image(make_png(), "", "  ")

	def test_damaged_input_propagates_pillows_own_error(self):
		# Garbage bytes are not a format question: Pillow's error surfaces
		# (the module contract -- nothing is swallowed).
		with self.assertRaises(UnidentifiedImageError):
			stamp_image(b"not an image at all", NAME_A, EMAIL_A)


def html_doc(body: str, *, doctype: bool = True, close_html: bool = True) -> str:
	"""A well-formed page whose ``<body>`` carries ``body`` verbatim."""
	head = "<!DOCTYPE html>\n<html>\n<head><title>Manual</title></head>\n" if doctype else ""
	tail = "\n</html>" if close_html else ""
	return f"{head}<body>\n{body}\n</body>{tail}"


class TestInjectStamp(unittest.TestCase):
	def test_banner_lands_just_before_the_body_close(self):
		source = html_doc("<h1>Mix Design Manual</h1>")
		stamped = inject_stamp(NAME_A, EMAIL_A, source)

		self.assertIn(HTML_STAMP_MARKER, stamped)
		self.assertIn("ci-stamp:", stamped)
		# Inside <body>, before </body>: the earliest the browser could tear
		# the banner down is at the end of the page's own content.
		self.assertLess(stamped.index(HTML_STAMP_MARKER), stamped.index("</body>"))
		self.assertGreater(stamped.index(HTML_STAMP_MARKER), stamped.index("<body>"))
		# The page's own content survives the insertion untouched.
		self.assertIn("<h1>Mix Design Manual</h1>", stamped)

	def test_closing_tags_match_case_insensitively(self):
		source = "<HTML><BODY><p>UPPER</p></BODY></HTML>"
		stamped = inject_stamp(NAME_A, EMAIL_A, source)
		self.assertLess(stamped.index(HTML_STAMP_MARKER), stamped.index("</BODY>"))

	def test_no_body_falls_back_to_before_html_close(self):
		source = "<html><p>no body tag</p></html>"
		stamped = inject_stamp(NAME_A, EMAIL_A, source)

		self.assertNotIn("</body>", stamped)
		self.assertLess(stamped.index(HTML_STAMP_MARKER), stamped.index("</html>"))

	def test_no_closing_tag_at_all_appends_at_the_end(self):
		# Malformed html still gets its banner: attribution must not depend
		# on the document being well-formed.
		source = "<p>a fragment that never closed anything"
		stamped = inject_stamp(NAME_A, EMAIL_A, source)

		self.assertIn(HTML_STAMP_MARKER, stamped)
		self.assertTrue(stamped.startswith(source))
		self.assertIn(NAME_A, stamped)

	def test_reinjecting_does_not_duplicate_the_banner(self):
		stamped_once = inject_stamp(NAME_A, EMAIL_A, html_doc("<p>x</p>"))
		stamped_twice = inject_stamp(NAME_A, EMAIL_A, stamped_once)
		stamped_other = inject_stamp(NAME_B, EMAIL_B, stamped_once)

		self.assertEqual(stamped_once, stamped_twice)
		self.assertEqual(stamped_once, stamped_other)  # even for another member
		self.assertEqual(stamped_once.count(HTML_STAMP_MARKER), 1)
		self.assertEqual(stamped_once.count("ci-stamp:"), 1)

	def test_banner_carries_the_identity_and_nothing_else(self):
		stamped = inject_stamp(NAME_A, EMAIL_A, html_doc("<p>x</p>"))

		self.assertIn(f"{NAME_A} | {EMAIL_A}", stamped)
		self.assertNotIn(NAME_B, stamped)
		# Self-contained and unintrusive: no script, no stylesheet link, no
		# interactive surface -- inline styles, aria-hidden, pointer-events.
		self.assertNotIn("<script", stamped)
		self.assertNotIn("<link", stamped)
		self.assertIn('aria-hidden="true"', stamped)
		self.assertIn("pointer-events:none", stamped)
		self.assertIn("position:fixed", stamped)
		# The machine-readable form carries the same identity.
		self.assertIn(f"<!-- ci-stamp: {NAME_A} | {EMAIL_A} -->", stamped)

	def test_identity_is_html_escaped(self):
		# A hostile full_name must neither break out of the banner div nor
		# terminate the comment early; html.escape neutralises both.
		evil_name = 'Asha "--><script>alert(1)</script>'
		stamped = inject_stamp(evil_name, EMAIL_A, html_doc("<p>x</p>"))

		self.assertNotIn("<script>alert(1)</script>", stamped)
		self.assertIn("&lt;script&gt;", stamped)
		# Exactly one --> : the injected comment's own terminator. The hostile
		# name opened with --> and must not have produced an early second one.
		self.assertEqual(stamped.count("-->"), 1)

	def test_blank_identity_is_refused(self):
		with self.assertRaises(ValueError):
			inject_stamp("", "", html_doc("<p>x</p>"))

	def test_builds_with_only_one_identity_field(self):
		name_only = inject_stamp(NAME_A, "", html_doc("<p>x</p>"))
		email_only = inject_stamp("", EMAIL_A, html_doc("<p>x</p>"))
		self.assertIn(NAME_A, name_only)
		self.assertNotIn("|", name_only)
		self.assertIn(EMAIL_A, email_only)

	def test_two_users_get_different_banners(self):
		source = html_doc("<p>x</p>")
		stamped_a = inject_stamp(NAME_A, EMAIL_A, source)
		stamped_b = inject_stamp(NAME_B, EMAIL_B, source)

		self.assertNotEqual(stamped_a, stamped_b)
		self.assertIn(EMAIL_A, stamped_a)
		self.assertNotIn(EMAIL_B, stamped_a)


if __name__ == "__main__":
	unittest.main()
