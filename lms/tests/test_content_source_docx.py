"""Tests for the frappe-free docx converter (package 2, document import).

Plain ``unittest.TestCase`` on purpose: :mod:`lms.lms.content_source_docx`
imports only stdlib and mammoth, so these need no site and run under plain
``python3 -m unittest``; CI also runs them through ``bench run-tests --app
lms``.

The docx fixture is built in memory with stdlib :mod:`zipfile` — one text
paragraph, one image part referenced through the legacy VML ``v:imagedata``
(the smallest image reference mammoth accepts). The converter never decodes
pixels, so a 1x1 PNG is enough — and its bytes must come back verbatim.
"""

import base64
import io
import unittest
import zipfile

from lms.lms.content_source_docx import MAX_DOCX_BYTES, docx_to_html

# 1x1 PNG; its pixels are never read.
PNG_1PX = base64.b64decode(
	"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)

CONTENT_TYPES_XML = (
	'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
	'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
	'<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
	'<Default Extension="xml" ContentType="application/xml"/>'
	'<Override PartName="/word/document.xml" '
	'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
	'<Default Extension="png" ContentType="image/png"/>'
	"</Types>"
)

ROOT_RELS_XML = (
	'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
	'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
	'<Relationship Id="rId1" '
	'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
	'Target="word/document.xml"/>'
	"</Relationships>"
)

DOCUMENT_XML = (
	'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
	'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
	' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
	' xmlns:v="urn:schemas-microsoft-com:vml">'
	"<w:body>"
	"<w:p><w:r><w:t>Imported lesson text</w:t></w:r></w:p>"
	'<w:p><w:r><w:pict><v:imagedata r:id="rIdImage1"/></w:pict></w:r></w:p>'
	"</w:body>"
	"</w:document>"
)


def build_docx(media_name="word/media/image1.png", relationship_target="media/image1.png"):
	"""A minimal docx in memory: one text paragraph plus one image part.

	``relationship_target`` is the target as written in
	``word/_rels/document.xml.rels``; the hostile-name case points both at a
	traversal name so the converter meets one it did not write itself.
	"""
	buffer = io.BytesIO()
	with zipfile.ZipFile(buffer, "w") as archive:
		archive.writestr("[Content_Types].xml", CONTENT_TYPES_XML)
		archive.writestr("_rels/.rels", ROOT_RELS_XML)
		archive.writestr("word/document.xml", DOCUMENT_XML)
		archive.writestr(
			"word/_rels/document.xml.rels",
			'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
			'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
			'<Relationship Id="rIdImage1" '
			'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
			f'Target="{relationship_target}"/>'
			"</Relationships>",
		)
		archive.writestr(media_name, PNG_1PX)
	return buffer.getvalue()


class DocxToHtmlTest(unittest.TestCase):
	def test_happy_path_paragraph_and_single_cid_image(self):
		html, images = docx_to_html(build_docx())
		self.assertIn("Imported lesson text", html)
		self.assertEqual(html.count('src="cid:1"'), 1)
		self.assertNotIn("cid:2", html)
		# no data-uris, no member names: only cid placeholders name an image
		self.assertNotIn("data:", html)
		self.assertNotIn("image1.png", html)
		self.assertEqual(images, [("cid:1", "image/png", PNG_1PX)])
		self.assertEqual(images[0][2], PNG_1PX)  # the image bytes come back exactly

	def test_hostile_media_part_name_never_leaks(self):
		# stdlib zipfile stores the traversal name verbatim; the part is
		# referenced, so mammoth itself converts it. Nothing but cid tokens
		# may surface in either return value.
		docx = build_docx(
			media_name="word/media/../../evil.png",
			relationship_target="media/../../evil.png",
		)
		html, images = docx_to_html(docx)
		self.assertNotIn("evil", html)
		self.assertNotIn("..", html)
		self.assertNotIn("data:", html)
		self.assertTrue(all("evil" not in token for token, _content_type, _blob in images), images)
		self.assertEqual(images, [("cid:1", "image/png", PNG_1PX)])

	def test_oversize_bytes_raise_value_error(self):
		with self.assertRaises(ValueError) as raised:
			docx_to_html(b"a" * (MAX_DOCX_BYTES + 1))
		self.assertIn(str(MAX_DOCX_BYTES), str(raised.exception))

	def test_plain_text_bytes_rejected(self):
		# a text file renamed .docx: not a zip at all
		with self.assertRaises(ValueError) as raised:
			docx_to_html(b"just a text file renamed .docx, no zip here")
		self.assertIn("not a docx", str(raised.exception))

	def test_zip_without_document_part_rejected(self):
		buffer = io.BytesIO()
		with zipfile.ZipFile(buffer, "w") as archive:
			archive.writestr("hello.txt", "a valid zip, but not a docx")
		with self.assertRaises(ValueError) as raised:
			docx_to_html(buffer.getvalue())
		self.assertIn("not a docx", str(raised.exception))


if __name__ == "__main__":
	unittest.main()
