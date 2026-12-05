# Copyright (c) 2026, FOSS United and Contributors
# See license.txt

"""The release schedule: a lesson that opens at a time the author chooses.

The sequential gate (lms/tests/test_lesson_locking.py) locks a lesson behind the
one before it. This is the other half: a lesson that stays shut until its
`release_at` arrives, whether or not the course sequences at all.
"""

import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import frappe

from lms.lms.permissions import (
	asset_is_released,
	enforces_lesson_completion,
	get_locked_lessons,
	is_lesson_released,
)
from lms.lms.test_helpers import BaseTestUtils

# A fixed "now" so a lesson can be sat exactly on its release boundary.
NOW = datetime(2026, 6, 1, 10, 0, 0)


class TestLessonRelease(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The worktree's field reaches the test site's schema only via reload_doctype;
		# bench migrate cannot see this worktree.
		frappe.reload_doctype("Course Lesson")

		cls.student = cls._create_user("release-student@example.com", "Release", "Student", ["LMS Student"])
		cls.author = cls._create_user("release-author@example.com", "Release", "Author", ["Course Creator"])
		cls.moderator = cls._create_user(
			"release-moderator@example.com", "Release", "Moderator", ["Moderator"]
		)
		# A Moderator would pass on the bypass and prove nothing about the author.
		cls._require_no_moderators(cls.author.email, cls.student.email)

		cls.course = cls._create_course(title="Release Course", instructor=cls.author.email)
		cls.chapter = cls._create_chapter("Release Chapter", cls.course.name)
		cls._create_chapter_reference(cls.course.name, cls.chapter.name, idx=1)

		cls.lessons = []
		for idx in range(1, 4):
			lesson = cls._create_lesson(f"Release Lesson {idx}", cls.chapter.name, cls.course.name)
			cls.lessons.append(lesson)

		chapter_doc = frappe.get_doc("Course Chapter", cls.chapter.name)
		for lesson in cls.lessons:
			chapter_doc.append("lessons", {"lesson": lesson.name})
		chapter_doc.save()

		cls._create_enrollment(cls.student.email, cls.course.name)

	def setUp(self):
		super().setUp()
		frappe.set_user(self.student.email)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _set_release(self, lesson, release_at):
		"""Give a lesson the moment it opens for."""
		frappe.db.set_value("Course Lesson", lesson.name, "release_at", release_at)

	def _enable_sequence(self):
		frappe.db.set_value("LMS Course", self.course.name, "enforce_lesson_completion", 1)

	def _outlines(self, progress=True):
		from lms.lms.utils import get_course_outline

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			outline = get_course_outline(self.course.name, progress=progress)
		return [lesson for chapter in outline for lesson in chapter.lessons]


class TestReleaseScheduleGate(TestLessonRelease):
	def test_a_lesson_with_no_release_at_is_never_held_back(self):
		self.assertEqual(get_locked_lessons(self.course.name), set())

	def test_a_dripped_lesson_is_closed_before_its_release(self):
		self._set_release(self.lessons[1], NOW + timedelta(hours=1))

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertEqual(get_locked_lessons(self.course.name), {self.lessons[1].name})

	def test_a_dripped_lesson_opens_at_its_release(self):
		self._set_release(self.lessons[1], NOW)

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertEqual(get_locked_lessons(self.course.name), set())

	def test_a_dripped_lesson_stays_open_after_its_release(self):
		self._set_release(self.lessons[1], NOW - timedelta(hours=1))

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertEqual(get_locked_lessons(self.course.name), set())

	def test_the_schedule_applies_without_the_sequential_gate(self):
		# The course never sequences: the release schedule is a rule of its own.
		self.assertFalse(enforces_lesson_completion(self.course.name))
		self._set_release(self.lessons[1], NOW + timedelta(hours=1))

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertEqual(get_locked_lessons(self.course.name), {self.lessons[1].name})

	def test_the_course_author_opens_a_lesson_before_its_release(self):
		self._set_release(self.lessons[1], NOW + timedelta(hours=1))
		frappe.set_user(self.author.email)

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertEqual(get_locked_lessons(self.course.name), set())

	def test_a_moderator_opens_a_lesson_before_its_release(self):
		self._set_release(self.lessons[1], NOW + timedelta(hours=1))
		frappe.set_user(self.moderator.email)

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertEqual(get_locked_lessons(self.course.name), set())

	def test_the_site_administrator_opens_a_lesson_before_its_release(self):
		self._set_release(self.lessons[1], NOW + timedelta(hours=1))
		frappe.set_user("Administrator")

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertEqual(get_locked_lessons(self.course.name), set())

	def test_the_lesson_body_is_not_served_before_the_release(self):
		from lms.lms.permissions import can_access_lesson
		from lms.lms.utils import get_lesson

		self._set_release(self.lessons[1], NOW + timedelta(hours=1))

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertFalse(can_access_lesson(self.lessons[1].name))
			payload = get_lesson(self.course.name, 1, 2)

		self.assertEqual(payload.get("locked"), 1)
		self.assertNotIn("content", payload)
		self.assertNotIn("body", payload)

	def test_the_lesson_body_is_served_once_it_has_opened(self):
		from lms.lms.permissions import can_access_lesson
		from lms.lms.utils import get_lesson

		self._set_release(self.lessons[1], NOW - timedelta(hours=1))

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertTrue(can_access_lesson(self.lessons[1].name))
			payload = get_lesson(self.course.name, 1, 2)

		self.assertFalse(payload.get("locked"))
		self.assertEqual(payload.get("title"), "Release Lesson 2")

	def test_a_dripped_lesson_cannot_be_marked_complete(self):
		# Completing it early would open the lessons the schedule still holds shut.
		from lms.lms.doctype.course_lesson.course_lesson import save_progress

		self._set_release(self.lessons[1], NOW + timedelta(hours=1))

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			with self.assertRaises(frappe.PermissionError):
				save_progress(self.lessons[1].name, self.course.name)

		self.assertFalse(
			frappe.db.exists(
				"LMS Course Progress",
				{"lesson": self.lessons[1].name, "member": self.student.email},
			)
		)


class TestReleaseScheduleAndPreview(TestLessonRelease):
	def test_a_preview_lesson_is_never_locked_by_the_chain(self):
		# A preview lesson is open to everyone, so the chain must not shut it.
		self._enable_sequence()
		frappe.db.set_value("Course Lesson", self.lessons[0].name, "include_in_preview", 1)

		locked = get_locked_lessons(self.course.name)

		self.assertNotIn(self.lessons[0].name, locked)

	def test_a_preview_lesson_does_not_block_the_lessons_that_follow_it(self):
		self._enable_sequence()
		frappe.db.set_value("Course Lesson", self.lessons[0].name, "include_in_preview", 1)

		locked = get_locked_lessons(self.course.name)

		# The preview lesson is no part of the chain, so the lesson after it is the
		# first incomplete one and stays open; the one after that is locked.
		self.assertNotIn(self.lessons[1].name, locked)
		self.assertIn(self.lessons[2].name, locked)

	def test_the_chain_still_locks_a_lesson_without_a_preview_one(self):
		self._enable_sequence()

		locked = get_locked_lessons(self.course.name)

		self.assertEqual(locked, {self.lessons[1].name, self.lessons[2].name})


class TestReleaseScheduleInTheOutline(TestLessonRelease):
	def test_the_outline_carries_the_blocking_lesson_and_the_reason(self):
		self._enable_sequence()
		self._set_release(self.lessons[2], NOW + timedelta(days=1))

		lessons = self._outlines()

		# The second lesson waits for the first one, and says which one.
		self.assertEqual(lessons[1].lock_reason, "complete_first")
		self.assertEqual(lessons[1].blocked_by, "Release Lesson 1")
		# The third one waits for its release time.
		self.assertEqual(lessons[2].lock_reason, "releases_at")
		self.assertEqual(lessons[2].release_at, NOW + timedelta(days=1))

	def test_the_outline_carries_the_release_time_of_every_lesson(self):
		release_at = NOW + timedelta(days=2)
		self._set_release(self.lessons[0], release_at)

		lessons = self._outlines()

		self.assertEqual(lessons[0].release_at, release_at)
		# A lesson with no schedule carries no timestamp.
		self.assertIsNone(lessons[1].release_at)

	def test_an_open_lesson_carries_no_lock_reason(self):
		lessons = self._outlines()

		self.assertNotIn("lock_reason", lessons[0])

	def test_the_outline_omits_the_lock_state_without_progress(self):
		self._enable_sequence()
		self._set_release(self.lessons[2], NOW + timedelta(days=1))

		lessons = self._outlines(progress=False)

		for lesson in lessons:
			self.assertNotIn("locked", lesson)
			self.assertNotIn("lock_reason", lesson)


class TestReleaseScheduleAndAssets(TestLessonRelease):
	def _name_an_asset(self, lesson, asset_name):
		frappe.db.set_value(
			"Course Lesson",
			lesson.name,
			"content",
			f'{{"blocks":[{{"type":"upload","data":{{"asset":"{asset_name}"}}}}]}}',
		)

	def test_an_asset_of_a_lesson_that_has_not_opened_is_not_released(self):
		self._name_an_asset(self.lessons[1], "MA-2026-00001")
		self._set_release(self.lessons[1], NOW + timedelta(hours=1))

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertFalse(
				asset_is_released("MA-2026-00001", user=self.student.email, courses={self.course.name})
			)
			# The author prepares the lesson, so the asset is released for them.
			self.assertTrue(
				asset_is_released("MA-2026-00001", user=self.author.email, courses={self.course.name})
			)

	def test_an_asset_of_a_lesson_that_has_opened_is_released(self):
		self._name_an_asset(self.lessons[1], "MA-2026-00002")
		self._set_release(self.lessons[1], NOW - timedelta(hours=1))

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			self.assertTrue(
				asset_is_released("MA-2026-00002", user=self.student.email, courses={self.course.name})
			)

	def test_an_asset_shared_with_an_open_course_is_not_released_early(self):
		# The same file sits in two courses. The learner's own course has not
		# opened, so a sibling course whose lesson has opened must not open it for
		# them: the release is judged on the course the request was authorised
		# through, not on every course that carries the file.
		self._name_an_asset(self.lessons[1], "MA-2026-00003")
		self._set_release(self.lessons[1], NOW + timedelta(hours=1))

		# The course is authored, and the session is the learner: authoring runs as
		# the administrator for the length of it.
		frappe.set_user("Administrator")
		other = self._create_course(title="Open Course", instructor=self.author.email)
		other_chapter = self._create_chapter("Open Chapter", other.name)
		self._create_chapter_reference(other.name, other_chapter.name, idx=1)
		open_lesson = self._create_lesson("Open Lesson", other_chapter.name, other.name)
		chapter_doc = frappe.get_doc("Course Chapter", other_chapter.name)
		chapter_doc.append("lessons", {"lesson": open_lesson.name})
		chapter_doc.save()
		self._name_an_asset(open_lesson, "MA-2026-00003")
		frappe.set_user(self.student.email)

		with patch("lms.lms.permissions.now_datetime", return_value=NOW):
			# Authorised through the course that has opened: the asset is released.
			self.assertTrue(asset_is_released("MA-2026-00003", user=self.student.email, courses={other.name}))
			# Authorised through the course that has not opened: it stays shut.
			self.assertFalse(
				asset_is_released("MA-2026-00003", user=self.student.email, courses={self.course.name})
			)

	def test_an_asset_with_no_course_to_authorise_it_is_not_released(self):
		self._name_an_asset(self.lessons[1], "MA-2026-00004")

		self.assertFalse(asset_is_released("MA-2026-00004", user=self.student.email, courses=set()))

	def test_a_lesson_with_no_schedule_is_released(self):
		self.assertTrue(is_lesson_released(self.lessons[1].name, user=self.student.email))


if __name__ == "__main__":
	unittest.main()
