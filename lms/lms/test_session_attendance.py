# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt


import frappe
from frappe.utils import add_days, nowdate

from lms.lms.session_attendance import (
	get_my_attendance,
	get_session_attendance,
	mark_session_attendance,
)
from lms.lms.test_helpers import BaseTestUtils


class TestSessionAttendance(BaseTestUtils):
	def setUp(self):
		super().setUp()
		hash = frappe.generate_hash(length=8).lower()
		self.instructor = self._create_user(
			f"att-instructor-{hash}@example.com", "Att", "Instructor", ["Moderator"]
		).name
		self.learner = self._create_user(
			f"att-learner-{hash}@example.com", "Att", "Learner", ["LMS Student"]
		).name
		self.outsider = self._create_user(
			f"att-outsider-{hash}@example.com", "Att", "Outsider", ["LMS Student"]
		).name
		self.course = self._create_course(f"Attendance Course {hash}", instructor=self.instructor).name
		self._create_enrollment(self.learner, self.course)

		course = frappe.get_doc("LMS Course", self.course)
		course.append(
			"sessions",
			{
				"session_date": add_days(nowdate(), 1),
				"start_time": "09:30:00",
				"end_time": "11:00:00",
				"title": "Formwork basics",
				"mode": "Online",
			},
		)
		course.save(ignore_permissions=True)
		self.session = frappe.get_doc("LMS Course", self.course).sessions[0]
		self.session_id = self.session.session_id

	def _as(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def test_a_session_gets_a_stable_id(self):
		self.assertTrue(self.session_id)
		self.assertEqual(frappe.get_doc("LMS Course", self.course).sessions[0].session_id, self.session_id)

	def test_staff_reads_the_enrolled_learners(self):
		self._as(self.instructor)
		result = get_session_attendance(self.course, self.session_id)
		self.assertEqual(result["session"]["session_id"], self.session_id)
		self.assertEqual([row["member"] for row in result["rows"]], [self.learner])
		self.assertEqual(result["rows"][0]["status"], "")

	def test_a_learner_cannot_read_or_mark(self):
		self._as(self.learner)
		with self.assertRaises(frappe.PermissionError):
			get_session_attendance(self.course, self.session_id)
		with self.assertRaises(frappe.PermissionError):
			mark_session_attendance(
				self.course, self.session_id, [{"member": self.learner, "status": "Present"}]
			)

	def test_marking_saves_and_updates_one_row(self):
		self._as(self.instructor)
		result = mark_session_attendance(
			self.course, self.session_id, [{"member": self.learner, "status": "Present"}]
		)
		self.assertEqual(result["saved"], 1)
		mark_session_attendance(self.course, self.session_id, [{"member": self.learner, "status": "Late"}])

		rows = frappe.get_all(
			"LMS Session Attendance",
			filters={"course": self.course, "session_id": self.session_id},
			fields=["member", "status", "marked_by", "session_title"],
		)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].status, "Late")
		self.assertEqual(rows[0].marked_by, self.instructor)
		self.assertEqual(rows[0].session_title, "Formwork basics")

	def test_a_status_outside_the_list_is_refused(self):
		self._as(self.instructor)
		with self.assertRaises(frappe.ValidationError):
			mark_session_attendance(
				self.course, self.session_id, [{"member": self.learner, "status": "Maybe"}]
			)

	def test_someone_not_enrolled_cannot_be_marked(self):
		self._as(self.instructor)
		with self.assertRaises(frappe.ValidationError):
			mark_session_attendance(
				self.course, self.session_id, [{"member": self.outsider, "status": "Present"}]
			)

	def test_a_learner_reads_their_own_attendance(self):
		self._as(self.instructor)
		mark_session_attendance(self.course, self.session_id, [{"member": self.learner, "status": "Present"}])
		self._as(self.learner)
		rows = get_my_attendance(self.course)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0]["status"], "Present")
		self.assertEqual(rows[0]["session_title"], "Formwork basics")
