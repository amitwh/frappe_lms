import frappe

from lms.lms.skills import (
	can_assess_someone,
	get_assessment,
	record_signoff,
	set_skill_tasks,
	signoffs_of,
)
from lms.lms.test_helpers import BaseTestUtils


class TestSkills(BaseTestUtils):
	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		self.learner = self._create_user(f"sk-{key}@example.com", "Kiran", "Nair", ["LMS Student"]).name
		self.other = self._create_user(f"sk2-{key}@example.com", "Lata", "Iyer", ["LMS Student"]).name
		self.course = self._create_course(f"Slump test {key}").name
		frappe.get_doc({"doctype": "LMS Enrollment", "course": self.course, "member": self.learner}).insert(
			ignore_permissions=True
		)
		self.first, self.second = (
			row["name"] for row in set_skill_tasks(self.course, ["Fill in three layers", "Rod 25 times"])
		)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_every_task_is_needed_to_be_competent(self):
		self.assertEqual(
			record_signoff(self.course, self.learner, [self.first])["result"], "Not yet competent"
		)
		self.assertEqual(
			record_signoff(self.course, self.learner, [self.first, self.second])["result"], "Competent"
		)
		history = signoffs_of(self.learner)
		self.assertEqual(len(history), 2)
		self.assertEqual([task["done"] for task in history[0]["tasks"]], [True, True])

	def test_nobody_signs_for_themselves_or_without_standing(self):
		frappe.set_user(self.learner)
		self.assertRaises(frappe.PermissionError, record_signoff, self.course, self.learner, [])
		frappe.set_user(self.other)
		self.assertRaises(frappe.PermissionError, record_signoff, self.course, self.learner, [])
		self.assertRaises(frappe.PermissionError, get_assessment, self.course)

	def test_a_plain_learner_is_not_offered_the_assessment_page(self):
		# Every signed-in course page asks this, so it must answer and not raise.
		frappe.set_user(self.learner)
		self.assertFalse(can_assess_someone(self.course))

	def test_evidence_must_be_the_assessors_own_private_photo(self):
		self.assertRaises(
			frappe.ValidationError,
			record_signoff,
			self.course,
			self.learner,
			[self.first],
			None,
			"/private/files/not-mine.jpg",
		)
