"""The svgBlock markup a lesson stores goes through `sanitize_svg` on every save:
whether the content arrives as the dict the SPA posts or as the JSON string the
field stores, each block's markup is cleaned in place, and a legacy HTML body is
left alone.
"""

import json

import frappe

from lms.lms.html_sanitizer import sanitize_lesson_svg_blocks
from lms.lms.test_helpers import BaseTestUtils

MALICIOUS = '<svg><script>alert(1)</script><rect width="1"/></svg>'


def _editorjs(*blocks):
	return json.dumps({"time": 1765194986690, "blocks": list(blocks), "version": "2.29.0"})


def _svg_block(markup):
	return {"id": "s1", "type": "svgBlock", "data": {"markup": markup, "caption": "A drawing"}}


class TestSanitizeLessonSvgBlocks(BaseTestUtils):
	"""The walker over lesson content, called with every shape the field holds."""

	def test_a_malicious_svg_block_is_sanitized_in_place(self):
		content = {"blocks": [_svg_block(MALICIOUS)]}
		result = sanitize_lesson_svg_blocks(content)
		markup = result["blocks"][0]["data"]["markup"]
		self.assertIn("<rect", markup)
		self.assertNotIn("script", markup)
		self.assertNotIn("alert", markup)
		self.assertIs(result, content)

	def test_a_markup_that_sanitizes_to_nothing_is_dropped(self):
		content = {"blocks": [_svg_block("<div>x</div>")]}
		result = sanitize_lesson_svg_blocks(content)
		block_data = result["blocks"][0]["data"]
		self.assertNotIn("markup", block_data)
		self.assertEqual(block_data["caption"], "A drawing")

	def test_a_non_svg_block_passes_through_untouched(self):
		content = {"blocks": [{"type": "markdown", "data": {"text": "<b>bold</b>"}}]}
		result = sanitize_lesson_svg_blocks(content)
		self.assertEqual(result, content)

	def test_a_json_string_stays_a_json_string(self):
		result = sanitize_lesson_svg_blocks(_editorjs(_svg_block(MALICIOUS)))
		self.assertIsInstance(result, str)
		markup = json.loads(result)["blocks"][0]["data"]["markup"]
		self.assertIn("<rect", markup)
		self.assertNotIn("script", markup)

	def test_a_legacy_html_string_is_returned_unchanged(self):
		content = "<p>{{ Quiz }}</p>"
		self.assertIs(sanitize_lesson_svg_blocks(content), content)

	def test_none_stays_none(self):
		self.assertIsNone(sanitize_lesson_svg_blocks(None))

	def test_malformed_json_is_returned_unchanged(self):
		content = '{"blocks": ['
		self.assertIs(sanitize_lesson_svg_blocks(content), content)


class TestLessonSaveSanitizesSvg(BaseTestUtils):
	"""The save path: a lesson inserted the way the app stores it comes out clean."""

	def setUp(self):
		super().setUp()
		self._create_user("frappe@example.com", "Frappe", "Admin", ["Moderator", "Course Creator"])
		self.course = self._create_course(title="SVG Sanitization Course")
		self.chapter = self._create_chapter("SVG Sanitization Chapter", self.course.name)

	def test_a_saved_lesson_sanitizes_its_svg_block(self):
		content = _editorjs(
			_svg_block(MALICIOUS),
			{"type": "markdown", "data": {"text": "A drawing below"}},
		)
		lesson = self._create_lesson("SVG Sanitization Lesson", self.chapter.name, self.course.name, content)
		stored = frappe.db.get_value("Course Lesson", lesson.name, "content")
		self.assertNotIn("script", stored)
		self.assertNotIn("alert", stored)
		blocks = json.loads(stored)["blocks"]
		self.assertIn("<rect", blocks[0]["data"]["markup"])
		self.assertEqual(blocks[1]["data"]["text"], "A drawing below")
