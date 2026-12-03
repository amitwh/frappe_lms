# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from lms.lms.html_sanitizer import sanitize_rich_text, to_plain_text


def require_content(value: str | None, message: str):
	"""An editor left empty still sends markup, so judge the text and images it holds."""
	if value and ("<img" in value or (to_plain_text(value) or "").strip()):
		return
	frappe.throw(message)


class LMSLessonQuestion(Document):
	"""A question asked on one lesson. Who may read, ask or remove it is decided by
	lms.lms.permissions.lesson_qa_has_permission."""

	def validate(self):
		self.question = sanitize_rich_text(self.question)
		require_content(self.question, _("Write your question before posting it."))

	def on_trash(self):
		# Runs before delete_doc's link check, so the answers that link here go first.
		for answer in frappe.get_all("LMS Lesson Answer", {"question": self.name}, pluck="name"):
			# nosemgrep: lms-unjustified-ignore-permissions - the question delete was authorised; its answers go with it
			frappe.delete_doc("LMS Lesson Answer", answer, ignore_permissions=True)
