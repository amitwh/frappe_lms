# Copyright (c) 2026, Frappe and Contributors
# See license.txt

"""Integration tests for the quiz-paper preview and import endpoints (bench/CI
only): the parsed structure, the appended question rows, the quiz's own
validation speaking through an import, and the permission gates."""

import frappe

from lms.lms.api_authoring import (
	MAX_PAPER_SOURCE_CHARS,
	import_paper_into_quiz,
	parse_question_paper_preview,
)
from lms.lms.test_helpers import BaseTestUtils

TWO_QUESTION_PAPER = """# Quiz: Import Basics
passing: 50

## Q1. What is Slump? (marks: 2, type: choices)
- [x] A measure of workability
- [ ] A measure of strength

## Q2. Name one curing method. (marks: 3, type: input)
ans: ponding
"""

MALFORMED_PAPER = """# Quiz: Broken Paper

## Q1. No option is marked correct here? (type: choices)
- [ ] yes
- [ ] no
"""

# Parses cleanly, but appended to a quiz that already has objective rows it
# trips the quiz doctype's own open-ended rule, not the parser.
MIXED_PAPER = """# Quiz: Mixed Import

## Q1. Pick one. (type: choices)
- [x] yes
- [ ] no

## Q2. Discuss curing at length. (type: open)
"""


class TestQuizPaperImport(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.author = cls._create_user(
			f"paper-import-author-{hash}@example.com", "Paper", "Author", ["Course Creator"]
		)
		cls.learner = cls._create_user(
			f"paper-import-learner-{hash}@example.com", "Paper", "Learner", ["LMS Student"]
		)
		cls.moderator = cls._create_user(
			f"paper-import-moderator-{hash}@example.com", "Paper", "Moderator", ["Moderator"]
		)
		cls._require_no_moderators(cls.author.name, cls.learner.name)
		cls.course = cls._create_course(title=f"Paper Import Course {hash}", instructor=cls.author.name)
		cls.chapter = cls._create_chapter(f"Paper Import Chapter {hash}", cls.course.name)
		objective = cls._create_quiz_questions()[:2]
		cls.quiz = cls._create_quiz(objective, title=f"Paper Import Objective Quiz {hash}")
		cls._set_authors("LMS Quiz", cls.quiz.name, [cls.author.name])
		cls._stamp_legacy_quiz_placement(cls.quiz.name, cls.course.name)

	def setUp(self):
		super().setUp()
		frappe.set_user(self.moderator.name)
		self.addCleanup(frappe.set_user, "Administrator")

	# Preview
	# -------

	def test_preview_returns_the_parsed_structure(self):
		result = parse_question_paper_preview(paper=TWO_QUESTION_PAPER)

		self.assertEqual(result["title"], "Import Basics")
		self.assertEqual(result["passing_percentage"], 50)
		self.assertEqual(len(result["questions"]), 2)
		first, second = result["questions"]
		self.assertEqual(first["type"], "Choices")
		self.assertEqual(first["marks"], 2)
		self.assertEqual(second["type"], "User Input")
		self.assertEqual(second["marks"], 3)

	# Import
	# ------

	def test_import_appends_question_rows_to_the_quiz(self):
		rows_before = len(frappe.get_doc("LMS Quiz", self.quiz.name).questions)

		result = import_paper_into_quiz(quiz=self.quiz.name, paper=TWO_QUESTION_PAPER)

		self.assertEqual(result, {"quiz": self.quiz.name, "added": 2})
		rows = frappe.get_doc("LMS Quiz", self.quiz.name).questions
		self.assertEqual(len(rows), rows_before + 2)
		self.assertEqual([row.marks for row in rows[-2:]], [2, 3])
		appended = frappe.get_doc("LMS Question", rows[-2].question)
		self.assertEqual(appended.type, "Choices")
		self.assertEqual(appended.option_1, "A measure of workability")

	def test_a_mixed_paper_fails_the_quiz_s_own_validation(self):
		with self.assertRaises(frappe.ValidationError) as raised:
			import_paper_into_quiz(quiz=self.quiz.name, paper=MIXED_PAPER)

		# The quiz doctype words this rule; the endpoint must not wrap or replace it.
		self.assertIn("open ended", str(raised.exception))
		self.assertEqual(len(frappe.get_doc("LMS Quiz", self.quiz.name).questions), 2)

	# Gates
	# -----

	def test_a_learner_is_refused_on_both_endpoints(self):
		frappe.set_user(self.learner.name)
		self.addCleanup(frappe.set_user, "Administrator")

		with self.assertRaises(frappe.PermissionError):
			parse_question_paper_preview(paper=TWO_QUESTION_PAPER)
		with self.assertRaises(frappe.PermissionError):
			import_paper_into_quiz(quiz=self.quiz.name, paper=TWO_QUESTION_PAPER)

	def test_the_course_author_imports_without_a_moderator_role(self):
		frappe.set_user(self.author.name)
		self.addCleanup(frappe.set_user, "Administrator")

		result = import_paper_into_quiz(quiz=self.quiz.name, paper=TWO_QUESTION_PAPER)
		self.assertEqual(result["added"], 2)

	# Paper checks
	# ------------

	def test_an_oversized_paper_is_refused_on_both_endpoints(self):
		oversized = "x" * (MAX_PAPER_SOURCE_CHARS + 1)

		with self.assertRaises(frappe.ValidationError) as preview:
			parse_question_paper_preview(paper=oversized)
		self.assertIn("cap", str(preview.exception))

		with self.assertRaises(frappe.ValidationError) as import_error:
			import_paper_into_quiz(quiz=self.quiz.name, paper=oversized)
		self.assertIn("cap", str(import_error.exception))

	def test_a_malformed_paper_names_the_question(self):
		with self.assertRaises(frappe.ValidationError) as raised:
			parse_question_paper_preview(paper=MALFORMED_PAPER)
		self.assertIn("Q1", str(raised.exception))
