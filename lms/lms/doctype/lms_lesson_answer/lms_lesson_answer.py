# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import make_notification_logs
from frappe.model.document import Document
from frappe.utils import cint, escape_html, get_fullname

from lms.lms.doctype.lms_lesson_question.lms_lesson_question import require_content
from lms.lms.html_sanitizer import sanitize_rich_text
from lms.lms.permissions import can_access_lesson_qa, can_moderate_lesson_qa, resolve_lesson_course
from lms.lms.utils import get_lesson_index, get_lesson_url


class LMSLessonAnswer(Document):
	"""An answer to a lesson question. At most one answer per question is accepted, and
	only a moderator of the lesson decides which."""

	def validate(self):
		self.answer = sanitize_rich_text(self.answer)
		require_content(self.answer, _("Write your answer before posting it."))
		self.validate_acceptance_change()
		self.keep_single_accepted()

	def after_insert(self):
		self.notify_question_author()

	def validate_acceptance_change(self):
		"""Held here so the generic document API cannot go round toggle_accepted."""
		stored = 0 if self.is_new() else cint(frappe.db.get_value(self.doctype, self.name, "accepted"))
		if cint(self.accepted) == stored:
			return
		lesson = frappe.db.get_value("LMS Lesson Question", self.question, "lesson")
		if not can_moderate_lesson_qa(lesson):
			frappe.throw(
				_("Only the course instructor or a Moderator can accept an answer."), frappe.PermissionError
			)

	def keep_single_accepted(self):
		if not cint(self.accepted):
			return
		# Lock the question so two answers accepted at once cannot both stand.
		frappe.db.get_value("LMS Lesson Question", self.question, "name", for_update=True)
		frappe.db.set_value(
			"LMS Lesson Answer",
			{"question": self.question, "name": ("!=", self.name), "accepted": 1},
			"accepted",
			0,
		)

	def notify_question_author(self):
		"""A Notification Log for whoever asked; its on_change hook pushes it to their
		open session (lms.lms.utils.publish_notifications)."""
		question = frappe.db.get_value(
			"LMS Lesson Question", self.question, ["owner", "lesson"], as_dict=True
		)
		# The notification carries the answer, so an author who has since lost access
		# to the lesson is not sent one.
		if question.owner == self.owner or not can_access_lesson_qa(question.lesson, user=question.owner):
			return

		title = frappe.db.get_value("Course Lesson", question.lesson, "title")
		course = resolve_lesson_course(question.lesson)
		notification = frappe._dict(
			{
				"subject": _("{0} answered your question in {1}").format(
					frappe.bold(escape_html(get_fullname(self.owner))), frappe.bold(escape_html(title))
				),
				"email_content": self.answer,
				"document_type": "Course Lesson",
				"document_name": question.lesson,
				"from_user": self.owner,
				"type": "Alert",
				"link": get_lesson_url(course, get_lesson_index(question.lesson)),
			}
		)
		make_notification_logs(notification, [question.owner])
