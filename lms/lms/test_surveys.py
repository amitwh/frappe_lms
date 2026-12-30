import frappe

from lms.lms.surveys import get_survey, get_survey_results, set_survey_questions, submit_survey
from lms.lms.test_helpers import BaseTestUtils


class TestSurveys(BaseTestUtils):
	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		self.learner = self._create_user(f"sv-{key}@example.com", "Sana", "Ali", ["LMS Student"]).name
		self.course = self._create_course(f"Survey {key}").name
		self.enrollment = frappe.get_doc(
			{"doctype": "LMS Enrollment", "course": self.course, "member": self.learner}
		).insert(ignore_permissions=True)
		self.rating, self.text = (
			row["name"]
			for row in set_survey_questions(
				self.course,
				[{"question": "How useful?", "kind": "Rating"}, {"question": "Comments", "kind": "Text"}],
			)
		)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _finish(self):
		frappe.db.set_value("LMS Enrollment", self.enrollment.name, "progress", 100)

	def test_it_opens_only_after_the_course_is_finished(self):
		frappe.set_user(self.learner)
		self.assertFalse(get_survey(self.course)["can_answer"])
		self.assertRaises(frappe.PermissionError, submit_survey, self.course, {self.rating: 4})

	def test_one_answer_each_counted_without_names(self):
		self._finish()
		frappe.set_user(self.learner)
		submit_survey(self.course, {self.rating: 4, self.text: " Good ", "junk": 1})
		self.assertFalse(get_survey(self.course)["can_answer"])
		self.assertRaises(frappe.ValidationError, submit_survey, self.course, {self.rating: 5})

		frappe.set_user("Administrator")
		results = get_survey_results(self.course)
		self.assertEqual(results["responses"], 1)
		self.assertEqual(results["questions"][0]["average"], 4.0)
		self.assertEqual(results["questions"][1]["comments"], ["Good"])
		self.assertNotIn(self.learner, frappe.as_json(results))

	def test_editing_a_question_keeps_its_answers(self):
		self._finish()
		frappe.set_user(self.learner)
		submit_survey(self.course, {self.rating: 2})
		frappe.set_user("Administrator")
		set_survey_questions(self.course, [{"name": self.rating, "question": "Useful?", "kind": "Rating"}])
		self.assertEqual(get_survey_results(self.course)["questions"][0]["average"], 2.0)

	def test_a_learner_cannot_change_or_read_it(self):
		frappe.set_user(self.learner)
		self.assertRaises(frappe.PermissionError, set_survey_questions, self.course, [])
		self.assertRaises(frappe.PermissionError, get_survey_results, self.course)
