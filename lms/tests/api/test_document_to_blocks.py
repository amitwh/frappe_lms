# Copyright (c) 2026, Frappe and Contributors
# See license.txt

import json

import frappe

from lms.lms.api_authoring import MAX_HTML_SOURCE_CHARS, document_to_blocks
from lms.lms.test_helpers import BaseTestUtils
from lms.tests.test_content_source_docx import build_docx

SVG_HTML = (
	"<p>Before the drawing</p>"
	'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20"><circle cx="10" cy="10" r="8"/></svg>'
)


class TestDocumentToBlocks(BaseTestUtils):
	"""The document import endpoint: HTML paste and uploaded docx, no lesson saved."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.author = cls._create_user(
			f"doc-import-author-{hash}@example.com", "Doc", "Author", ["Course Creator"]
		)
		cls.learner = cls._create_user(
			f"doc-import-learner-{hash}@example.com", "Doc", "Learner", ["LMS Student"]
		)
		cls.course = cls._create_course(title=f"Document Import Course {hash}", instructor=cls.author.name)
		cls.chapter = cls._create_chapter(f"Document Import Chapter {hash}", cls.course.name)
		cls.lesson = cls._create_lesson(
			f"Document Import Lesson {hash}", cls.chapter.name, cls.course.name
		).name

	def setUp(self):
		super().setUp()
		frappe.set_user(self.author.name)
		self.addCleanup(frappe.set_user, "Administrator")

	def _lesson_count(self):
		return frappe.db.count("Course Lesson")

	def _upload(self, file_name, content):
		file = frappe.get_doc(
			{"doctype": "File", "file_name": file_name, "is_private": 1, "content": content}
		).insert()
		return file.file_url

	def _blocks(self, result):
		return json.loads(result["content"])["blocks"]

	# HTML paste
	# ----------

	def test_html_with_an_inline_svg_yields_an_svg_block(self):
		before = self._lesson_count()

		result = document_to_blocks(self.chapter.name, "html", source=SVG_HTML)

		blocks = self._blocks(result)
		self.assertIn("svgBlock", [block["type"] for block in blocks])
		markup = next(block for block in blocks if block["type"] == "svgBlock")["data"]["markup"]
		self.assertIn("<circle", markup)
		self.assertEqual(self._lesson_count(), before)

	def test_html_over_the_character_cap_is_refused(self):
		source = "<p>x</p>" + "a" * MAX_HTML_SOURCE_CHARS
		with self.assertRaises(frappe.ValidationError):
			document_to_blocks(self.chapter.name, "html", source=source)

	def test_html_without_a_source_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			document_to_blocks(self.chapter.name, "html")

	def test_an_unknown_source_format_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			document_to_blocks(self.chapter.name, "markdown", source="# no")

	# docx upload
	# -----------

	def test_docx_images_are_stored_and_attached_to_the_lesson(self):
		file_url = self._upload("lesson.docx", build_docx())
		before = self._lesson_count()

		result = document_to_blocks(self.chapter.name, "docx", file_url=file_url, lesson=self.lesson)

		blocks = self._blocks(result)
		self.assertIn("Imported lesson text", json.dumps(blocks))
		image_blocks = [block for block in blocks if block["type"] == "image"]
		self.assertEqual(len(image_blocks), 1)
		url = image_blocks[0]["data"]["url"]
		self.assertTrue(url.startswith("/private/files/"), url)
		stored = frappe.db.get_value(
			"File",
			{"file_url": url},
			["is_private", "attached_to_doctype", "attached_to_name"],
			as_dict=True,
		)
		self.assertEqual(stored.is_private, 1)
		self.assertEqual(
			(stored.attached_to_doctype, stored.attached_to_name), ("Course Lesson", self.lesson)
		)
		self.assertEqual(self._lesson_count(), before)

	def test_docx_images_without_a_lesson_attach_to_the_chapter(self):
		file_url = self._upload("chapter.docx", build_docx())

		result = document_to_blocks(self.chapter.name, "docx", file_url=file_url)

		image_blocks = [block for block in self._blocks(result) if block["type"] == "image"]
		self.assertEqual(len(image_blocks), 1)
		stored = frappe.db.get_value(
			"File",
			{"file_url": image_blocks[0]["data"]["url"]},
			["is_private", "attached_to_doctype", "attached_to_name"],
			as_dict=True,
		)
		self.assertEqual(stored.is_private, 1)
		self.assertEqual(
			(stored.attached_to_doctype, stored.attached_to_name), ("Course Chapter", self.chapter.name)
		)

	def test_docx_without_a_file_url_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			document_to_blocks(self.chapter.name, "docx")

	def test_a_non_docx_file_is_refused(self):
		file_url = self._upload("notes.txt", b"plain text, not a zip")

		with self.assertRaises(frappe.ValidationError) as raised:
			document_to_blocks(self.chapter.name, "docx", file_url=file_url, lesson=self.lesson)
		self.assertIn("docx", str(raised.exception))

	# Gates
	# -----

	def test_a_learner_without_course_rights_is_refused(self):
		frappe.set_user(self.learner.name)
		self.addCleanup(frappe.set_user, "Administrator")

		with self.assertRaises(frappe.PermissionError):
			document_to_blocks(self.chapter.name, "html", source=SVG_HTML)

	def test_a_lesson_from_another_chapter_is_refused(self):
		other_chapter = self._create_chapter(
			f"Document Import Other Chapter {frappe.generate_hash(length=6)}", self.course.name
		)

		with self.assertRaises(frappe.ValidationError):
			document_to_blocks(
				other_chapter.name, "docx", file_url="/private/files/whatever.docx", lesson=self.lesson
			)
