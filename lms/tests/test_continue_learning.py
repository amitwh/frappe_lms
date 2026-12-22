# Copyright (c) 2026, FOSS United and Contributors
# See license.txt

from contextlib import contextmanager

import frappe
from frappe.utils import add_to_date, now_datetime

from lms.lms.api import get_continue_learning
from lms.lms.test_helpers import BaseTestUtils


class TestContinueLearning(BaseTestUtils):
	"""The Home feed of the session user's in-progress published courses."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The worktree's field reaches the test site's schema only via reload_doctype;
		# bench migrate cannot see this worktree.
		frappe.reload_doctype("LMS Course")
		cls.student = cls._create_user("continue-student@example.com", "Continue", "Student", ["LMS Student"])
		cls.author = cls._create_user("continue-author@example.com", "Continue", "Author", ["Course Creator"])

	def setUp(self):
		super().setUp()
		frappe.set_user(self.student.email)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	@contextmanager
	def _admin(self):
		user = frappe.session.user
		frappe.set_user("Administrator")
		try:
			yield
		finally:
			frappe.set_user(user)

	def _make_course(self, title, lessons_per_chapter=1):
		"""A published course with one wired chapter, as the course editor saves one."""
		with self._admin():
			course = self._create_course(title=title, instructor=self.author.email)
			chapter = self._create_chapter(f"{title} Chapter 1", course.name)
			self._create_chapter_reference(course.name, chapter.name, idx=1)
			lessons = [
				self._create_lesson(f"{title} Lesson 1.{n}", chapter.name, course.name)
				for n in range(1, lessons_per_chapter + 1)
			]
			chapter_doc = frappe.get_doc("Course Chapter", chapter.name)
			for lesson in lessons:
				chapter_doc.append("lessons", {"lesson": lesson.name})
			chapter_doc.save()
		return course

	def _enroll(self, course_name, progress=0, current_lesson=None, minutes_ago=None):
		"""Enroll the student and stamp progress, pointer and recency onto the membership."""
		values = {}
		if progress:
			values["progress"] = progress
		if current_lesson:
			values["current_lesson"] = current_lesson
		# The stamp rides set_value's modified parameter: a "modified" key in the dict
		# is overwritten by the now() the helper applies anyway.
		stamp = add_to_date(now_datetime(), minutes=-minutes_ago) if minutes_ago is not None else None
		with self._admin():
			enrollment = self._create_enrollment(self.student.email, course_name)
			frappe.db.set_value("LMS Enrollment", enrollment.name, values, modified=stamp)
		return enrollment

	def _complete_lesson(self, course_name, lesson_name):
		"""Mark a lesson complete for the student, as save_progress would."""
		with self._admin():
			progress = self._create_progress(self.student.email, course_name, lesson_name)
			frappe.db.set_value("LMS Course Progress", progress.name, "status", "Complete")

	def test_returns_in_progress_enrollments_newest_first(self):
		oldest = self._make_course("Continue Oldest")
		middle = self._make_course("Continue Middle")
		newest = self._make_course("Continue Newest")
		self._enroll(oldest.name, minutes_ago=90)
		self._enroll(middle.name, minutes_ago=45)
		self._enroll(newest.name, minutes_ago=5)

		rows = get_continue_learning()

		self.assertEqual([row["course"] for row in rows], [newest.name, middle.name, oldest.name])
		for row, course in zip(rows, (newest, middle, oldest), strict=True):
			self.assertEqual(set(row), {"course", "title", "course_image", "progress", "current_lesson"})
			self.assertEqual(row["title"], course.title)
			self.assertIsNone(row["course_image"])
			self.assertEqual(row["progress"], 0)
		# A fresh enrollment has no lesson pointer, so the row hands routing to the
		# course page: the key is present and null.
		self.assertIsNone(rows[0]["current_lesson"])

	def test_excludes_completed_courses(self):
		completed = self._make_course("Continue Completed")
		active = self._make_course("Continue Active")
		self._enroll(completed.name, progress=100, minutes_ago=5)
		self._enroll(active.name, progress=40, minutes_ago=10)

		rows = get_continue_learning()

		self.assertEqual([row["course"] for row in rows], [active.name])
		self.assertEqual(rows[0]["progress"], 40)

	def test_excludes_unpublished_courses(self):
		hidden = self._make_course("Continue Hidden")
		visible = self._make_course("Continue Visible")
		self._enroll(hidden.name, minutes_ago=1)
		self._enroll(visible.name, minutes_ago=10)
		with self._admin():
			frappe.db.set_value("LMS Course", hidden.name, "published", 0)

		rows = get_continue_learning()

		self.assertEqual([row["course"] for row in rows], [visible.name])

	def test_gates_current_lesson_to_unlocked_lessons(self):
		from lms.lms.utils import get_ordered_lesson_rows

		course = self._make_course("Continue Gated", lessons_per_chapter=3)
		ordered = [row.name for row in get_ordered_lesson_rows(course.name)]
		self._enroll(course.name, current_lesson=ordered[2], minutes_ago=1)

		# With no gate the pointer passes through as the "chapter-lesson" index.
		rows = get_continue_learning()
		self.assertEqual([row["course"] for row in rows], [course.name])
		self.assertEqual(rows[0]["current_lesson"], "1-3")

		# The gate is on and the first lesson is done, so the parked-at lesson is
		# locked and the feed must hand back the next open lesson instead.
		with self._admin():
			frappe.db.set_value("LMS Course", course.name, "enforce_lesson_completion", 1)
		self._complete_lesson(course.name, ordered[0])

		rows = get_continue_learning()
		self.assertEqual(rows[0]["current_lesson"], "1-2")

	def test_caps_at_four_entries(self):
		names = []
		for n in range(5):
			course = self._make_course(f"Continue Cap {n}")
			names.append(course.name)
			self._enroll(course.name, minutes_ago=n + 1)

		rows = get_continue_learning()

		self.assertEqual([row["course"] for row in rows], names[:4])
