# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Integration tests for the whitelisted authoring endpoints (bench/CI only).

Covers the endpoint contracts: lesson upsert from Markdown/HTML with permission
gates, and quiz creation from a question paper with per-type question fields,
marks on the quiz rows and paper-level validation errors.
"""

import json

import frappe

from lms.lms.api_authoring import create_quiz_from_paper, upsert_lesson_from_source
from lms.lms.test_helpers import BaseTestUtils

MARKDOWN_SOURCE = "\n".join(
	[
		"# Setting Out",
		"",
		"The instrument is levelled over the point.",
		"",
		"- centre the tripod",
		"- level the plate",
		"",
		"```python",
		"print('hi')",
		"```",
	]
)

# A Choices question with a single and a multiple correct answer plus a User
# Input one. Open Ended is covered separately: LMS Quiz refuses a quiz that
# mixes Open Ended with other types (see test_quiz_open_ended_paper).
QUIZ_PAPER = """# Quiz: Paper Basics
passing: 60

## Q1. What is Slump? (marks: 2, type: choices)
- [x] A measure of workability
- [ ] A measure of strength
> Explanation: Slump measures workability, not strength.

## Q2. Select concrete tests. (marks: 3, type: choices)
- [x] Slump cone
- [x] Cube test
- [ ] Weather report

## Q3. Name one curing method. (marks: 1, type: input)
ans: ponding
> Explanation: Curing keeps concrete moist for hydration.
"""

BAD_PAPER = """# Quiz: Atomic Paper

## Q1. Atomic one? (type: choices)
- [x] yes
- [ ] no

## Q2. Atomic broken? (type: choices)
- [ ] a
- [ ] b

## Q3. Atomic three? (type: choices)
- [x] ok
- [ ] no
"""


def _lesson_refs(chapter):
	return frappe.get_all("Lesson Reference", {"parent": chapter}, pluck="lesson", order_by="idx")


class TestUpsertLessonFromSource(BaseTestUtils):
	def setUp(self):
		super().setUp()
		self.author = self._create_user("author-a2@example.com", "Ada", "Author", ["Course Creator"])
		self.learner = self._create_user("learner-a2@example.com", "Lee", "Learner", ["LMS Student"])
		self._require_no_moderators(self.author.email, self.learner.email)
		self.course = self._create_course(title="Authoring Endpoints Course", instructor=self.author.email)
		self.chapter = self._create_chapter("Authoring Endpoints Chapter", self.course.name)

	def test_upsert_creates_lesson_with_blocks(self):
		frappe.set_user(self.author.email)
		lesson = upsert_lesson_from_source(
			chapter=self.chapter.name,
			title="Setting Out Basics",
			source_format="markdown",
			source=MARKDOWN_SOURCE,
		)

		doc = json.loads(frappe.db.get_value("Course Lesson", lesson, "content"))
		self.assertEqual(doc["version"], "2.29.0")
		self.assertIsInstance(doc["time"], int)
		self.assertEqual([b["type"] for b in doc["blocks"]], ["header", "paragraph", "list", "codeBox"])

		expected_data_keys = [
			{"text", "level"},
			{"text"},
			{"style", "items"},
			{"code", "language"},
		]
		for block, data_keys in zip(doc["blocks"], expected_data_keys, strict=True):
			self.assertEqual(set(block), {"type", "data"})
			self.assertEqual(set(block["data"]), data_keys)
		self.assertEqual(doc["blocks"][0]["data"], {"text": "Setting Out", "level": 2})
		self.assertEqual(doc["blocks"][1]["data"], {"text": "The instrument is levelled over the point."})
		self.assertEqual(
			[item["content"] for item in doc["blocks"][2]["data"]["items"]],
			["centre the tripod", "level the plate"],
		)
		self.assertEqual(doc["blocks"][3]["data"], {"code": "print('hi')", "language": "python"})

		self.assertIn(lesson, _lesson_refs(self.chapter.name))

	def test_upsert_updates_existing_lesson(self):
		frappe.set_user(self.author.email)
		lesson = upsert_lesson_from_source(
			chapter=self.chapter.name,
			title="Draft Lesson",
			source_format="markdown",
			source="# Draft\n\nFirst draft.",
		)
		refs_before = _lesson_refs(self.chapter.name)

		updated = upsert_lesson_from_source(
			chapter=self.chapter.name,
			title="Draft Lesson",
			source_format="html",
			source="<h2>Revised</h2><p>New text.</p>",
			lesson=lesson,
		)

		self.assertEqual(updated, lesson)
		doc = json.loads(frappe.db.get_value("Course Lesson", lesson, "content"))
		self.assertEqual([b["type"] for b in doc["blocks"]], ["header", "paragraph"])
		self.assertEqual(doc["blocks"][0]["data"], {"text": "Revised", "level": 2})
		self.assertEqual(doc["blocks"][1]["data"], {"text": "New text."})
		self.assertEqual(_lesson_refs(self.chapter.name), refs_before)

	def test_upsert_rejects_learner(self):
		frappe.set_user(self.learner.email)
		with self.assertRaises(frappe.PermissionError):
			upsert_lesson_from_source(
				chapter=self.chapter.name,
				title="Learner Lesson",
				source_format="markdown",
				source="# No",
			)
		self.assertFalse(
			frappe.db.exists("Course Lesson", {"chapter": self.chapter.name, "title": "Learner Lesson"})
		)

	def test_upsert_rejects_bad_source_format(self):
		frappe.set_user(self.author.email)
		with self.assertRaises(frappe.ValidationError):
			upsert_lesson_from_source(
				chapter=self.chapter.name,
				title="RST Lesson",
				source_format="rst",
				source=".. reStructuredText",
			)

	def test_upsert_surfaces_converter_validation_errors(self):
		# An 11-column table makes the markdown converter raise ValueError; the
		# endpoint must answer with the same ValidationError a bad question
		# paper gets, not an unhandled 500.
		header = "| " + " | ".join(f"col {i}" for i in range(11)) + " |"
		delimiter = "|" + "---|" * 11
		row = "| " + " | ".join("x" for _ in range(11)) + " |"

		frappe.set_user(self.author.email)
		with self.assertRaises(frappe.ValidationError) as raised:
			upsert_lesson_from_source(
				chapter=self.chapter.name,
				title="Too Wide Lesson",
				source_format="markdown",
				source=f"# Wide\n\n{header}\n{delimiter}\n{row}\n",
			)
		self.assertIn("at most 10 columns", str(raised.exception))
		self.assertFalse(
			frappe.db.exists("Course Lesson", {"chapter": self.chapter.name, "title": "Too Wide Lesson"})
		)


class TestCreateQuizFromPaper(BaseTestUtils):
	def setUp(self):
		super().setUp()
		self.author = self._create_user("author-a2@example.com", "Ada", "Author", ["Course Creator"])
		self.learner = self._create_user("learner-a2@example.com", "Lee", "Learner", ["LMS Student"])
		self.moderator = self._create_user("moderator-a2@example.com", "Mona", "Moderator", ["Moderator"])
		self._require_no_moderators(self.author.email, self.learner.email)
		self.course = self._create_course(title="Authoring Quiz Course", instructor=self.author.email)

	def test_quiz_from_paper_creates_questions_and_quiz(self):
		frappe.set_user(self.moderator.email)
		quiz_name = create_quiz_from_paper(paper=QUIZ_PAPER)

		quiz = frappe.get_doc("LMS Quiz", quiz_name)
		self.assertEqual(quiz.title, "Paper Basics")
		self.assertEqual(quiz.passing_percentage, 60)
		self.assertEqual(quiz.total_marks, 6)
		self.assertEqual([row.marks for row in quiz.questions], [2, 3, 1])
		self.assertEqual(quiz.max_attempts, 1)
		self.assertEqual(quiz.shuffle_questions, 0)
		self.assertFalse(quiz.course)

		first, second, third = (frappe.get_doc("LMS Question", row.question) for row in quiz.questions)

		self.assertEqual(first.type, "Choices")
		self.assertEqual(first.question, "<p>What is Slump?</p>")
		self.assertEqual(first.option_1, "A measure of workability")
		self.assertEqual(first.is_correct_1, 1)
		self.assertEqual(first.option_2, "A measure of strength")
		self.assertEqual(first.is_correct_2, 0)
		self.assertEqual(first.multiple, 0)
		# The paper's marks live on the quiz's question row; the question
		# itself keeps the doctype's default.
		self.assertEqual(first.get("marks"), 1)
		self.assertEqual(first.explanation_1, "Slump measures workability, not strength.")

		self.assertEqual(second.type, "Choices")
		self.assertEqual(second.multiple, 1)
		self.assertEqual(
			[second.is_correct_1, second.is_correct_2, second.is_correct_3],
			[1, 1, 0],
		)
		self.assertFalse(second.get("explanation_1"))

		self.assertEqual(third.type, "User Input")
		self.assertEqual(third.possibility_1, "ponding")
		self.assertFalse(third.get("option_1"))
		self.assertEqual(third.explanation_1, "Curing keeps concrete moist for hydration.")

	def test_quiz_from_paper_links_course_and_gates(self):
		frappe.set_user(self.author.email)
		scoped = create_quiz_from_paper(paper=QUIZ_PAPER, course=self.course.name)
		self.assertEqual(frappe.db.get_value("LMS Quiz", scoped, "course"), self.course.name)

		frappe.set_user(self.learner.email)
		with self.assertRaises(frappe.PermissionError):
			create_quiz_from_paper(paper=QUIZ_PAPER)

		frappe.set_user(self.moderator.email)
		standalone = create_quiz_from_paper(paper=QUIZ_PAPER)
		self.assertFalse(frappe.db.get_value("LMS Quiz", standalone, "course"))

	def test_quiz_atomic_on_bad_paper(self):
		frappe.set_user(self.moderator.email)
		with self.assertRaises(frappe.ValidationError) as raised:
			create_quiz_from_paper(paper=BAD_PAPER)
		self.assertIn("Q2", str(raised.exception))
		# The paper is rejected at parse time, before any question is inserted.
		# True mid-request rollback is not provable inside one test transaction;
		# atomicity rests on frappe request semantics.
		self.assertFalse(frappe.db.exists("LMS Question", {"question": ["like", "%Atomic one?%"]}))

	def test_quiz_requires_title(self):
		frappe.set_user(self.moderator.email)
		untitled = "## Q1. No title? (type: choices)\n- [x] yes\n- [ ] no\n"
		with self.assertRaises(frappe.ValidationError):
			create_quiz_from_paper(paper=untitled)

	def test_quiz_open_ended_paper(self):
		frappe.set_user(self.moderator.email)
		quiz_name = create_quiz_from_paper(
			paper="# Quiz: Open Only\n\n## Q1. Discuss curing. (type: open)\n> Explanation: Graded manually.\n"
		)
		quiz = frappe.get_doc("LMS Quiz", quiz_name)
		self.assertEqual(quiz.passing_percentage, 0)
		question = frappe.get_doc("LMS Question", quiz.questions[0].question)
		self.assertEqual(question.type, "Open Ended")
		self.assertEqual(question.question, "<p>Discuss curing.</p>")
		self.assertEqual(question.explanation_1, "Graded manually.")

		# LMS Quiz refuses to mix Open Ended with other types, so a mixed paper
		# fails the quiz save even though every question parsed cleanly.
		mixed = (
			"# Quiz: Mixed Paper\n\n"
			"## Q1. Pick. (type: choices)\n- [x] a\n- [ ] b\n\n"
			"## Q2. Discuss. (type: open)\n"
		)
		with self.assertRaises(frappe.ValidationError):
			create_quiz_from_paper(paper=mixed)
