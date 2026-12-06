# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Points ledger + leaderboard tests (Task C2).

Frappe-bound: run on CI with ``bench --site <site> run-tests --app lms``.
The development checkout has no bench, so this file is ast-verified there
and executed on CI only.

Semantics pinned by the brief:

- award() is idempotent on (member, event, ref_name) -- one row, same name
  back -- and creates nothing while the LMS Point Rule single is unsaved;
  once saved, a stored 0 is a price: that event records zero-point rows
  while the others keep theirs;
- ledger rows are append-only: saving an existing row raises, whatever the
  path (save, db_update);
- the doc_events wiring awards on lesson completion (status Complete),
  quiz first pass (percentage at or above the passing mark, once per
  quiz), assignment Pass (no due-date field exists to be on time
  against), and course completion on certificate issue;
- get_leaderboard sums per member with a period filter, a 50-row cap, and
  the permission rules: guests nobody, course/batch boards for enrolled
  members only (an expired access_until reads as not enrolled), global
  boards for LMS Students.
"""

import frappe
from frappe.utils import add_days, now_datetime

from lms.lms.api_points import get_leaderboard
from lms.lms.points import EVENT_DOCTYPE, RULE_DOCTYPE, award, get_rule_points
from lms.lms.test_helpers import BaseTestUtils

PASSING_PERCENTAGE = 70


class PointsFixtures(BaseTestUtils):
	"""Shared fixture: two enrolled students, an outsider, a course with a
	quiz and an assignment placed in it, a batch carrying the course, and
	the rule single saved on (10/25/40/100/15)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# The course/batch fixtures below name frappe@example.com as
		# instructor/evaluator, and that user does not exist on CI.
		cls.staff = cls._create_user(
			"frappe@example.com", "Staff", "Fixture", ["Moderator", "Course Creator", "Batch Evaluator"]
		)
		cls.student = cls._create_user("points.student@example.com", "Pia", "Point", ["LMS Student"])
		cls.peer = cls._create_user("points.peer@example.com", "Pete", "Peer", ["LMS Student"])
		cls.outsider = cls._create_user("points.outsider@example.com", "Ola", "Outsider", [])
		# Every User is handed LMS Student on before_insert (lms.lms.user.
		# add_lms_student_role); the global-board denial needs it gone.
		frappe.db.delete("Has Role", {"parent": cls.outsider.name, "role": "LMS Student"})

		cls.course = cls._create_course(title="Points Ledger Course")
		cls.chapter = cls._create_chapter("Points Ledger Chapter", cls.course.name)
		cls._create_chapter_reference(cls.course.name, cls.chapter.name)
		cls.lesson_a = cls._create_lesson("Points Lesson A", cls.chapter.name, cls.course.name)
		cls.lesson_b = cls._create_lesson("Points Lesson B", cls.chapter.name, cls.course.name)

		cls.questions = cls._create_quiz_questions()
		cls.quiz = cls._create_quiz(cls.questions, title="Points Ledger Quiz")
		cls._stamp_legacy_quiz_placement(cls.quiz.name, cls.course.name, cls.lesson_a.name)

		cls.assignment = cls._create_assignment(title="Points Ledger Assignment")
		frappe.db.set_value("LMS Assignment", cls.assignment.name, "course", cls.course.name)

		cls._create_enrollment(cls.student.email, cls.course.name)
		cls._create_enrollment(cls.peer.email, cls.course.name)

		cls._create_evaluator()
		cls.batch = cls._create_batch(cls.course.name, title="Points Ledger Batch")
		cls._create_batch_enrollment(cls.student.email, cls.batch.name)

		cls._save_rule_single()

	@classmethod
	def _save_rule_single(cls, **overrides):
		values = {
			"points_lesson_complete": 10,
			"points_quiz_first_pass": 25,
			"points_assignment_on_time": 40,
			"points_course_complete": 100,
			"points_question_accepted": 15,
		} | overrides
		frappe.get_doc({"doctype": RULE_DOCTYPE, **values}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	# -- fixture shorthands ---------------------------------------------------

	def _insert_progress(self, member, lesson, status="Complete"):
		return frappe.get_doc(
			{
				"doctype": "LMS Course Progress",
				"member": member,
				"course": self.course.name,
				"lesson": lesson,
				"status": status,
			}
		).insert(ignore_permissions=True)

	def _insert_quiz_submission(self, member, marks):
		"""A submission scoring `marks` of the quiz's 15.

		The percentage is the submission controller's own: the score is the
		sum of the result rows and score_out_of is fetched from the quiz
		(total_marks), so a score_out_of set here would be ignored. marks is
		therefore marks earned out of the quiz's 15, spread over its three
		questions of five.
		"""
		rows = []
		remaining = marks
		for question in self.questions:
			earned = min(5, remaining)
			remaining -= earned
			rows.append({"question_name": question.name, "marks": earned, "marks_out_of": 5})
		return frappe.get_doc(
			{
				"doctype": "LMS Quiz Submission",
				"quiz": self.quiz.name,
				"member": member,
				"passing_percentage": PASSING_PERCENTAGE,
				"result": rows,
			}
		).insert(ignore_permissions=True)

	def _insert_ledger_row(self, member, event, points, ref_doctype, ref_name, awarded_on=None):
		row = frappe.get_doc(
			{
				"doctype": EVENT_DOCTYPE,
				"member": member,
				"event": event,
				"points": points,
				"ref_doctype": ref_doctype,
				"ref_name": ref_name,
				"awarded_on": awarded_on,
			}
		)
		row.insert(ignore_permissions=True, ignore_links=True)
		return row

	def _ledger_rows(self, member):
		return frappe.get_all(
			EVENT_DOCTYPE,
			filters={"member": member},
			fields=["name", "event", "points", "ref_doctype", "ref_name"],
			order_by="creation",
		)


class TestPointsAwarding(PointsFixtures):
	def test_award_is_idempotent(self):
		progress = self._insert_progress(self.student.email, self.lesson_a.name)
		first = award(self.student.email, "lesson_complete", "LMS Course Progress", progress.name)
		second = award(self.student.email, "lesson_complete", "LMS Course Progress", progress.name)

		self.assertEqual(first, second)
		rows = self._ledger_rows(self.student.email)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].name, first)
		self.assertEqual(rows[0].points, 10)
		self.assertEqual(rows[0].ref_doctype, "LMS Course Progress")
		self.assertEqual(rows[0].ref_name, progress.name)

	def test_ledger_rows_are_append_only(self):
		self._insert_progress(self.student.email, self.lesson_a.name)
		row = self._ledger_rows(self.student.email)[0]

		saved = frappe.get_doc(EVENT_DOCTYPE, row.name)
		saved.points = 999
		with self.assertRaises(frappe.ValidationError):
			saved.save()
		# The db_update override blocks paths that skip validate/save too.
		with self.assertRaises(frappe.ValidationError):
			saved.db_update()

		self.assertEqual(frappe.db.get_value(EVENT_DOCTYPE, row.name, "points"), 10)

	def test_duplicate_triple_is_refused_at_the_controller(self):
		name = award(self.student.email, "course_complete", "LMS Course", self.course.name)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": EVENT_DOCTYPE,
					"member": self.student.email,
					"event": "course_complete",
					"points": 100,
					"ref_doctype": "LMS Course",
					"ref_name": self.course.name,
				}
			).insert(ignore_permissions=True)
		self.assertEqual(frappe.db.count(EVENT_DOCTYPE, {"member": self.student.email}), 1)
		self.assertTrue(name)

	def test_hook_awards_only_completed_lessons(self):
		self._insert_progress(self.student.email, self.lesson_a.name, status="Partially Complete")
		self.assertEqual(self._ledger_rows(self.student.email), [])

		# A second row for the same lesson is refused by the progress
		# controller, so the completion lands on the course's other lesson.
		progress = self._insert_progress(self.student.email, self.lesson_b.name, status="Complete")
		rows = self._ledger_rows(self.student.email)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].event, "lesson_complete")
		self.assertEqual(rows[0].points, 10)
		self.assertEqual(rows[0].ref_name, progress.name)

	def test_hook_awards_quiz_first_pass_once(self):
		self._insert_quiz_submission(self.student.email, marks=5)  # below passing
		self.assertEqual(self._ledger_rows(self.student.email), [])

		self._insert_quiz_submission(self.student.email, marks=12)  # 80%
		rows = self._ledger_rows(self.student.email)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].event, "quiz_first_pass")
		self.assertEqual(rows[0].points, 25)
		self.assertEqual(rows[0].ref_doctype, "LMS Quiz")
		self.assertEqual(rows[0].ref_name, self.quiz.name)

		# A second pass of the same quiz is still the first award.
		self._insert_quiz_submission(self.student.email, marks=15)
		self.assertEqual(len(self._ledger_rows(self.student.email)), 1)

	def test_hook_awards_assignment_on_pass_and_survives_regrades(self):
		submission = frappe.get_doc(
			{
				"doctype": "LMS Assignment Submission",
				"assignment": self.assignment.name,
				"member": self.student.email,
				"type": "Text",
				"answer": "My answer",
				"status": "Pass",
			}
		).insert(ignore_permissions=True)
		rows = self._ledger_rows(self.student.email)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].event, "assignment_on_time")
		self.assertEqual(rows[0].points, 40)
		self.assertEqual(rows[0].ref_doctype, "LMS Assignment")
		self.assertEqual(rows[0].ref_name, self.assignment.name)

		submission.status = "Fail"
		submission.save()
		submission.status = "Pass"
		submission.save()
		self.assertEqual(len(self._ledger_rows(self.student.email)), 1)

	def test_certificate_issue_awards_course_completion(self):
		self._create_certificate(self.course.name, self.student.email)
		rows = self._ledger_rows(self.student.email)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].event, "course_complete")
		self.assertEqual(rows[0].points, 100)
		self.assertEqual(rows[0].ref_doctype, "LMS Course")
		self.assertEqual(rows[0].ref_name, self.course.name)

	def test_nothing_is_awarded_until_the_single_is_saved(self):
		# Within this test's savepoint the tabSingles rows go away: no row
		# means the operator never saved the single, and awarding must
		# create nothing at all (get_rule_points reads tabSingles directly,
		# so nothing cached can outlive the delete).
		frappe.db.delete("Singles", {"doctype": RULE_DOCTYPE})
		self.assertIsNone(get_rule_points())

		self.assertIsNone(award(self.student.email, "lesson_complete", "LMS Course Progress", "anywhere"))
		self._insert_progress(self.student.email, self.lesson_a.name)
		self._insert_quiz_submission(self.student.email, marks=15)
		self.assertEqual(self._ledger_rows(self.student.email), [])

	def test_a_saved_zero_is_a_price_not_dormancy(self):
		# The single HAS been saved (setUpClass), so the feature is on; a
		# re-save pricing lesson completions at 0 must record zero-point
		# rows for them while every other event keeps its price. On frappe
		# v16 get_single_value would read both states as 0 -- dormancy is
		# decided by the saved rows, not by the values.
		self._save_rule_single(points_lesson_complete=0)

		self._insert_progress(self.student.email, self.lesson_a.name)
		rows = self._ledger_rows(self.student.email)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].event, "lesson_complete")
		self.assertEqual(rows[0].points, 0)

		self._insert_quiz_submission(self.student.email, marks=12)
		rows = self._ledger_rows(self.student.email)
		self.assertEqual(len(rows), 2)
		quiz_row = next(row for row in rows if row.event == "quiz_first_pass")
		self.assertEqual(quiz_row.points, 25)


class TestLedgerDoesNotBlockDeletes(PointsFixtures):
	"""The ledger is append-only history, not a live link: an award must
	outlive the quiz, assignment or course it was earned in, instead of
	raising LinkExistsError against its deletion (the ignore_links_on_delete
	hook in lms/hooks.py)."""

	def test_ledger_row_does_not_block_quiz_deletion(self):
		self._insert_ledger_row(self.student.email, "quiz_first_pass", 25, "LMS Quiz", self.quiz.name)
		ledger = frappe.db.get_value(
			EVENT_DOCTYPE, {"ref_doctype": "LMS Quiz", "ref_name": self.quiz.name}, "name"
		)
		self.assertTrue(ledger)

		frappe.delete_doc("LMS Quiz", self.quiz.name, ignore_permissions=True)

		self.assertFalse(frappe.db.exists("LMS Quiz", self.quiz.name))
		self.assertTrue(frappe.db.exists(EVENT_DOCTYPE, ledger))  # history persists

	def test_ledger_rows_do_not_block_assignment_or_course_deletion(self):
		self._insert_ledger_row(
			self.student.email, "assignment_on_time", 40, "LMS Assignment", self.assignment.name
		)
		self._insert_ledger_row(self.student.email, "course_complete", 100, "LMS Course", self.course.name)

		frappe.delete_doc("LMS Assignment", self.assignment.name, ignore_permissions=True)
		frappe.delete_doc("LMS Course", self.course.name, ignore_permissions=True)

		self.assertFalse(frappe.db.exists("LMS Assignment", self.assignment.name))
		self.assertFalse(frappe.db.exists("LMS Course", self.course.name))
		# Both awards survive the deletes they once blocked.
		self.assertEqual(
			frappe.db.count(EVENT_DOCTYPE, {"member": self.student.email, "event": "assignment_on_time"}),
			1,
		)
		self.assertEqual(
			frappe.db.count(EVENT_DOCTYPE, {"member": self.student.email, "event": "course_complete"}),
			1,
		)


class TestPointsLeaderboards(PointsFixtures):
	def test_course_leaderboard_sums_each_event_per_member(self):
		self._insert_progress(self.student.email, self.lesson_a.name)  # 10
		self._insert_quiz_submission(self.student.email, marks=12)  # 25
		self._create_certificate(self.course.name, self.student.email)  # 100
		self._insert_progress(self.peer.email, self.lesson_a.name)  # 10

		frappe.set_user(self.student.email)
		rows = get_leaderboard(course=self.course.name)

		self.assertEqual([row.member_name for row in rows], [self.student.full_name, self.peer.full_name])
		self.assertEqual(rows[0].points, 135)
		self.assertEqual(rows[1].points, 10)
		self.assertEqual(rows[0].member_name, self.student.full_name)

	def test_leaderboard_rows_expose_no_login_emails(self):
		# The board goes to every cohort member: rows carry the display name
		# and points, never the member login email.
		self._insert_progress(self.student.email, self.lesson_a.name)
		self._insert_progress(self.peer.email, self.lesson_b.name)

		frappe.set_user(self.student.email)
		rows = get_leaderboard(course=self.course.name)

		self.assertTrue(rows)
		for row in rows:
			self.assertNotIn("@", "".join(str(value) for value in row.values() if value is not None))

	def test_period_month_drops_old_awards(self):
		self._insert_progress(self.peer.email, self.lesson_a.name)  # this month: 10
		self._insert_ledger_row(
			self.peer.email,
			"course_complete",
			100,
			"LMS Course",
			self.course.name,
			awarded_on=add_days(now_datetime(), -60),
		)

		frappe.set_user(self.peer.email)
		self.assertEqual(get_leaderboard(course=self.course.name, period="all")[0].points, 110)
		self.assertEqual(get_leaderboard(course=self.course.name, period="month")[0].points, 10)

	def test_leaderboard_is_capped_at_50(self):
		for i in range(55):
			self._insert_ledger_row(
				f"points.bot{i}@example.com",
				"course_complete",
				1,
				"LMS Course",
				self.course.name,
			)

		frappe.set_user(self.student.email)
		rows = get_leaderboard(course=self.course.name)
		self.assertEqual(len(rows), 50)
		# Every bot row ties at 1 point (the member-ascending tiebreak is the
		# server's internal business now); the bots have no User row, so the
		# joined name reads as None rather than crashing the board.
		self.assertTrue(all(row.points == 1 for row in rows))
		self.assertTrue(all(row.member_name is None for row in rows))

	def test_course_leaderboard_denies_non_enrolled_users(self):
		frappe.set_user(self.outsider.email)
		with self.assertRaises(frappe.PermissionError):
			get_leaderboard(course=self.course.name)

	def test_course_leaderboard_denies_expired_enrollments(self):
		enrollment = frappe.db.get_value(
			"LMS Enrollment",
			{"course": self.course.name, "member": self.peer.email},
			"name",
		)
		frappe.db.set_value("LMS Enrollment", enrollment, "access_until", add_days(now_datetime(), -1))

		frappe.set_user(self.peer.email)
		with self.assertRaises(frappe.PermissionError):
			get_leaderboard(course=self.course.name)

	def test_batch_leaderboard_scopes_members_and_courses(self):
		self._insert_progress(self.student.email, self.lesson_a.name)  # batch member
		self._insert_progress(self.peer.email, self.lesson_b.name)  # enrolled, not in batch

		frappe.set_user(self.student.email)
		rows = get_leaderboard(batch=self.batch.name)
		self.assertEqual([row.member_name for row in rows], [self.student.full_name])
		self.assertEqual(rows[0].points, 10)

	def test_batch_leaderboard_denies_non_members(self):
		frappe.set_user(self.peer.email)
		with self.assertRaises(frappe.PermissionError):
			get_leaderboard(batch=self.batch.name)

	def test_global_leaderboard_requires_the_student_role(self):
		frappe.set_user(self.outsider.email)
		with self.assertRaises(frappe.PermissionError):
			get_leaderboard()

		frappe.set_user(self.student.email)
		self.assertIsInstance(get_leaderboard(), list)

	def test_guest_is_denied_every_board(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			get_leaderboard()
		with self.assertRaises(frappe.PermissionError):
			get_leaderboard(course=self.course.name)
		with self.assertRaises(frappe.PermissionError):
			get_leaderboard(batch=self.batch.name)

	def test_bad_arguments_are_refused(self):
		frappe.set_user(self.student.email)
		with self.assertRaises(frappe.ValidationError):
			get_leaderboard(period="week")
		with self.assertRaises(frappe.ValidationError):
			get_leaderboard(course=self.course.name, batch=self.batch.name)
