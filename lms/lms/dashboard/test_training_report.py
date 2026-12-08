# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""The session report of one training: who may call it for a course or a batch, what each
member's row says about each session, how the rows sort and page, and what the export holds."""

import csv
import json
import re
from datetime import timedelta

import frappe
from frappe.utils import add_days, get_datetime, getdate, now_datetime, nowdate

from lms.lms.dashboard.training_report import export_training_report, get_training_report
from lms.lms.doctype.lms_quiz.lms_quiz import submit_quiz
from lms.lms.downloads import EXCEL_MARK
from lms.lms.test_helpers import BaseTestUtils

DATE_PATTERN = "%d/%m/%Y"
DATETIME_PATTERN = "%d/%m/%Y %H:%M"


def _date_text(value):
	return getdate(value).strftime(DATE_PATTERN)


def _datetime_text(value):
	return get_datetime(value).strftime(DATETIME_PATTERN)


def _slug(value: str) -> str:
	return re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-") or "export"


class TrainingReportFixture(BaseTestUtils):
	"""The shared builders: an organisation with its Admin and a stranger one, the
	course's author, a course of two chapters and three lessons (the last holding a
	quiz), and three students who finished everything, one lesson, and nothing."""

	@classmethod
	def setUpStaffAndOrganisations(cls):
		hash = frappe.generate_hash(length=6).lower()
		cls.hash = hash
		cls.instructor = cls._create_user(
			f"tr-author-{hash}@example.com", "Ines", "Trainer", ["Course Creator"]
		).name
		cls.admin = cls._create_user(
			f"tr-admin-{hash}@example.com", "Ada", "Warden", ["LMS Organisation Admin"]
		).name
		cls.other_admin = cls._create_user(
			f"tr-other-{hash}@example.com", "Otto", "Warden", ["LMS Organisation Admin"]
		).name
		cls.outsider = cls._create_user(
			f"tr-outsider-{hash}@example.com", "Omar", "Knocker", ["LMS Student"]
		).name
		cls._require_no_moderators(cls.instructor, cls.admin, cls.other_admin)

		cls.org = cls._create_organisation(f"TrA-{hash}")
		cls.other_org = cls._create_organisation(f"TrB-{hash}")
		cls._add_org_member(cls.org, cls.admin)
		cls._add_org_member(cls.other_org, cls.other_admin)

	@classmethod
	def _create_organisation(cls, name):
		doc = frappe.get_doc(
			{
				"doctype": "LMS Organisation",
				"organisation_name": name,
				"contact_email": f"{name.lower()}@example.com",
				"active": 1,
			}
		)
		doc.insert()
		return doc.name

	@classmethod
	def _add_org_member(cls, organisation, member, role="Admin"):
		frappe.get_doc(
			{
				"doctype": "LMS Organisation Member",
				"organisation": organisation,
				"member": member,
				"role": role,
			}
		).insert()

	@classmethod
	def _seed(cls, doctype, **fields):
		"""Write the row as stored, skipping the controller: a live class's insert would
		start building a Google Calendar event, and the progress controller locks."""
		doc = frappe.new_doc(doctype)
		doc.update(fields)
		if frappe.get_meta(doctype).autoname != "autoincrement":
			doc.name = frappe.generate_hash(length=12)
		doc.creation = doc.modified = now_datetime()
		doc.owner = doc.modified_by = "Administrator"
		doc.db_insert()
		return doc.name

	@classmethod
	def _build_course(cls, title):
		"""The course in the organisation, two chapters, three lessons in order, the last
		one holding the quiz."""
		course = cls._create_course(title=title, instructor=cls.instructor).name
		frappe.db.set_value("LMS Course", course, "organisation", cls.org)
		basics = cls._create_chapter(f"Basics {cls.hash}", course).name
		checks = cls._create_chapter(f"Checks {cls.hash}", course).name
		cls._create_chapter_reference(course, basics, idx=1)
		cls._create_chapter_reference(course, checks, idx=2)
		cls.lessons = [
			cls._add_lesson(basics, course, f"Framing {cls.hash}", chapter_idx=1, lesson_idx=1),
			cls._add_lesson(basics, course, f"Walkthrough {cls.hash}", chapter_idx=1, lesson_idx=2),
			cls._add_lesson(checks, course, f"Checkpoint {cls.hash}", chapter_idx=2, lesson_idx=1),
		]
		cls.course_title = frappe.db.get_value("LMS Course", course, "title")
		cls.questions = cls._create_quiz_questions()
		cls.quiz = cls._create_quiz(cls.questions, title=f"Report Quiz {cls.hash}")
		cls._seed(
			"LMS Lesson Assessment",
			parent=cls.lessons[2],
			parenttype="Course Lesson",
			parentfield="assessments",
			idx=1,
			assessment_type="LMS Quiz",
			assessment_name=cls.quiz.name,
		)
		return course

	@classmethod
	def _add_lesson(cls, chapter, course, title, chapter_idx, lesson_idx):
		lesson = cls._create_lesson(title, chapter, course).name
		cls._create_lesson_reference(chapter, lesson)
		frappe.db.set_value("Lesson Reference", {"lesson": lesson, "parent": chapter}, "idx", lesson_idx)
		return lesson

	@classmethod
	def _student(cls, tag, first_name, last_name, lessons=()):
		member = cls._create_user(
			f"tr-{tag}-{cls.hash}@example.com", first_name, last_name, ["LMS Student"]
		).name
		cls._create_enrollment(member, cls.course)
		for lesson in lessons:
			cls._create_lesson_progress(member, cls.course, lesson)
		return member

	@classmethod
	def _watch(cls, member, lesson, seconds, source="left-half"):
		frappe.get_doc(
			{
				"doctype": "LMS Video Watch Duration",
				"course": cls.course,
				"chapter": cls._create_chapter(f"Watch Chapter {cls.hash}", cls.course).name,
				"lesson": lesson,
				"member": member,
				"source": source,
				"watch_time": seconds,
			}
		).insert()

	@classmethod
	def _submit_quiz(cls, member):
		original = frappe.session.user
		frappe.session.user = member
		try:
			results = [
				{"question_name": question.name, "answer": [question.option_1]} for question in cls.questions
			]
			submit_quiz(cls.quiz.name, json.dumps(results))
		finally:
			frappe.session.user = original

	@classmethod
	def _participant(cls, live_class, member, minutes, joined_at):
		frappe.get_doc(
			{
				"doctype": "LMS Live Class Participant",
				"live_class": live_class,
				"member": member,
				"duration": minutes,
				"joined_at": joined_at,
				"left_at": joined_at + timedelta(minutes=minutes),
			}
		).insert()

	def _progress_modified(self, member, lesson):
		modified = frappe.db.get_value(
			"LMS Course Progress", {"member": member, "course": self.course, "lesson": lesson}, "modified"
		)
		return get_datetime(modified)

	def _progress_created(self, member, lesson):
		creation = frappe.db.get_value(
			"LMS Course Progress", {"member": member, "course": self.course, "lesson": lesson}, "creation"
		)
		return get_datetime(creation)

	@property
	def lesson_titles(self):
		return [frappe.db.get_value("Course Lesson", lesson, "title") for lesson in self.lessons]

	def _csv_fields(self, line):
		return next(csv.reader([line]))

	def tearDown(self):
		frappe.response.result = None
		frappe.response.update(filename=None, filecontent=None, doctype=None, type=None)
		super().tearDown()


class TestCourseTrainingReport(TrainingReportFixture):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.setUpStaffAndOrganisations()
		cls.course = cls._build_course(f"Report Course {cls.hash}")
		cls.done = cls._student("done", "Asha", "Done", lessons=cls.lessons)
		cls.partial = cls._student("part", "Bala", "Partly", lessons=cls.lessons[:1])
		cls.idle = cls._student("idle", "Chandra", "Idle")
		# Bala watched half of the first lesson's video; Asha watched a minute of the second.
		cls._watch(cls.partial, cls.lessons[0], 1800, source="first")
		cls._watch(cls.done, cls.lessons[1], 90, source="second")
		cls._submit_quiz(cls.done)
		# Chandra got halfway through the first lesson without finishing it.
		cls._seed(
			"LMS Course Progress",
			member=cls.idle,
			course=cls.course,
			lesson=cls.lessons[0],
			status="Partially Complete",
		)
		cls.certificate = cls._create_certificate(cls.course, cls.done).name
		cls.expiry = getdate(add_days(nowdate(), 90))
		frappe.db.set_value("LMS Certificate", cls.certificate, "expiry_date", cls.expiry)

	def test_access_is_refused_without_a_stake_and_granted_to_the_stakeholders(self):
		for user in (self.outsider, self.other_admin, "Guest"):
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				frappe.set_user(user)
				get_training_report("course", self.course)
		for user in (self.admin, self.instructor, "Administrator"):
			with self.subTest(user=user):
				frappe.set_user(user)
				self.assertEqual(get_training_report("course", self.course)["total"], 3)

	def test_the_report_headers_and_lesson_columns(self):
		frappe.set_user(self.instructor)
		report = get_training_report("course", self.course)
		self.assertEqual(report["training"], self.course)
		self.assertEqual(report["training_type"], "course")
		self.assertEqual(report["title"], self.course_title)
		self.assertEqual(report["total"], 3)
		self.assertEqual(report["courses"], [{"name": self.course, "title": self.course_title}])
		self.assertEqual([session["key"] for session in report["sessions"]], self.lessons)
		groups = [f"Basics {self.hash}", f"Basics {self.hash}", f"Checks {self.hash}"]
		for session, group in zip(report["sessions"], groups, strict=True):
			self.assertEqual(
				session,
				{
					"key": session["key"],
					"kind": "lesson",
					"title": frappe.db.get_value("Course Lesson", session["key"], "title"),
					"group": group,
					"date": None,
					"duration": None,
					"ended": None,
				},
			)

	def test_each_member_row_reads_their_sessions(self):
		frappe.set_user(self.admin)
		rows = {row["member"]: row for row in get_training_report("course", self.course)["rows"]}
		done, partial, idle = rows[self.done], rows[self.partial], rows[self.idle]

		self.assertEqual((done["member_name"], done["email"]), ("Asha Done", self.done))
		# Lesson status: Chandra is halfway, Bala stopped after one, Asha finished all.
		self.assertEqual(idle["sessions"][self.lessons[0]]["status"], "partial")
		self.assertIsNotNone(idle["sessions"][self.lessons[0]]["on"])
		self.assertEqual(partial["sessions"][self.lessons[0]]["status"], "complete")
		self.assertEqual(partial["sessions"][self.lessons[1]]["status"], "incomplete")
		self.assertIsNone(partial["sessions"][self.lessons[1]]["on"])
		self.assertEqual(idle["sessions"][self.lessons[2]]["status"], "incomplete")

		# Watched video, whole minutes: 1800 seconds, 90 seconds, and nothing.
		self.assertEqual(partial["sessions"][self.lessons[0]]["watch_minutes"], 30)
		self.assertEqual(done["sessions"][self.lessons[1]]["watch_minutes"], 1)
		self.assertIsNone(idle["sessions"][self.lessons[0]]["watch_minutes"])

		# The quiz in the third lesson: Asha's passing attempt, nobody else's.
		assessments = done["sessions"][self.lessons[2]]["assessments"]
		self.assertEqual(len(assessments), 1)
		self.assertEqual(assessments[0]["type"], "quiz")
		self.assertEqual(assessments[0]["status"], "passed")
		self.assertEqual(assessments[0]["score"], 100.0)
		# The quiz sits in the lesson, so Bala's row carries it as not attempted.
		bala_quiz = partial["sessions"][self.lessons[2]]["assessments"][0]
		self.assertEqual(bala_quiz["status"], "not_attempted")
		self.assertIsNone(bala_quiz["score"])

		# Progress: only Asha's every-lesson finish carries a date, a certificate and 100%.
		self.assertEqual(done["progress"]["lessons_completed"], 3)
		self.assertEqual(done["progress"]["total_lessons"], 3)
		self.assertEqual(done["progress"]["percent"], 100)
		self.assertEqual(done["progress"]["completed_on"], self._progress_created(self.done, self.lessons[2]))
		self.assertEqual(done["progress"]["certificate"], self.certificate)
		self.assertEqual(done["progress"]["certificate_expires"], self.expiry)
		self.assertEqual(done["certificates"], [self.certificate])

		self.assertEqual(partial["progress"]["lessons_completed"], 1)
		self.assertEqual(partial["progress"]["percent"], 33)
		self.assertIsNone(partial["progress"]["completed_on"])
		self.assertIsNone(partial["progress"]["certificate"])
		self.assertEqual(partial["certificates"], [])

		self.assertEqual(idle["progress"]["lessons_completed"], 0)
		self.assertEqual(idle["progress"]["percent"], 0)
		self.assertIsNone(idle["attendance"])

	def test_rows_sort_by_name_progress_and_activity(self):
		frappe.set_user(self.admin)
		names = ["Asha Done", "Bala Partly", "Chandra Idle"]

		report = get_training_report("course", self.course, order_by="member_name")
		self.assertEqual([row["member_name"] for row in report["rows"]], names)
		report = get_training_report("course", self.course, order_by="member_name", order="desc")
		self.assertEqual([row["member_name"] for row in report["rows"]], names[::-1])

		report = get_training_report("course", self.course, order_by="progress")
		self.assertEqual([row["progress"]["percent"] for row in report["rows"]], [0, 33, 100])
		report = get_training_report("course", self.course, order_by="progress", order="desc")
		self.assertEqual([row["progress"]["percent"] for row in report["rows"]], [100, 33, 0])

		# Chandra alone has no activity at all, so ascending puts them last.
		report = get_training_report("course", self.course, order_by="last_active")
		self.assertEqual(report["rows"][-1]["member"], self.idle)

	def test_the_report_pages_without_losing_the_total(self):
		frappe.set_user(self.admin)
		report = get_training_report("course", self.course, start=0, page_length=2)
		self.assertEqual(report["total"], 3)
		self.assertEqual(len(report["rows"]), 2)
		report = get_training_report("course", self.course, start=2, page_length=2)
		self.assertEqual(report["total"], 3)
		self.assertEqual(len(report["rows"]), 1)

	def test_search_narrows_the_rows(self):
		frappe.set_user(self.admin)
		report = get_training_report("course", self.course, search="asha")
		self.assertEqual([row["member"] for row in report["rows"]], [self.done])
		self.assertEqual(report["total"], 1)

	def test_a_wrong_training_type_order_by_or_order_is_refused(self):
		frappe.set_user(self.admin)
		with self.assertRaises(frappe.ValidationError):
			get_training_report("workshop", self.course)
		with self.assertRaises(frappe.ValidationError):
			get_training_report("course", self.course, order_by="enrolled_on")
		with self.assertRaises(frappe.ValidationError):
			get_training_report("course", self.course, order_by="attendance")
		with self.assertRaises(frappe.ValidationError):
			get_training_report("course", self.course, order="down")

	def test_the_course_export_as_csv(self):
		frappe.set_user(self.admin)
		export_training_report("course", self.course, file_format="csv")
		lines = frappe.response.result[len(EXCEL_MARK) :].splitlines()
		header = [
			"Member",
			"Email",
			*self.lesson_titles,
			"Lessons done",
			"Progress (%)",
			"Completed on",
			"Certificate",
			"Expires",
		]
		self.assertEqual(self._csv_fields(lines[0]), header)

		done_on = self._progress_modified(self.done, self.lessons[2])
		self.assertEqual(len(lines), 4)
		self.assertEqual(
			self._csv_fields(lines[1]),
			[
				"Asha Done",
				self.done,
				*(
					f"Complete {_date_text(self._progress_modified(self.done, lesson))}"
					for lesson in self.lessons[:2]
				),
				f"Complete {_date_text(self._progress_modified(self.done, self.lessons[2]))} · Quiz passed 100%",
				"3",
				"100",
				_datetime_text(done_on),
				self.certificate,
				_date_text(self.expiry),
			],
		)
		self.assertEqual(frappe.response.type, "csv")
		self.assertEqual(frappe.response.doctype, f"{_slug(f'{self.course_title} session report')}.csv")

	def test_the_course_export_as_xlsx(self):
		frappe.set_user(self.admin)
		export_training_report("course", self.course)
		self.assertEqual(frappe.response.type, "binary")
		self.assertEqual(frappe.response.filename, f"{_slug(f'{self.course_title} session report')}.xlsx")
		self.assertEqual(bytes(frappe.response.filecontent)[:2], b"PK")


class TestBatchTrainingReport(TrainingReportFixture):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.setUpStaffAndOrganisations()
		cls.course = cls._build_course(f"Batch Report Course {cls.hash}")
		cls.batch = cls._create_batch(
			cls.course, instructor=cls.instructor, title=f"Report Batch {cls.hash}", evaluator=None
		).name
		frappe.db.set_value(
			"Batch Course", {"parent": cls.batch, "course": cls.course}, "title", cls.course_title
		)
		cls.past_class = cls._seed(
			"LMS Live Class",
			title=f"Kickoff {cls.hash}",
			batch_name=cls.batch,
			date=add_days(nowdate(), -3),
			time="10:00:00",
			duration=60,
		)
		cls.future_class = cls._seed(
			"LMS Live Class",
			title=f"Wrap-up {cls.hash}",
			batch_name=cls.batch,
			date=add_days(nowdate(), 5),
			time="10:00:00",
			duration=45,
		)
		cls.done = cls._student("done", "Asha", "Done", lessons=cls.lessons)
		cls.partial = cls._student("part", "Bala", "Partly", lessons=cls.lessons[:1])
		cls.idle = cls._student("idle", "Chandra", "Idle")
		for member in (cls.done, cls.partial, cls.idle):
			cls._create_batch_enrollment(member, cls.batch)
		cls._submit_quiz(cls.done)
		cls.joined_at = get_datetime(f"{add_days(nowdate(), -3)} 10:05:00")
		cls._participant(cls.past_class, cls.done, minutes=45, joined_at=cls.joined_at)

	def test_access_is_refused_without_a_stake_and_granted_to_the_stakeholders(self):
		for user in (self.outsider, self.other_admin, "Guest"):
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				frappe.set_user(user)
				get_training_report("batch", self.batch)
		for user in (self.admin, self.instructor, "Administrator"):
			with self.subTest(user=user):
				frappe.set_user(user)
				self.assertEqual(get_training_report("batch", self.batch)["total"], 3)

	def test_live_classes_come_first_and_the_lessons_carry_their_course(self):
		frappe.set_user(self.admin)
		report = get_training_report("batch", self.batch)
		self.assertEqual(report["training"], self.batch)
		self.assertEqual(report["training_type"], "batch")
		self.assertEqual(report["title"], f"Report Batch {self.hash}")
		self.assertEqual(report["courses"], [{"name": self.course, "title": self.course_title}])

		sessions = report["sessions"]
		self.assertEqual(
			[session["kind"] for session in sessions],
			["live_class", "live_class", "lesson", "lesson", "lesson"],
		)
		kickoff, wrapup = sessions[:2]
		self.assertEqual(kickoff["key"], self.past_class)
		self.assertEqual(kickoff["group"], "Live classes")
		self.assertEqual(kickoff["date"], getdate(add_days(nowdate(), -3)))
		self.assertEqual(kickoff["duration"], 60)
		self.assertTrue(kickoff["ended"])
		self.assertEqual(wrapup["key"], self.future_class)
		self.assertEqual(wrapup["duration"], 45)
		self.assertFalse(wrapup["ended"])
		self.assertEqual(
			[session["group"] for session in sessions[2:]],
			[f"{self.course_title} · Basics {self.hash}"] * 2 + [f"{self.course_title} · Checks {self.hash}"],
		)

	def test_the_class_cells_and_the_attendance_summary(self):
		frappe.set_user(self.admin)
		rows = {row["member"]: row for row in get_training_report("batch", self.batch)["rows"]}
		done, partial = rows[self.done], rows[self.partial]

		self.assertEqual(
			done["sessions"][self.past_class],
			{"status": "attended", "minutes": 45, "joined_at": self.joined_at},
		)
		self.assertEqual(
			done["sessions"][self.future_class],
			{"status": "pending", "minutes": None, "joined_at": None},
		)
		self.assertEqual(
			partial["sessions"][self.past_class],
			{"status": "absent", "minutes": None, "joined_at": None},
		)
		self.assertEqual(partial["sessions"][self.future_class]["status"], "pending")

		self.assertEqual(done["attendance"], {"held": 1, "attended": 1, "minutes": 45})
		self.assertEqual(partial["attendance"], {"held": 1, "attended": 0, "minutes": 0})
		self.assertEqual(rows[self.idle]["attendance"], {"held": 1, "attended": 0, "minutes": 0})

	def test_the_progress_is_keyed_by_course(self):
		frappe.set_user(self.instructor)
		rows = {row["member"]: row for row in get_training_report("batch", self.batch)["rows"]}
		done = rows[self.done]
		self.assertEqual(list(done["progress"]), [self.course])
		self.assertEqual(done["progress"][self.course]["percent"], 100)
		self.assertEqual(done["progress"][self.course]["lessons_completed"], 3)
		self.assertIsNotNone(done["progress"][self.course]["completed_on"])
		self.assertEqual(rows[self.partial]["progress"][self.course]["percent"], 33)

	def test_rows_sort_by_attendance_then_minutes(self):
		frappe.set_user(self.admin)
		report = get_training_report("batch", self.batch, order_by="attendance")
		self.assertEqual([row["attendance"]["attended"] for row in report["rows"]], [0, 0, 1])
		report = get_training_report("batch", self.batch, order_by="attendance", order="desc")
		self.assertEqual([row["attendance"]["attended"] for row in report["rows"]], [1, 0, 0])

	def test_a_bad_order_by_order_or_training_type_is_refused(self):
		frappe.set_user(self.admin)
		with self.assertRaises(frappe.ValidationError):
			get_training_report("batch", self.batch, order_by="certificate")
		with self.assertRaises(frappe.ValidationError):
			get_training_report("batch", self.batch, order="sideways")
		with self.assertRaises(frappe.ValidationError):
			get_training_report("seminar", self.batch)

	def test_the_batch_export_as_csv(self):
		frappe.set_user(self.admin)
		export_training_report("batch", self.batch, file_format="csv")
		lines = frappe.response.result[len(EXCEL_MARK) :].splitlines()
		self.assertEqual(len(lines), 4)

		kickoff_date = _date_text(add_days(nowdate(), -3))
		wrapup_date = _date_text(add_days(nowdate(), 5))
		header = [
			"Member",
			"Email",
			f"Kickoff {self.hash} ({kickoff_date})",
			f"Wrap-up {self.hash} ({wrapup_date})",
			*(f"{self.course_title} · {title}" for title in self.lesson_titles),
			"Sessions attended",
			"Lessons done",
			"Progress (%)",
			"Completed on",
			"Certificate",
			"Expires",
		]
		self.assertEqual(self._csv_fields(lines[0]), header)

		done_on = self._progress_modified(self.done, self.lessons[2])
		self.assertEqual(
			self._csv_fields(lines[1]),
			[
				"Asha Done",
				self.done,
				"Attended 45 of 60 min",
				"Not yet held",
				*(
					f"Complete {_date_text(self._progress_modified(self.done, lesson))}"
					for lesson in self.lessons[:2]
				),
				f"Complete {_date_text(self._progress_modified(self.done, self.lessons[2]))} · Quiz passed 100%",
				"1 of 1",
				"3",
				"100",
				_datetime_text(done_on),
				"",
				"",
			],
		)
		self.assertEqual(self._csv_fields(lines[2])[2], "Absent")
		self.assertEqual(frappe.response.type, "csv")
