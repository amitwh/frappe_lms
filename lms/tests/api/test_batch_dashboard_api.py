# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""The batch dashboard endpoints: who may call them, what they accept, and the bugs they once had."""

import csv
from unittest.mock import patch

import frappe
from frappe.utils import getdate, now_datetime

from lms.lms.dashboard.batch import (
	_student_course_assessments,
	export_batch_analytics,
	export_batch_students,
	get_batch_analytics_preview,
	get_batch_analytics_report,
	get_batch_assessment_stats,
	get_batch_class_attendance,
	get_batch_dashboard_stats,
	get_batch_feedback_list,
	get_batch_student_detail,
	get_batch_students,
	send_batch_reminder,
)
from lms.lms.doctype.lms_batch_feedback.lms_batch_feedback import feedback_summary
from lms.lms.downloads import EXCEL_MARK
from lms.lms.test_helpers import BaseTestUtils

REJECTED = (frappe.ValidationError, frappe.FrappeTypeError)


class TestBatchDashboardAPI(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6)
		cls.author = cls._create_user(f"bd-auth-{hash}@example.com", "Au", "Thor", ["Course Creator"]).name
		cls.other_creator = cls._create_user(
			f"bd-other-{hash}@example.com", "Ot", "Her", ["Course Creator"]
		).name
		cls._require_no_moderators(cls.author, cls.other_creator)

		cls.course = cls._create_course(title=f"Batch Course {hash}", instructor=cls.author).name
		course = cls.course
		cls.batch = cls._create_batch(
			course, instructor=cls.author, title=f"Dashboard Batch {hash}", evaluator=None
		).name
		cls.live_class = cls._seed(
			"LMS Live Class", title=f"Class {hash}", batch_name=cls.batch, date=getdate(), duration=60
		)

		# Ratings stored as stars / 5; 0 is a rating left blank.
		cls.students = []
		for tag, (content, instructors, value) in (("one", (1.0, 0, 0.6)), ("two", (0.2, 0.8, 0.6))):
			student = cls._create_user(
				f"bd-{tag}-{hash}@example.com", "Stu", f"{tag.title()} {hash}", ["LMS Student"]
			).name
			cls._create_batch_enrollment(student, cls.batch)
			cls._seed(
				"LMS Batch Feedback",
				batch=cls.batch,
				member=student,
				member_name=f"Stu {tag.title()}",
				content=content,
				instructors=instructors,
				value=value,
				feedback=f"Comment {tag}",
			)
			cls.students.append(student)

		# A third student, so the list can be sorted across a page boundary, and a
		# lesson of the batch's course, so a student can hold activity to sort by.
		cls.third = cls._create_user(
			f"bd-three-{hash}@example.com", "Stu", f"Three {hash}", ["LMS Student"]
		).name
		cls._create_batch_enrollment(cls.third, cls.batch)
		cls.students.append(cls.third)
		chapter = cls._create_chapter(f"Batch Chapter {hash}", course).name
		cls.lesson = cls._create_lesson(f"Batch Lesson {hash}", chapter, course).name

	@classmethod
	def _seed(cls, doctype, **fields):
		"""Write the row as stored, skipping the controller."""
		doc = frappe.new_doc(doctype)
		doc.update(fields)
		if frappe.get_meta(doctype).autoname != "autoincrement":
			doc.name = frappe.generate_hash(length=12)
		doc.creation = doc.modified = now_datetime()
		doc.owner = doc.modified_by = "Administrator"
		doc.db_insert()
		return doc.name

	def _enrollment(self, member):
		return frappe.db.get_value("LMS Batch Enrollment", {"batch": self.batch, "member": member})

	def tearDown(self):
		frappe.response.result = None
		frappe.response.update(filename=None, filecontent=None, doctype=None, type=None)
		super().tearDown()

	def test_non_staff_are_refused(self):
		enrollment = self._enrollment(self.students[0])
		calls = {
			"get_batch_dashboard_stats": lambda: get_batch_dashboard_stats(self.batch),
			"get_batch_feedback_list": lambda: get_batch_feedback_list(self.batch),
			"get_batch_assessment_stats": lambda: get_batch_assessment_stats(self.batch),
			"get_batch_students": lambda: get_batch_students(self.batch),
			"get_batch_class_attendance": lambda: get_batch_class_attendance(self.batch, self.live_class),
			"get_batch_student_detail": lambda: get_batch_student_detail(self.batch, enrollment),
			"export_batch_analytics": lambda: export_batch_analytics(self.batch),
			"get_batch_analytics_report": lambda: get_batch_analytics_report(self.batch),
			"get_batch_analytics_preview": lambda: get_batch_analytics_preview(self.batch),
			"send_batch_reminder": lambda: send_batch_reminder(self.batch, enrollment),
		}
		with patch("frappe.sendmail") as sendmail:
			for user in (self.other_creator, self.students[0], "Guest"):
				for name, call in calls.items():
					with self.subTest(user=user, endpoint=name), self.assertRaises(frappe.PermissionError):
						frappe.set_user(user)
						call()
		self.assertEqual(sendmail.call_count, 0)
		frappe.set_user(self.author)
		self.assertEqual(get_batch_dashboard_stats(self.batch)["enrolled"], 3)

	def test_wrong_argument_types_are_rejected(self):
		frappe.set_user(self.author)
		bad = ["!=", ""]
		calls = {
			"get_batch_dashboard_stats": lambda: get_batch_dashboard_stats(bad),
			"get_batch_feedback_list": lambda: get_batch_feedback_list(bad),
			"get_batch_assessment_stats": lambda: get_batch_assessment_stats(bad),
			"get_batch_students": lambda: get_batch_students(self.batch, page_length=[20]),
			"get_batch_class_attendance": lambda: get_batch_class_attendance(self.batch, bad),
			"get_batch_student_detail": lambda: get_batch_student_detail(self.batch, bad),
			"export_batch_analytics": lambda: export_batch_analytics(bad),
			"get_batch_analytics_report": lambda: get_batch_analytics_report(self.batch, to_date=bad),
			"get_batch_analytics_preview": lambda: get_batch_analytics_preview(bad),
			"send_batch_reminder": lambda: send_batch_reminder(self.batch, bad),
		}
		with patch("frappe.sendmail") as sendmail:
			for name, call in calls.items():
				with self.subTest(endpoint=name), self.assertRaises(REJECTED):
					call()
		self.assertEqual(sendmail.call_count, 0)

	def test_feedback_summary_leaves_blank_ratings_out_of_the_averages(self):
		summary = feedback_summary(self.batch)
		self.assertEqual((summary["responses"], summary["low_responses"]), (2, 1))
		self.assertEqual(summary["averages"], {"content": 3.0, "instructors": 4.0, "value": 3.0})

	def test_student_detail_rating_leaves_out_a_blank_rating(self):
		frappe.set_user(self.author)
		detail = get_batch_student_detail(self.batch, self._enrollment(self.students[0]))
		self.assertEqual(detail["feedback"]["rating"], 4.0)

	def test_course_assessments_leave_out_an_exercise_the_batch_assesses(self):
		context = frappe._dict(
			quizzes=[], assignments=[], exercises=["EX-1"], courses=[frappe._dict(course="C1")]
		)
		lessons = [frappe._dict(lesson="L1", course="C1")]
		results = {
			"L1": [
				{"type": "exercise", "name": "EX-1", "status": "passed"},
				{"type": "exercise", "name": "EX-2", "status": "failed"},
			]
		}
		with patch("lms.lms.dashboard.batch._lesson_assessment_results", return_value=results):
			rows = _student_course_assessments(context, lessons, "someone@example.com")
		self.assertEqual([row["name"] for row in rows], ["EX-2"])

	# Sorting and the export
	# ----------------------

	def _seed_activity_and_progress(self):
		"""Course enrollments with progress (one finished, three part way, two none) and
		activity (three's first, one's later, two none) on the batch's course."""
		for member in self.students:
			self._create_enrollment(member, self.course)
		# Three's lesson lands first, one's later; two never shows up. Recording a
		# lesson recalculates the stored percent, so the readings are set after.
		for member in (self.students[2], self.students[0]):
			self._create_progress(member, self.course, self.lesson)
		frappe.db.set_value(
			"LMS Enrollment", {"course": self.course, "member": self.students[0]}, "progress", 100
		)
		frappe.db.set_value(
			"LMS Enrollment", {"course": self.course, "member": self.students[2]}, "progress", 40
		)

	def _paged_members(self, **params):
		"""Every member of the list in its order, read across page_length=2 pages."""
		members = []
		start = 0
		while True:
			page = get_batch_students(self.batch, start=start, page_length=2, **params)
			members += [row["member"] for row in page["rows"]]
			if len(members) >= page["total"] or not page["rows"]:
				return members
			start += len(page["rows"])

	def test_the_default_order_holds_and_every_sort_key_orders_both_ways(self):
		self._seed_activity_and_progress()
		frappe.set_user(self.author)
		one, two, three = self.students
		# Joined one, two, three: newest first reads three, two, one.
		self.assertEqual(self._paged_members(), [three, two, one])

		# Names read One, Three, Two; progress and activity read two, three, one.
		sorts = {
			"member_name": ([one, three, two], [two, three, one]),
			"progress": ([two, three, one], [one, three, two]),
			"last_active": ([two, three, one], [one, three, two]),
		}
		for key, (ascending, descending) in sorts.items():
			with self.subTest(key=key):
				self.assertEqual(self._paged_members(order_by=key, order="asc"), ascending)
				self.assertEqual(self._paged_members(order_by=key, order="desc"), descending)

	def test_a_wrong_sort_key_or_direction_is_refused(self):
		frappe.set_user(self.author)
		with self.assertRaises(frappe.ValidationError):
			get_batch_students(self.batch, order_by="attended")
		with self.assertRaises(frappe.ValidationError):
			get_batch_students(self.batch, order="down")
		with self.assertRaises(frappe.ValidationError):
			export_batch_students(self.batch, order_by="attended")

	def test_the_export_holds_the_list_rows_in_the_list_order(self):
		self._seed_activity_and_progress()
		frappe.set_user(self.author)
		params = {"order_by": "member_name", "order": "asc"}

		export_batch_students(self.batch, file_format="csv", **params)
		lines = frappe.response.result[len(EXCEL_MARK) :].splitlines()
		self.assertEqual(
			self._csv_fields(lines[0]),
			[
				"Member name",
				"Email",
				"Progress",
				"Track",
				"Last active",
				"Enrolled on",
				"Classes attended",
				"Classes held",
			],
		)
		rows = [self._csv_fields(line) for line in lines[1:]]
		list_rows = get_batch_students(self.batch, **params)["rows"]
		self.assertEqual([row[0] for row in rows], [row["member_name"] for row in list_rows])
		self.assertEqual(
			[row[6:] for row in rows],
			[[str(row["attended"]), str(row["held"])] for row in list_rows],
		)
		self.assertEqual(frappe.response.type, "csv")

		# The same call as a workbook: the file answers binary, named for the batch.
		export_batch_students(self.batch)
		self.assertEqual(frappe.response.type, "binary")
		self.assertTrue(frappe.response.filename.endswith("-students.xlsx"))
		self.assertEqual(bytes(frappe.response.filecontent)[:2], b"PK")

	def _csv_fields(self, line):
		return next(csv.reader([line]))
