"""Practical tasks an assessor watches a learner do, and signs for.

A course lists its tasks. The course's staff, the learner's organisation Admin
or their line manager records each assessment. Records are never edited: a
second look is a second record.
"""

import json

import frappe
from frappe import _
from frappe.utils import now_datetime

from lms.lms.permissions import administered_learners, can_author_course, can_manage_learner
from lms.lms.team import reports_of

MAX_TASKS = 40
IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp")


def can_assess_someone(course: str) -> bool:
	"""Whether to offer the assessment page at all: its author, or someone with
	at least one person enrolled whom they may assess."""
	user = frappe.session.user
	if user == "Guest":
		return False
	if can_author_course(course):
		return True
	mine = (set(administered_learners(user)) | reports_of()) - {user}
	return bool(mine) and bool(
		frappe.db.exists("LMS Enrollment", {"course": course, "member": ("in", list(mine))})
	)


def may_assess(course: str, member: str) -> bool:
	"""Never oneself, whatever else one is."""
	if member == frappe.session.user:
		return False
	return can_author_course(course) or can_manage_learner(member) or member in reports_of()


def _tasks(course: str) -> list[dict]:
	return frappe.get_all(
		"LMS Skill Item",
		filters={"parent": course, "parenttype": "LMS Course"},
		fields=["name", "task"],
		order_by="idx",
	)


@frappe.whitelist(methods=["POST"])
def set_skill_tasks(course: str, tasks: list | str) -> list[dict]:
	if not can_author_course(course):
		frappe.throw(_("You cannot change this course's tasks."), frappe.PermissionError)
	rows = [str(task).strip() for task in frappe.parse_json(tasks) or [] if str(task).strip()]
	if len(rows) > MAX_TASKS:
		frappe.throw(_("A checklist has at most {0} tasks.").format(MAX_TASKS))
	doc = frappe.get_doc("LMS Course", course)
	doc.set("skill_tasks", [{"task": task} for task in rows])
	doc.flags.ignore_mandatory = True
	doc.save(ignore_permissions=True)  # nosemgrep: lms-unjustified-ignore-permissions - authorised above
	return _tasks(course)


@frappe.whitelist(methods=["POST"])
def get_assessment(course: str) -> dict:
	"""The tasks, and the enrolled learners the caller may assess."""
	enrolled = frappe.get_all(
		"LMS Enrollment",
		{"course": course, "member_type": "Student"},
		["member", "member_name"],
		order_by="member_name",
	)
	learners = [row for row in enrolled if may_assess(course, row.member)]
	author = can_author_course(course)
	if not (author or learners):
		frappe.throw(_("There is nobody here you may assess."), frappe.PermissionError)
	latest = {}
	for row in frappe.get_all(
		"LMS Skill Signoff",
		{"course": course, "member": ("in", [r.member for r in learners] or [""])},
		["member", "result", "assessed_on"],
		order_by="assessed_on asc",
	):
		latest[row.member] = {"result": row.result, "assessed_on": str(row.assessed_on.date())}
	for row in learners:
		row["latest"] = latest.get(row.member)
	return {"tasks": _tasks(course), "learners": learners, "can_edit_tasks": author}


@frappe.whitelist(methods=["POST"])
def record_signoff(
	course: str, member: str, done: list | str, note: str | None = None, evidence: str | None = None
) -> dict:
	if not may_assess(course, member):
		frappe.throw(_("You cannot assess this person on this course."), frappe.PermissionError)
	if not frappe.db.exists("LMS Enrollment", {"course": course, "member": member}):
		frappe.throw(_("This person is not enrolled in the course."))
	tasks = _tasks(course)
	if not tasks:
		frappe.throw(_("This course has no practical tasks to assess."))
	ticked = set(frappe.parse_json(done) or [])
	assessed = [{"task": row.task, "done": row.name in ticked} for row in tasks]
	if evidence:
		# Only a private image the assessor uploaded themselves.
		if not str(evidence).lower().endswith(IMAGE_TYPES) or not frappe.db.exists(
			"File", {"file_url": evidence, "owner": frappe.session.user, "is_private": 1}
		):
			frappe.throw(_("Attach a photo you have uploaded."))
	doc = frappe.get_doc(
		{
			"doctype": "LMS Skill Signoff",
			"course": course,
			"member": member,
			"assessor": frappe.session.user,
			"assessed_on": now_datetime(),
			# Every task seen, or it is not yet a pass.
			"result": "Competent" if all(row["done"] for row in assessed) else "Not yet competent",
			"tasks": json.dumps(assessed, ensure_ascii=False),
			"note": (note or "").strip()[:1000],
			"evidence": evidence,
		}
	)
	doc.insert(ignore_permissions=True)  # nosemgrep: lms-unjustified-ignore-permissions - authorised above
	return {"result": doc.result}


def signoffs_of(member: str) -> list[dict]:
	rows = frappe.get_all(
		"LMS Skill Signoff",
		{"member": member},
		["course", "assessor", "assessed_on", "result", "tasks", "note"],
		order_by="assessed_on desc",
	)
	return [
		{
			"course": frappe.db.get_value("LMS Course", row.course, "title") or row.course,
			"assessor": frappe.db.get_value("User", row.assessor, "full_name") or row.assessor,
			"assessed_on": str(row.assessed_on.date()),
			"result": row.result,
			"tasks": frappe.parse_json(row.tasks) or [],
			"note": row.note,
		}
		for row in rows
	]
