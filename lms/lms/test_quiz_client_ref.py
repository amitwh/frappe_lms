import json

import frappe

from lms.lms.doctype.lms_quiz.lms_quiz import create_submission, submit_quiz
from lms.lms.test_helpers import BaseTestUtils


class TestQuizClientRef(BaseTestUtils):
	"""An attempt queued on a device and sent twice is one attempt."""

	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		question = frappe.get_doc(
			{
				"doctype": "LMS Question",
				"question": f"Slump {key}?",
				"type": "Choices",
				"option_1": "Yes",
				"is_correct_1": 1,
				"option_2": "No",
			}
		).insert(ignore_permissions=True)
		self.quiz = frappe.get_doc(
			{
				"doctype": "LMS Quiz",
				"title": f"Offline {key}",
				"passing_percentage": 0,
				"questions": [{"question": question.name, "marks": 1}],
			}
		).insert(ignore_permissions=True)
		self.results = json.dumps([{"question_name": question.name, "answer": ["Yes"]}])

	def _count(self):
		return frappe.db.count("LMS Quiz Submission", {"quiz": self.quiz.name})

	def test_the_same_attempt_is_recorded_once(self):
		first = submit_quiz(self.quiz.name, self.results, client_ref="device-attempt-1")
		again = submit_quiz(self.quiz.name, self.results, client_ref="device-attempt-1")
		self.assertEqual(first["submission"], again["submission"])
		self.assertEqual(self._count(), 1)
		submit_quiz(self.quiz.name, self.results, client_ref="device-attempt-2")
		self.assertEqual(self._count(), 2)

	def test_the_database_refuses_a_second_row_for_one_attempt(self):
		create_submission(self.quiz.name, [], 1, 0, client_ref="device-attempt-3")
		self.assertRaises(
			frappe.UniqueValidationError,
			create_submission,
			self.quiz.name,
			[],
			1,
			0,
			client_ref="device-attempt-3",
		)

	def test_attempts_without_an_id_do_not_collide(self):
		submit_quiz(self.quiz.name, self.results)
		submit_quiz(self.quiz.name, self.results)
		self.assertEqual(self._count(), 2)

	def test_a_silly_id_is_refused(self):
		self.assertRaises(frappe.ValidationError, submit_quiz, self.quiz.name, self.results, client_ref="x")
