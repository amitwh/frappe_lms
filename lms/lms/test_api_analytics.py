# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Analytics API tests.

Frappe-bound: run on CI with ``bench --site <site> run-tests --app lms``.
The development checkout has no bench, so this file is ast-verified there
and executed on CI only.

The site may already hold other rows, so site-wide numbers are asserted as
differences around the fixtures each test seeds.
"""

from io import BytesIO

import frappe
from frappe.utils import add_days, add_months, get_first_day, getdate, now_datetime
from openpyxl import load_workbook

from lms.lms.api_analytics import (
	export_course_report_xlsx,
	get_admin_overview,
	get_instructor_overview,
)
from lms.lms.test_helpers import BaseTestUtils

LESSONS = 5


class TestAnalytics(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.instructor = cls._create_user(
			"analytics-instructor@example.com", "Analytics", "Instructor", ["Course Creator"]
		).name
		cls.other_instructor = cls._create_user(
			"analytics-other@example.com", "Analytics", "Other", ["Course Creator"]
		).name
		cls.moderator = cls._create_user(
			"analytics-moderator@example.com", "Analytics", "Moderator", ["Moderator"]
		).name
		cls.manager = cls._create_user(
			"analytics-manager@example.com", "Analytics", "Manager", ["System Manager"], "System User"
		).name
		cls.learner = cls._create_user(
			"analytics-learner@example.com", "Analytics", "Learner", ["LMS Student"]
		).name
		cls.second_learner = cls._create_user(
			"analytics-learner2@example.com", "Second", "Learner", ["LMS Student"]
		).name
		cls._require_no_moderators(cls.instructor, cls.other_instructor, cls.learner)

		cls.course = cls._create_course("Analytics Course", instructor=cls.instructor).name
		chapter = cls._create_chapter("Analytics Chapter", cls.course).name
		cls._create_chapter_reference(cls.course, chapter)
		cls.lessons = []
		for index in range(LESSONS):
			lesson = cls._create_lesson(f"Analytics Lesson {index}", chapter, cls.course).name
			cls._create_lesson_reference(chapter, lesson)
			cls.lessons.append(lesson)

	def _enroll(self, member, days_ago=0, progress=None):
		enrollment = self._create_enrollment(member, self.course).name
		if days_ago:
			frappe.db.set_value(
				"LMS Enrollment",
				enrollment,
				"creation",
				add_days(now_datetime(), -days_ago),
				update_modified=False,
			)
		if progress is not None:
			frappe.db.set_value("LMS Enrollment", enrollment, "progress", progress)
		return enrollment

	def _complete(self, member, lessons):
		for lesson in self.lessons[:lessons]:
			progress = frappe.new_doc("LMS Course Progress")
			progress.update({"member": member, "course": self.course, "lesson": lesson, "status": "Complete"})
			progress.insert()

	def _at_risk_enrollments(self, **thresholds):
		frappe.set_user(self.moderator)
		learners = get_admin_overview(**thresholds)["at_risk"]["learners"]
		frappe.set_user("Administrator")
		return {row["enrollment"]: row for row in learners}

	# Permissions

	def test_admin_overview_is_refused_to_everyone_but_moderators_and_system_managers(self):
		for user in (self.learner, self.instructor, "Guest"):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError, msg=user):
				get_admin_overview()

	def test_admin_overview_opens_to_a_moderator_and_a_system_manager(self):
		for user in (self.moderator, self.manager):
			frappe.set_user(user)
			self.assertIn("totals", get_admin_overview(), msg=user)

	def test_instructor_view_and_export_are_refused_to_non_instructors(self):
		for user in (self.learner, self.other_instructor):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError, msg=user):
				get_instructor_overview(course=self.course)
			with self.assertRaises(frappe.PermissionError, msg=user):
				export_course_report_xlsx(self.course)

	def test_course_list_is_refused_to_a_learner_and_empty_for_an_author_without_courses(self):
		frappe.set_user(self.learner)
		with self.assertRaises(frappe.PermissionError):
			get_instructor_overview()

		frappe.set_user(self.other_instructor)
		self.assertEqual(get_instructor_overview()["courses"], [])

	def test_a_moderator_asking_for_a_missing_course_is_told_so(self):
		frappe.set_user(self.moderator)
		with self.assertRaises(frappe.DoesNotExistError):
			get_instructor_overview(course="no-such-analytics-course")

	# Instructor metrics

	def test_instructor_sees_the_metrics_of_their_course(self):
		self._enroll(self.learner, progress=100)
		self._enroll(self.second_learner, progress=50)

		frappe.set_user(self.instructor)
		courses = {row["course"]: row for row in get_instructor_overview()["courses"]}
		row = courses[self.course]

		self.assertEqual(row["enrollments"], 2)
		self.assertEqual(row["completions"], 1)
		self.assertEqual(row["completion_rate"], 50)
		self.assertEqual(row["average_progress"], 75)

	def test_a_course_nobody_joined_has_no_rate_rather_than_a_zero_one(self):
		frappe.set_user(self.instructor)
		row = get_instructor_overview(course=self.course)["courses"][0]

		self.assertEqual(row["enrollments"], 0)
		self.assertIsNone(row["completion_rate"])
		self.assertIsNone(row["average_progress"])

	# At-risk learners

	def test_an_old_enrollment_with_little_progress_is_at_risk(self):
		stalled = self._enroll(self.learner, days_ago=400)

		row = self._at_risk_enrollments()[stalled]

		self.assertEqual(row["completion_percent"], 0)
		self.assertGreaterEqual(row["days_enrolled"], 399)

	def test_recent_or_progressing_enrollments_are_not_at_risk(self):
		recent = self._enroll(self.learner, days_ago=10)
		# One of five lessons is exactly 20%, which is not below 20%.
		progressing = self._enroll(self.second_learner, days_ago=400)
		self._complete(self.second_learner, 1)

		found = self._at_risk_enrollments()

		self.assertNotIn(recent, found)
		self.assertNotIn(progressing, found)

	def test_the_at_risk_thresholds_are_parameters(self):
		recent = self._enroll(self.learner, days_ago=10)
		progressing = self._enroll(self.second_learner, days_ago=400)
		self._complete(self.second_learner, 1)

		self.assertIn(recent, self._at_risk_enrollments(at_risk_after_days=5))
		self.assertIn(progressing, self._at_risk_enrollments(at_risk_below_percent=21))

	def test_a_lapsed_enrollment_is_not_at_risk(self):
		lapsed = self._enroll(self.learner, days_ago=400)
		frappe.db.set_value("LMS Enrollment", lapsed, "access_until", add_days(now_datetime(), -1))

		self.assertNotIn(lapsed, self._at_risk_enrollments())

	def test_impossible_thresholds_are_refused(self):
		frappe.set_user(self.moderator)
		for thresholds in ({"at_risk_after_days": -1}, {"at_risk_below_percent": 0}):
			with self.assertRaises(frappe.ValidationError, msg=thresholds):
				get_admin_overview(**thresholds)

	# Totals and monthly grouping

	def test_monthly_series_covers_twelve_months_and_counts_each_in_its_own(self):
		frappe.set_user(self.moderator)
		before = get_admin_overview()["monthly_enrollments"]
		frappe.set_user("Administrator")

		two_months_ago = add_months(get_first_day(getdate(now_datetime())), -2)
		enrollment = self._enroll(self.learner)
		frappe.db.set_value(
			"LMS Enrollment",
			enrollment,
			"creation",
			f"{two_months_ago} 12:00:00",
			update_modified=False,
		)

		frappe.set_user(self.moderator)
		after = get_admin_overview()["monthly_enrollments"]

		months = [row["month"] for row in after]
		self.assertEqual(len(months), 12)
		self.assertEqual(months, sorted(set(months)))
		self.assertEqual(months[-1], getdate(now_datetime()).strftime("%Y-%m"))
		added = {
			new["month"]: new["enrollments"] - old["enrollments"]
			for old, new in zip(before, after, strict=True)
			if new["enrollments"] != old["enrollments"]
		}
		self.assertEqual(added, {two_months_ago.strftime("%Y-%m"): 1})

	def test_totals_count_enrollments_and_completions(self):
		frappe.set_user(self.moderator)
		before = get_admin_overview()["totals"]
		frappe.set_user("Administrator")

		self._enroll(self.learner, progress=100)
		self._enroll(self.second_learner, progress=40)

		frappe.set_user(self.moderator)
		after = get_admin_overview()["totals"]
		self.assertEqual(after["enrollments"] - before["enrollments"], 2)
		self.assertEqual(after["completions"] - before["completions"], 1)

	# Export

	def test_export_holds_progress_and_the_best_quiz_score(self):
		self._enroll(self.learner)
		self._complete(self.learner, 2)
		questions = self._create_quiz_questions()
		quiz = self._create_quiz(questions, title="Analytics Quiz")
		frappe.db.set_value("LMS Quiz", quiz.name, "course", self.course)
		# The submission takes score_out_of from the quiz (15 marks): 6 is 40%, 12 is 80%.
		for marks in (6, 12):
			frappe.get_doc(
				{
					"doctype": "LMS Quiz Submission",
					"quiz": quiz.name,
					"member": self.learner,
					"score": marks,
					"passing_percentage": 70,
					"result": [
						{
							"question_name": questions[0].name,
							"question": "Question",
							"answer": "Answer",
							"marks": marks,
							"marks_out_of": 15,
						}
					],
				}
			).insert()

		frappe.set_user(self.instructor)
		export_course_report_xlsx(self.course)

		self.assertEqual(frappe.response.type, "binary")
		self.assertTrue(frappe.response.filename.endswith("-report.xlsx"))
		sheet = load_workbook(BytesIO(frappe.response.filecontent)).active
		header, row = [list(values) for values in sheet.iter_rows(values_only=True)]
		report = dict(zip(header, row, strict=True))
		self.assertEqual(report["Email"], self.learner)
		self.assertEqual(report["Lessons completed"], 2)
		self.assertEqual(report["Total lessons"], LESSONS)
		self.assertEqual(report["Progress (%)"], 40)
		self.assertEqual(report["Analytics Quiz (%)"], 80)
		self.assertEqual(report["Average quiz score (%)"], 80)
