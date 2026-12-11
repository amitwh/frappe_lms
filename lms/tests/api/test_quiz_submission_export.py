# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""The quiz submission export: staff take the Quiz Submissions list away as a file,
a learner is refused even for their own rows."""

import csv
from io import BytesIO

import frappe
from frappe.utils import add_days, now_datetime
from openpyxl import load_workbook

from lms.lms.dashboard.quiz import export_quiz_submissions
from lms.lms.downloads import EXCEL_MARK
from lms.lms.test_helpers import BaseTestUtils


class TestQuizSubmissionExport(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6)
		cls.hash = hash
		cls.staff = cls._create_user(f"qse-staff-{hash}@example.com", "Stu", "Aft", ["Course Creator"]).name
		cls.learner = cls._create_user(f"qse-learn-{hash}@example.com", "Lea", "Rner", ["LMS Student"]).name
		cls._require_no_moderators(cls.staff, cls.learner)
		questions = cls._create_quiz_questions()
		cls.quiz = cls._create_quiz(questions, title=f"Export Quiz {hash}").name
		cls._set_authors("LMS Quiz", cls.quiz, [cls.staff])
		cls.empty_quiz = cls._create_quiz(questions, title=f"Empty Export Quiz {hash}").name
		cls._set_authors("LMS Quiz", cls.empty_quiz, [cls.staff])
		# A course scope with no submission under it: staff reach must come from the
		# course itself, there is no other member's row to be seen.
		cls.empty_course = cls._create_course(title=f"Empty Export Course {hash}", instructor=cls.staff).name

		# A pass and a fail: the pass answered two questions (one right, one wrong),
		# the fail one. The pass is the newer submission, so the list's default
		# newest-first order reads it before the fail.
		cls.passing = cls._submission(
			"pass",
			cls.learner,
			score=14,
			percentage=80,
			at=now_datetime(),
			results=[
				{
					"question_name": questions[0].name,
					"question_type": "Choices",
					"answer": "Option 1",
					"is_correct": 1,
					"marks": 7,
					"marks_out_of": 7,
				},
				{
					"question_name": questions[1].name,
					"question_type": "Choices",
					"answer": "Option 2",
					"is_correct": 0,
					"marks": 0,
					"marks_out_of": 5,
				},
			],
		)
		cls.failing = cls._submission(
			"fail",
			cls.learner,
			score=5,
			percentage=33,
			at=add_days(now_datetime(), -1),
			submission_reason="Left the quiz page",
			violation_count=2,
			results=[
				{
					"question_name": questions[0].name,
					"question_type": "Choices",
					"answer": "Option 2",
					"is_correct": 0,
					"marks": 0,
					"marks_out_of": 7,
				},
			],
		)

	@classmethod
	def _submission(
		cls, tag, member, *, score, percentage, at, results, submission_reason="", violation_count=0
	):
		"""The submission as stored, skipping the controller: the export reads stored
		rows, and seeding pins the pass/fail and the creation order the tests sort by."""
		name = f"qse-{tag}-{cls.hash}"
		doc = frappe.new_doc("LMS Quiz Submission")
		doc.update(
			{
				"name": name,
				"quiz": cls.quiz,
				"quiz_title": frappe.db.get_value("LMS Quiz", cls.quiz, "title"),
				"member": member,
				"member_name": frappe.db.get_value("User", member, "full_name"),
				"score": score,
				"score_out_of": 15,
				"percentage": percentage,
				"passing_percentage": 70,
				"submission_reason": submission_reason,
				"violation_count": violation_count,
			}
		)
		doc.creation = doc.modified = at
		doc.owner = doc.modified_by = "Administrator"
		doc.db_insert()
		for idx, fields in enumerate(results, start=1):
			result = frappe.new_doc("LMS Quiz Result")
			result.update(
				{
					"parent": name,
					"parenttype": "LMS Quiz Submission",
					"parentfield": "result",
					"idx": idx,
					**fields,
				}
			)
			result.db_insert()
		return name

	def tearDown(self):
		frappe.response.update(filename=None, filecontent=None, doctype=None, result=None, type=None)
		super().tearDown()

	def test_the_staff_export_holds_both_sheets_with_a_pass_and_a_fail(self):
		frappe.set_user(self.staff)
		export_quiz_submissions(quiz=self.quiz)
		self.assertEqual(frappe.response.type, "binary")
		self.assertEqual(bytes(frappe.response.filecontent)[:2], b"PK")
		self.assertTrue(frappe.response.filename.endswith("-submissions.xlsx"))

		book = load_workbook(BytesIO(frappe.response.filecontent), read_only=True, data_only=True)
		self.assertEqual(book.sheetnames, ["Summary", "Answers"])

		summary = list(book["Summary"].iter_rows(values_only=True))
		self.assertEqual(list(summary[0]), self._summary_header())
		rows = summary[1:]
		self.assertEqual({row[6] for row in rows}, {"Pass", "Fail"})
		# The moments read day first, with the time, the way the list shows them.
		for row in rows:
			self.assertRegex(str(row[9]), r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}$")

		answers = list(book["Answers"].iter_rows(values_only=True))
		self.assertEqual(list(answers[0]), self._answers_header())
		self.assertEqual(len(answers) - 1, 3)  # two questions of the pass, one of the fail
		self.assertEqual([row[5] for row in answers[1:]], ["Yes", "No", "No"])

	def test_the_csv_export_holds_the_summary_alone(self):
		frappe.set_user(self.staff)
		export_quiz_submissions(quiz=self.quiz, file_format="csv")
		self.assertEqual(frappe.response.type, "csv")
		lines = frappe.response.result[len(EXCEL_MARK) :].splitlines()
		rows = [next(csv.reader([line])) for line in lines]
		self.assertEqual(rows[0], self._summary_header())
		self.assertEqual([row[6] for row in rows[1:]], ["Pass", "Fail"])
		# A CSV is one sheet: the answers never ride along.
		self.assertNotIn("Answers", frappe.response.result)

	def test_a_learner_is_refused_even_for_their_own_rows(self):
		for user, params in (
			(self.learner, {"quiz": self.quiz}),
			(self.learner, {"member": self.learner}),
			(self.learner, {}),
			("Guest", {"quiz": self.quiz}),
		):
			with self.subTest(user=user, params=params), self.assertRaises(frappe.PermissionError):
				frappe.set_user(user)
				export_quiz_submissions(**params)
		# The staff member still gets through.
		frappe.set_user(self.staff)
		export_quiz_submissions(quiz=self.quiz, file_format="csv")
		self.assertEqual(frappe.response.type, "csv")

	def test_zero_matching_submissions_answer_the_headers_alone(self):
		frappe.set_user(self.staff)
		export_quiz_submissions(quiz=self.empty_quiz, file_format="csv")
		lines = frappe.response.result[len(EXCEL_MARK) :].splitlines()
		self.assertEqual(next(csv.reader([lines[0]])), self._summary_header())
		self.assertEqual(len(lines), 1)

		export_quiz_submissions(quiz=self.empty_quiz)
		book = load_workbook(BytesIO(frappe.response.filecontent), read_only=True, data_only=True)
		self.assertEqual(book.sheetnames, ["Summary", "Answers"])
		self.assertEqual(len(list(book["Summary"].iter_rows(values_only=True))), 1)
		self.assertEqual(len(list(book["Answers"].iter_rows(values_only=True))), 1)

	def test_a_learner_is_refused_for_the_empty_quiz(self):
		with self.assertRaises(frappe.PermissionError):
			frappe.set_user(self.learner)
			export_quiz_submissions(quiz=self.empty_quiz, file_format="csv")

	def test_a_course_author_exports_a_course_scope_with_no_submissions(self):
		frappe.set_user(self.staff)
		export_quiz_submissions(course=self.empty_course, file_format="csv")
		lines = frappe.response.result[len(EXCEL_MARK) :].splitlines()
		self.assertEqual(next(csv.reader([lines[0]])), self._summary_header())
		self.assertEqual(len(lines), 1)

		with self.assertRaises(frappe.PermissionError):
			frappe.set_user(self.learner)
			export_quiz_submissions(course=self.empty_course, file_format="csv")

	def test_an_off_allowlist_order_is_refused(self):
		frappe.set_user(self.staff)
		with self.assertRaises(frappe.ValidationError):
			export_quiz_submissions(quiz=self.quiz, order_by="member_email")
		with self.assertRaises(frappe.ValidationError):
			export_quiz_submissions(quiz=self.quiz, order="down")

	def test_the_sort_order_holds(self):
		frappe.set_user(self.staff)
		# The list's own default: newest first reads the pass before the fail.
		export_quiz_submissions(quiz=self.quiz, file_format="csv")
		rows = self._csv_rows()
		self.assertEqual([row[6] for row in rows[1:]], ["Pass", "Fail"])

		# The asked order replaces it: percentages ascending read the fail first.
		export_quiz_submissions(quiz=self.quiz, file_format="csv", order_by="percentage", order="asc")
		rows = self._csv_rows()
		self.assertEqual([row[6] for row in rows[1:]], ["Fail", "Pass"])

	def _csv_rows(self):
		lines = frappe.response.result[len(EXCEL_MARK) :].splitlines()
		return [next(csv.reader([line])) for line in lines]

	def _summary_header(self):
		return [
			"Member",
			"Member name",
			"Quiz title",
			"Score",
			"Score out of",
			"Percentage",
			"Result",
			"Submission reason",
			"Violations",
			"Created on",
		]

	def _answers_header(self):
		return [
			"Member",
			"Quiz title",
			"Question name",
			"Question type",
			"Answer",
			"Is correct",
			"Marks",
			"Marks out of",
		]
