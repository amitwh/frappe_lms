"""A course's feedback survey: its questions, each learner's one answer, and the totals."""

import json

import frappe
from frappe import _

from lms.lms.permissions import can_author_course, can_manage_organisation

KINDS = ("Rating", "Yes or No", "Text")
MAX_QUESTIONS = 20
MAX_TEXT = 2000


def _is_staff(course: str) -> bool:
	return can_author_course(course) or can_manage_organisation(course, user=frappe.session.user)


def _questions(course: str) -> list[dict]:
	return frappe.get_all(
		"LMS Survey Question",
		filters={"parent": course, "parenttype": "LMS Course"},
		fields=["name", "question", "kind"],
		order_by="idx",
	)


def _may_answer(course: str) -> bool:
	"""An enrolled learner who has finished the course."""
	return bool(
		frappe.db.exists(
			"LMS Enrollment",
			{"course": course, "member": frappe.session.user, "progress": (">=", 100)},
		)
	)


@frappe.whitelist(methods=["POST"])
def get_survey(course: str) -> dict:
	answered = bool(
		frappe.db.exists("LMS Survey Response", {"course": course, "member": frappe.session.user})
	)
	open_to_me = _may_answer(course)
	staff = _is_staff(course)
	return {
		"questions": _questions(course) if open_to_me or staff else [],
		"can_answer": open_to_me and not answered,
		"answered": answered,
		"is_staff": staff,
	}


@frappe.whitelist(methods=["POST"])
def set_survey_questions(course: str, questions: list | str) -> list[dict]:
	if not _is_staff(course):
		frappe.throw(_("You cannot change this course's survey."), frappe.PermissionError)
	rows = frappe.parse_json(questions)
	if not isinstance(rows, list) or len(rows) > MAX_QUESTIONS:
		frappe.throw(_("A survey has at most {0} questions.").format(MAX_QUESTIONS))
	doc = frappe.get_doc("LMS Course", course)
	# A kept question keeps its name, so the answers already given stay attached to it.
	existing = {row.name: row for row in doc.survey_questions}
	kept = []
	for row in rows:
		text = str(row.get("question") or "").strip()
		kind = row.get("kind")
		if not text:
			continue
		if kind not in KINDS:
			frappe.throw(_("Unknown kind of question."))
		child = existing.get(row.get("name"))
		if child:
			child.question, child.kind = text, kind
		kept.append(child or {"question": text, "kind": kind})
	doc.set("survey_questions", [])
	for row in kept:
		doc.append("survey_questions", row)
	doc.flags.ignore_mandatory = True
	doc.save(ignore_permissions=True)  # nosemgrep: lms-unjustified-ignore-permissions - authorised above
	return _questions(course)


@frappe.whitelist(methods=["POST"])
def submit_survey(course: str, answers: dict | str) -> None:
	if not _may_answer(course):
		frappe.throw(_("The survey opens once you have finished the course."), frappe.PermissionError)
	# Locked so two submissions from one person cannot both find no answer yet.
	frappe.db.get_value("LMS Course", course, "name", for_update=True)
	if frappe.db.exists("LMS Survey Response", {"course": course, "member": frappe.session.user}):
		frappe.throw(_("You have already answered this survey."))
	given = frappe.parse_json(answers)
	cleaned = {}
	for question in _questions(course):
		value = given.get(question.name) if isinstance(given, dict) else None
		if question.kind == "Rating" and value in (1, 2, 3, 4, 5):
			cleaned[question.name] = value
		elif question.kind == "Yes or No" and value in ("Yes", "No"):
			cleaned[question.name] = value
		elif question.kind == "Text" and isinstance(value, str) and value.strip():
			cleaned[question.name] = value.strip()[:MAX_TEXT]
	if not cleaned:
		frappe.throw(_("Answer at least one question."))
	frappe.get_doc(
		{
			"doctype": "LMS Survey Response",
			"course": course,
			"member": frappe.session.user,
			"answers": json.dumps(cleaned),
		}
	).insert(ignore_permissions=True)  # nosemgrep: lms-unjustified-ignore-permissions - authorised above


@frappe.whitelist(methods=["POST"])
def get_survey_results(course: str) -> dict:
	"""Totals and comments, without who said what."""
	if not _is_staff(course):
		frappe.throw(_("You cannot read this course's survey."), frappe.PermissionError)
	responses = [
		frappe.parse_json(row) or {}
		for row in frappe.get_all("LMS Survey Response", {"course": course}, pluck="answers")
	]
	questions = []
	for question in _questions(course):
		values = [r[question.name] for r in responses if question.name in r]
		row = {"question": question.question, "kind": question.kind, "answers": len(values)}
		if question.kind == "Rating":
			row["average"] = round(sum(values) / len(values), 1) if values else None
		elif question.kind == "Yes or No":
			row["yes"] = values.count("Yes")
		else:
			row["comments"] = sorted(values)
		questions.append(row)
	return {"responses": len(responses), "questions": questions}
