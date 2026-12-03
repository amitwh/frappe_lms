# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Integration tests for lesson Q&A (bench/CI only): who may ask, answer, read and
accept, the single-accepted-answer rule, the answer notification, and that no login
email leaves the read API."""

import json
from unittest.mock import patch

import frappe
from frappe.utils import add_days, now_datetime

from lms.lms.api_lesson_qa import (
	create_answer,
	create_question,
	get_questions_for_lesson,
	toggle_accepted,
)
from lms.lms.permissions import can_access_lesson_qa, can_moderate_lesson_qa
from lms.lms.test_helpers import BaseTestUtils

NOTIFY = "lms.lms.doctype.lms_lesson_answer.lms_lesson_answer.make_notification_logs"


class LessonQATestUtils(BaseTestUtils):
	"""A published course with one lesson, its instructor, two enrolled learners,
	an outsider and a Moderator."""

	def setUp(self):
		super().setUp()
		self.instructor = self._create_user(
			"instructor-qa@example.com", "Ira", "Instructor", ["Course Creator"]
		)
		self.asker = self._create_user("asker-qa@example.com", "Asha", "Asker", ["LMS Student"])
		self.peer = self._create_user("peer-qa@example.com", "Pavan", "Peer", ["LMS Student"])
		self.outsider = self._create_user("outsider-qa@example.com", "Omar", "Outsider", ["LMS Student"])
		self.moderator = self._create_user("moderator-qa@example.com", "Mona", "Moderator", ["Moderator"])
		self._require_no_moderators(
			self.instructor.email, self.asker.email, self.peer.email, self.outsider.email
		)

		self.course = self._create_course(title="Lesson QA Course", instructor=self.instructor.email)
		self.chapter = self._create_chapter("Lesson QA Chapter", self.course.name)
		self.lesson = self._create_lesson("Lesson QA Lesson", self.chapter.name, self.course.name)
		self._create_enrollment(self.asker.email, self.course.name)
		self._create_enrollment(self.peer.email, self.course.name)

	def _ask(self, user=None, text="<p>Why does the slump drop?</p>"):
		frappe.set_user(user or self.asker.email)
		return create_question(self.lesson.name, text)

	def _answer(self, question, user=None, text="<p>Check the admixture dose.</p>"):
		frappe.set_user(user or self.peer.email)
		return create_answer(question, text)

	def _accepted(self, answer):
		return frappe.db.get_value("LMS Lesson Answer", answer, "accepted")


class TestLessonQAAccess(LessonQATestUtils):
	def test_enrolled_learners_ask_and_answer(self):
		question = self._ask()
		answer = self._answer(question)

		row = frappe.db.get_value("LMS Lesson Question", question, ["course", "owner"], as_dict=True)
		self.assertEqual(row.course, self.course.name)
		self.assertEqual(row.owner, self.asker.email)
		self.assertEqual(frappe.db.get_value("LMS Lesson Answer", answer, "question"), question)

	def test_non_enrolled_user_is_refused_everywhere(self):
		question = self._ask()
		frappe.set_user(self.outsider.email)

		with self.assertRaises(frappe.PermissionError):
			create_question(self.lesson.name, "<p>Let me in</p>")
		with self.assertRaises(frappe.PermissionError):
			create_answer(question, "<p>Let me in</p>")
		with self.assertRaises(frappe.PermissionError):
			get_questions_for_lesson(self.lesson.name)

	def test_generic_document_api_refuses_a_non_enrolled_user(self):
		question = self._ask()
		frappe.set_user(self.outsider.email)

		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{"doctype": "LMS Lesson Question", "lesson": self.lesson.name, "question": "<p>x</p>"}
			).insert()
		self.assertFalse(frappe.has_permission("LMS Lesson Question", "read", doc=question))
		self.assertEqual(frappe.get_list("LMS Lesson Question", {"lesson": self.lesson.name}), [])

	def test_guest_and_unknown_lesson_are_refused(self):
		self.assertFalse(can_access_lesson_qa(self.lesson.name, user="Guest"))
		self.assertFalse(can_access_lesson_qa("", user=self.asker.email))
		frappe.set_user(self.asker.email)
		with self.assertRaises(frappe.PermissionError):
			get_questions_for_lesson("no-such-lesson")
		with self.assertRaises(frappe.PermissionError):
			create_answer("", "<p>x</p>")

	def test_expired_enrollment_is_refused(self):
		frappe.db.set_value(
			"LMS Enrollment",
			{"course": self.course.name, "member": self.asker.email},
			"access_until",
			add_days(now_datetime(), -1),
		)

		with self.assertRaises(frappe.PermissionError):
			self._ask()

	def test_preview_lesson_does_not_open_its_discussion(self):
		frappe.db.set_value("Course Lesson", self.lesson.name, "include_in_preview", 1)

		self.assertFalse(can_access_lesson_qa(self.lesson.name, user=self.outsider.email))

	def test_instructor_and_moderator_take_part_without_enrolling(self):
		for user in (self.instructor.email, self.moderator.email):
			with self.subTest(user=user):
				self.assertTrue(can_access_lesson_qa(self.lesson.name, user=user))
				self.assertTrue(can_moderate_lesson_qa(self.lesson.name, user=user))
		self.assertFalse(can_moderate_lesson_qa(self.lesson.name, user=self.asker.email))

	def test_empty_markup_is_not_a_question(self):
		frappe.set_user(self.asker.email)
		with self.assertRaises(frappe.ValidationError):
			create_question(self.lesson.name, "<p>&nbsp;</p>")

	def test_script_is_stripped_before_storage(self):
		question = self._ask(text="<p>Safe</p><script>alert(1)</script>")

		stored = frappe.db.get_value("LMS Lesson Question", question, "question")
		self.assertIn("Safe", stored)
		self.assertNotIn("<script", stored)


class TestAcceptedAnswer(LessonQATestUtils):
	def test_only_instructor_or_moderator_toggles_acceptance(self):
		question = self._ask()
		answer = self._answer(question)

		# The question's own author may not accept, and neither may the answerer.
		for user in (self.asker.email, self.peer.email, self.outsider.email):
			with self.subTest(user=user):
				frappe.set_user(user)
				with self.assertRaises(frappe.PermissionError):
					toggle_accepted(answer)
		self.assertEqual(self._accepted(answer), 0)

		frappe.set_user(self.instructor.email)
		self.assertEqual(toggle_accepted(answer), 1)
		frappe.set_user(self.moderator.email)
		self.assertEqual(toggle_accepted(answer), 0)

	def test_a_learner_cannot_insert_an_already_accepted_answer(self):
		question = self._ask()
		frappe.set_user(self.peer.email)

		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "LMS Lesson Answer",
					"question": question,
					"answer": "<p>Mine</p>",
					"accepted": 1,
				}
			).insert()

	def test_accepting_one_answer_unaccepts_the_others(self):
		question = self._ask()
		first = self._answer(question, text="<p>First</p>")
		second = self._answer(question, text="<p>Second</p>")
		other_question = self._ask(text="<p>Another question</p>")
		elsewhere = self._answer(other_question)

		frappe.set_user(self.instructor.email)
		toggle_accepted(elsewhere)
		toggle_accepted(first)
		toggle_accepted(second)

		self.assertEqual(self._accepted(first), 0)
		self.assertEqual(self._accepted(second), 1)
		# Another question's accepted answer is not touched.
		self.assertEqual(self._accepted(elsewhere), 1)


class TestAnswerNotification(LessonQATestUtils):
	def test_answer_notifies_the_question_author(self):
		question = self._ask()

		with patch(NOTIFY) as notify:
			self._answer(question)

		notify.assert_called_once()
		notification, users = notify.call_args.args
		self.assertEqual(users, [self.asker.email])
		self.assertEqual(notification.from_user, self.peer.email)
		self.assertEqual(notification.document_name, self.lesson.name)
		self.assertIn(f"courses/{self.course.name}/learn/", notification.link)

	def test_answering_your_own_question_is_silent(self):
		question = self._ask()

		with patch(NOTIFY) as notify:
			self._answer(question, user=self.asker.email)

		notify.assert_not_called()

	def test_an_author_who_lost_access_is_not_sent_the_answer(self):
		question = self._ask()
		frappe.set_user("Administrator")
		frappe.db.delete("LMS Enrollment", {"course": self.course.name, "member": self.asker.email})

		with patch(NOTIFY) as notify:
			self._answer(question)

		notify.assert_not_called()


class TestQuestionsForLesson(LessonQATestUtils):
	def test_returns_names_and_answers_but_no_emails(self):
		question = self._ask()
		first = self._answer(question, text="<p>First</p>")
		second = self._answer(question, user=self.instructor.email, text="<p>Second</p>")
		frappe.set_user(self.instructor.email)
		toggle_accepted(second)

		frappe.set_user(self.asker.email)
		data = get_questions_for_lesson(self.lesson.name)

		self.assertFalse(data["can_accept"])
		(row,) = data["questions"]
		self.assertEqual(row["name"], question)
		self.assertEqual(row["author_name"], "Asha Asker")
		# The accepted answer leads.
		self.assertEqual([a["name"] for a in row["answers"]], [second, first])
		self.assertEqual(row["answers"][0]["author_name"], "Ira Instructor")
		self.assertTrue(row["answers"][0]["accepted"])
		self.assertNotIn("@", json.dumps(data, default=str))

	def test_a_name_holding_an_email_is_replaced(self):
		self._ask()
		frappe.set_user("Administrator")
		frappe.db.set_value("User", self.asker.email, "full_name", self.asker.email)

		frappe.set_user(self.peer.email)
		data = get_questions_for_lesson(self.lesson.name)

		self.assertEqual(data["questions"][0]["author_name"], "Member")
		self.assertNotIn("@", json.dumps(data, default=str))

	def test_moderating_viewer_is_told_they_may_accept(self):
		frappe.set_user(self.instructor.email)

		self.assertEqual(get_questions_for_lesson(self.lesson.name), {"can_accept": True, "questions": []})


class TestLessonQADeletion(LessonQATestUtils):
	def test_deleting_the_lesson_takes_its_discussion(self):
		question = self._ask()
		answer = self._answer(question)
		frappe.set_user("Administrator")

		frappe.delete_doc("Course Lesson", self.lesson.name)

		self.assertFalse(frappe.db.exists("LMS Lesson Question", question))
		self.assertFalse(frappe.db.exists("LMS Lesson Answer", answer))
