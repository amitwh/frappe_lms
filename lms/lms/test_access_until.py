# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Access-window tests for LMS Enrollment.access_until (Task C1).

Frappe-bound: run on CI with ``bench --site <site> run-tests --app lms``.
Semantics pinned by the brief: NULL access_until means lifetime; ``now >=
access_until`` closes the window; an expired member reads exactly like a
non-member at every lesson-content gate while progress rows and certificate
links stay intact.
"""

from datetime import timedelta

import frappe
from frappe.utils import add_days, now_datetime

from lms.lms.permissions import (
	_enrolled_in,
	can_access_course,
	can_access_lesson,
	enrollment_is_current,
)
from lms.lms.test_helpers import BaseTestUtils
from lms.lms.utils import get_membership


class TestEnrollmentIsCurrent(BaseTestUtils):
	def test_boundary_instant_closes_the_window(self):
		until = now_datetime().replace(microsecond=0)
		row = {"name": "ENR-BOUNDARY", "access_until": until}

		self.assertFalse(enrollment_is_current(row, now=until))
		self.assertTrue(enrollment_is_current(row, now=until - timedelta(seconds=1)))

	def test_null_access_until_is_lifetime(self):
		self.assertTrue(enrollment_is_current({"name": "ENR-LIFETIME", "access_until": None}))
		self.assertTrue(enrollment_is_current({"name": "ENR-EMPTY", "access_until": ""}))

	def test_string_access_until_is_parsed_like_a_datetime(self):
		until = now_datetime().replace(microsecond=0)
		row = {"name": "ENR-STRING", "access_until": until.strftime("%Y-%m-%d %H:%M:%S")}

		self.assertTrue(enrollment_is_current(row, now=until - timedelta(seconds=1)))
		self.assertFalse(enrollment_is_current(row, now=until))

	def test_unparseable_window_fails_closed(self):
		self.assertFalse(enrollment_is_current({"name": "ENR-BAD", "access_until": "not a datetime"}))

	def test_missing_row_is_not_current(self):
		self.assertFalse(enrollment_is_current(None))
		self.assertFalse(enrollment_is_current(""))


class TestAccessUntilLessonGate(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.member = cls._create_user("au.member@example.com", "Mimi", "Member", ["LMS Student"])
		cls.instructor = cls._create_user(
			"au.instructor@example.com", "Ines", "Instructor", ["Course Creator"]
		)
		cls.course = cls._create_course("Access Until Course", instructor=cls.instructor.email)
		cls.chapter = cls._create_chapter("Access Until Chapter", cls.course.name)
		cls.lesson = cls._create_lesson("Access Until Lesson", cls.chapter.name, cls.course.name).name

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _enroll(self, access_until=None):
		enrollment = self._create_enrollment(self.member.name, self.course.name)
		if access_until is not None:
			frappe.db.set_value("LMS Enrollment", enrollment.name, "access_until", access_until)
		return enrollment

	def test_expired_member_is_denied_lesson_content(self):
		self._enroll(add_days(now_datetime(), -1))

		self.assertFalse(can_access_lesson(self.lesson, user=self.member.name))

	def test_active_member_passes_the_lesson_gate(self):
		self._enroll(add_days(now_datetime(), 1))

		self.assertTrue(can_access_lesson(self.lesson, user=self.member.name))

	def test_stale_window_on_a_live_enrollment_row_still_denies(self):
		# The row exists and get_membership returns it; only the window is stale.
		# The gate must consult the window, not the row's mere existence.
		enrollment = self._enroll(add_days(now_datetime(), -1))

		membership = get_membership(self.course.name, self.member.name)
		self.assertEqual(membership.name, enrollment.name)
		self.assertFalse(enrollment_is_current(membership.name))
		self.assertFalse(can_access_lesson(self.lesson, user=self.member.name))

	def test_enrollment_name_is_resolved_by_enrollment_is_current(self):
		enrollment = self._enroll(add_days(now_datetime(), 1))

		self.assertTrue(enrollment_is_current(enrollment.name))

	def test_expired_member_reads_as_not_enrolled_on_the_course_gate(self):
		frappe.db.set_value("LMS Course", self.course.name, "published", 0)
		try:
			self._enroll(add_days(now_datetime(), 1))
			self.assertTrue(can_access_course(self.course.name, user=self.member.name))

			frappe.db.set_value(
				"LMS Enrollment",
				{"course": self.course.name, "member": self.member.name},
				"access_until",
				add_days(now_datetime(), -1),
			)
			self.assertFalse(can_access_course(self.course.name, user=self.member.name))
		finally:
			frappe.db.set_value("LMS Course", self.course.name, "published", 1)

	def test_expired_enrollment_drops_out_of_enrolled_in(self):
		expired = self._create_course("Access Until Expired Course", instructor=self.instructor.email)
		active = self._create_course("Access Until Active Course", instructor=self.instructor.email)
		self._create_enrollment(self.member.name, expired.name)
		self._create_enrollment(self.member.name, active.name)
		frappe.db.set_value(
			"LMS Enrollment",
			{"course": expired.name, "member": self.member.name},
			"access_until",
			add_days(now_datetime(), -1),
		)

		self.assertEqual(_enrolled_in({expired.name, active.name}, self.member.name), {active.name})

	def test_progress_rows_and_progress_field_survive_expiry(self):
		enrollment = self._enroll(add_days(now_datetime(), -1))
		progress = self._create_progress(self.member.name, self.course.name, self.lesson)
		frappe.db.set_value("LMS Enrollment", enrollment.name, "progress", 50)
		# The pointer is the learner's place in the course, and the two routes
		# that write progress are the two that move it. A progress row written
		# straight to the table is not one of them, so the pointer is set here
		# as the app would have left it.
		frappe.db.set_value("LMS Enrollment", enrollment.name, "current_lesson", progress.lesson)

		# Expiry denies lesson content but touches nothing the learner earned.
		self.assertFalse(can_access_lesson(self.lesson, user=self.member.name))
		self.assertTrue(
			frappe.db.exists(
				"LMS Course Progress",
				{"member": self.member.name, "course": self.course.name, "lesson": self.lesson},
			)
		)
		stored_enrollment = frappe.db.get_value(
			"LMS Enrollment", enrollment.name, ["name", "progress", "current_lesson"], as_dict=True
		)
		self.assertEqual(stored_enrollment.progress, 50)
		self.assertEqual(stored_enrollment.current_lesson, progress.lesson)
