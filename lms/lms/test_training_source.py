# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

"""Unit tests for the training programme source format.

The parser is frappe-free on purpose, so these run without a site.
"""

import unittest

from lms.lms.training_source import ProgrammeError, parse_programme

PROGRAMME = """programme: TRN-002
title: Concrete Technology (Foundation)
hours: 12
domain: Concrete & Raw Materials
tags: Concrete Technology, Cement
short_introduction: Cement chemistry, aggregates, admixtures.
---

A course description that runs for two paragraphs.

It has a second paragraph.

# Chapter: Cement and hydration

## Lesson: The clinker phases

The body of the first lesson.

- a bullet
- another bullet

## Lesson: Hydration and heat

The body of the second lesson.

# Chapter: Aggregates

## Lesson: Grading and shape

The body of the third lesson.
"""


class TestParseProgramme(unittest.TestCase):
	def test_header_fields(self):
		programme = parse_programme(PROGRAMME)
		self.assertEqual(programme["programme"], "TRN-002")
		self.assertEqual(programme["title"], "Concrete Technology (Foundation)")
		self.assertEqual(programme["hours"], "12")
		self.assertEqual(programme["domain"], "Concrete & Raw Materials")
		self.assertEqual(programme["tags"], "Concrete Technology, Cement")
		self.assertEqual(programme["short_introduction"], "Cement chemistry, aggregates, admixtures.")

	def test_description_stops_at_the_first_chapter(self):
		programme = parse_programme(PROGRAMME)
		self.assertIn("A course description that runs for two paragraphs.", programme["description"])
		self.assertIn("It has a second paragraph.", programme["description"])
		self.assertNotIn("Chapter:", programme["description"])

	def test_chapters_and_lessons(self):
		programme = parse_programme(PROGRAMME)
		self.assertEqual(len(programme["chapters"]), 2)
		self.assertEqual(
			[chapter["title"] for chapter in programme["chapters"]],
			["Cement and hydration", "Aggregates"],
		)
		self.assertEqual(len(programme["chapters"][0]["lessons"]), 2)
		self.assertEqual(len(programme["chapters"][1]["lessons"]), 1)

	def test_lesson_body_keeps_its_own_markdown(self):
		programme = parse_programme(PROGRAMME)
		body = programme["chapters"][0]["lessons"][0]["body"]
		self.assertIn("The body of the first lesson.", body)
		self.assertIn("- a bullet", body)
		self.assertIn("- another bullet", body)
		# The next lesson's heading is not part of this body.
		self.assertNotIn("Hydration and heat", body)

	def test_a_lesson_body_may_carry_its_own_headings(self):
		source = PROGRAMME.replace(
			"The body of the first lesson.", "## A sub-heading\n\nThe body of the first lesson."
		)
		programme = parse_programme(source)
		body = programme["chapters"][0]["lessons"][0]["body"]
		self.assertIn("## A sub-heading", body)

	def test_a_missing_header_separator_is_refused(self):
		with self.assertRaises(ProgrammeError):
			parse_programme("programme: TRN-002\ntitle: Nothing\n")

	def test_an_unknown_header_key_is_refused(self):
		with self.assertRaises(ProgrammeError):
			parse_programme("programme: TRN-002\ncolour: blue\n---\n\n# Chapter: C\n\n## Lesson: L\n\nx\n")

	def test_a_header_line_without_a_colon_is_refused(self):
		with self.assertRaises(ProgrammeError):
			parse_programme("programme TRN-002\n---\n\n# Chapter: C\n\n## Lesson: L\n\nx\n")

	def test_a_file_with_no_chapters_is_refused(self):
		with self.assertRaises(ProgrammeError):
			parse_programme("title: Nothing\n---\n\nJust a description.\n")

	def test_a_chapter_with_no_lessons_is_refused(self):
		with self.assertRaises(ProgrammeError):
			parse_programme("title: Nothing\n---\n\n# Chapter: Empty\n")

	def test_a_lesson_before_any_chapter_is_refused(self):
		with self.assertRaises(ProgrammeError):
			parse_programme("title: Nothing\n---\n\n## Lesson: Orphan\n\nx\n")

	def test_text_outside_a_lesson_is_refused(self):
		with self.assertRaises(ProgrammeError):
			parse_programme("title: Nothing\n---\n\n# Chapter: C\n\nStray text.\n")

	def test_a_missing_title_is_refused(self):
		with self.assertRaises(ProgrammeError):
			parse_programme("programme: TRN-002\n---\n\n# Chapter: C\n\n## Lesson: L\n\nx\n")


if __name__ == "__main__":
	unittest.main()
