import frappe

from lms.lms.prerequisites import has_completed, prerequisite_status
from lms.lms.test_helpers import BaseTestUtils


class TestPrerequisites(BaseTestUtils):
	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		self.learner = self._create_user(f"pre-{key}@example.com", "Asha", "Rao", ["LMS Student"]).name
		self.induction = self._create_course(f"Induction {key}")
		self.course = self._create_course(f"Working at height {key}")
		self.course.append("prerequisites", {"course": self.induction.name})
		self.course.save(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _enroll(self, course, user):
		frappe.set_user(user)
		try:
			return frappe.get_doc(
				{"doctype": "LMS Enrollment", "course": course, "member": self.learner}
			).insert()
		finally:
			frappe.set_user("Administrator")

	def test_a_learner_cannot_join_before_finishing_the_prerequisite(self):
		self.assertRaisesRegex(
			frappe.ValidationError, "Finish these courses first", self._enroll, self.course.name, self.learner
		)

	def test_finishing_it_opens_the_course(self):
		enrollment = self._enroll(self.induction.name, self.learner)
		frappe.db.set_value("LMS Enrollment", enrollment.name, "progress", 100)
		self.assertTrue(has_completed(self.induction.name, self.learner))
		self.assertTrue(prerequisite_status(self.course.name, self.learner)[0]["completed"])
		self.assertTrue(self._enroll(self.course.name, self.learner))

	def test_staff_may_add_a_learner_anyway(self):
		self.assertTrue(self._enroll(self.course.name, "Administrator"))

	def test_a_loop_is_refused(self):
		self.induction.append("prerequisites", {"course": self.course.name})
		self.assertRaisesRegex(frappe.ValidationError, "require the course itself", self.induction.save)

	def test_a_course_with_records_can_still_be_deleted(self):
		from lms.lms.course_versions import ensure_snapshot

		ensure_snapshot(self.induction.name, 1)
		frappe.delete_doc("LMS Course", self.induction.name, ignore_permissions=True)
		self.assertFalse(frappe.db.exists("LMS Course Prerequisite", {"course": self.induction.name}))
		# The record of what was taught stays.
		self.assertTrue(frappe.db.exists("LMS Course Version", {"course": self.induction.name}))
