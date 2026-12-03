# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Whitelisted API for lesson Q&A.

Every method decides entitlement through lms.lms.permissions before touching a row:
``can_access_lesson_qa`` to read and post, ``can_moderate_lesson_qa`` to accept. A
missing lesson, question or answer is refused exactly like a forbidden one, so the
answers do not reveal which names exist. Authors are named, never identified by their
login email.
"""

import frappe
from frappe import _
from frappe.utils import cint

from lms.lms.permissions import can_access_lesson_qa, can_moderate_lesson_qa


def _require_access(lesson: str | None):
	if not can_access_lesson_qa(lesson):
		frappe.throw(
			_("You do not have permission to open the discussion for this lesson."), frappe.PermissionError
		)


def _lesson_of_question(question: str | None) -> str | None:
	# An empty name would reach get_value as no filter at all.
	return frappe.db.get_value("LMS Lesson Question", question, "lesson") if question else None


@frappe.whitelist(methods=["POST"])
def create_question(lesson: str, question: str) -> str:
	"""Ask a question on a lesson; returns the new question's name."""
	_require_access(lesson)
	doc = frappe.get_doc({"doctype": "LMS Lesson Question", "lesson": lesson, "question": question})
	# nosemgrep: lms-unjustified-ignore-permissions - _require_access above is the authorization; a course instructor may hold neither DocPerm role
	doc.insert(ignore_permissions=True)
	return doc.name


@frappe.whitelist(methods=["POST"])
def create_answer(question: str, answer: str) -> str:
	"""Answer a question; returns the new answer's name."""
	_require_access(_lesson_of_question(question))
	doc = frappe.get_doc({"doctype": "LMS Lesson Answer", "question": question, "answer": answer})
	# nosemgrep: lms-unjustified-ignore-permissions - _require_access above is the authorization; a course instructor may hold neither DocPerm role
	doc.insert(ignore_permissions=True)
	return doc.name


@frappe.whitelist(methods=["POST"])
def toggle_accepted(answer: str) -> int:
	"""Accept an answer, or withdraw its acceptance; returns the new flag."""
	question = frappe.db.get_value("LMS Lesson Answer", answer, "question") if answer else None
	if not can_moderate_lesson_qa(_lesson_of_question(question)):
		frappe.throw(
			_("Only the course instructor or a Moderator can accept an answer."), frappe.PermissionError
		)

	# Concurrent accepts queue on the question; the locking read of the answer then sees
	# what the one before committed rather than this transaction's snapshot.
	frappe.db.get_value("LMS Lesson Question", question, "name", for_update=True)
	doc = frappe.get_doc("LMS Lesson Answer", answer, for_update=True)
	doc.accepted = 0 if cint(doc.accepted) else 1
	# nosemgrep: lms-unjustified-ignore-permissions - can_moderate_lesson_qa above is the authorization
	doc.save(ignore_permissions=True)
	return doc.accepted


@frappe.whitelist()
def get_questions_for_lesson(lesson: str) -> dict:
	"""A lesson's questions, newest first, each with its answers (accepted one first,
	then oldest first), plus whether the caller may accept answers."""
	_require_access(lesson)

	questions = frappe.get_all(
		"LMS Lesson Question",
		filters={"lesson": lesson},
		fields=["name", "question", "owner", "creation"],
		order_by="creation desc",
	)
	answers = []
	if questions:
		answers = frappe.get_all(
			"LMS Lesson Answer",
			filters={"question": ("in", [row.name for row in questions])},
			fields=["name", "question", "answer", "accepted", "owner", "creation"],
			order_by="accepted desc, creation asc",
		)

	names = _author_names({row.owner for row in [*questions, *answers]})
	answers_by_question = {}
	for row in answers:
		answers_by_question.setdefault(row.question, []).append(
			{
				"name": row.name,
				"answer": row.answer,
				"accepted": row.accepted,
				"creation": row.creation,
				"author_name": names.get(row.owner) or _("Member"),
			}
		)

	return {
		"can_accept": can_moderate_lesson_qa(lesson),
		"questions": [
			{
				"name": row.name,
				"question": row.question,
				"creation": row.creation,
				"author_name": names.get(row.owner) or _("Member"),
				"answers": answers_by_question.get(row.name, []),
			}
			for row in questions
		],
	}


def _author_names(users: set) -> dict:
	"""``{user: full name}``, leaving out any name that is itself an email address."""
	if not users:
		return {}
	rows = frappe.get_all("User", filters={"name": ("in", list(users))}, fields=["name", "full_name"])
	return {row.name: row.full_name for row in rows if row.full_name and "@" not in row.full_name}
