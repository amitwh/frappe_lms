# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt
"""Attendance for a course's live sessions.

A course author marks who came to each session; the record is what a client's
audit or a training record asks for. A session is addressed by `session_id`,
the stable key the child row gets on its first save, so moving a session's date
does not lose the marks already made.

Marking is a staff action: the caller must be able to modify the course. A
learner may read only their own attendance.
"""

import json

import frappe
from frappe import _
from frappe.utils import now_datetime

from lms.lms.permissions import can_author_course

STATUSES = ("Present", "Absent", "Late", "Excused")


@frappe.whitelist(methods=["POST"])
def get_session_attendance(course: str, session_id: str) -> dict:
	"""Every enrolled learner with their mark, or blank where none was made."""
	_require_course_staff(course)
	session = _session(course, session_id)
	marks = {
		row.member: row.status
		for row in frappe.get_all(
			"LMS Session Attendance",
			filters={"course": course, "session_id": session_id},
			fields=["member", "status"],
		)
	}
	rows = []
	for enrollment in frappe.get_all(
		"LMS Enrollment",
		filters={"course": course},
		fields=["member"],
		order_by="creation asc",
	):
		rows.append(
			{
				"member": enrollment.member,
				"member_name": frappe.db.get_value("User", enrollment.member, "full_name")
				or enrollment.member,
				"status": marks.get(enrollment.member, ""),
			}
		)
	return {
		"session": {
			"session_id": session.session_id,
			"title": session.title,
			"date": session.session_date,
			"start_time": session.start_time,
		},
		"rows": rows,
		"statuses": list(STATUSES),
	}


@frappe.whitelist(methods=["POST"])
def mark_session_attendance(course: str, session_id: str, rows) -> dict:
	"""Save one mark per learner; a learner missing from `rows` is left alone."""
	_require_course_staff(course)
	session = _session(course, session_id)
	rows = _validated_rows(course, rows)

	saved = 0
	for row in rows:
		member, status = row["member"], row["status"]
		name = frappe.db.get_value(
			"LMS Session Attendance",
			{"course": course, "session_id": session_id, "member": member},
		)
		values = {
			"course": course,
			"session_id": session_id,
			"session_date": session.session_date,
			"session_title": session.title,
			"member": member,
			"member_name": frappe.db.get_value("User", member, "full_name") or member,
			"status": status,
			"marked_by": frappe.session.user,
			"marked_on": now_datetime(),
		}
		if name:
			frappe.db.set_value("LMS Session Attendance", name, values)
		else:
			frappe.get_doc({"doctype": "LMS Session Attendance", **values}).insert(
				ignore_permissions=True
			)  # nosemgrep: lms-unjustified-ignore-permissions - the endpoint authorised the caller through can_author_course; the doctype has no desk DocPerm for instructors
		saved += 1

	frappe.get_doc(
		{
			"doctype": "Activity Log",
			"user": frappe.session.user,
			"status": "Success",
			"subject": _("Attendance saved for {0} ({1}): {2} learners").format(session.title, course, saved),
		}
	).insert(ignore_permissions=True)

	return {"saved": saved, "session_id": session_id}


@frappe.whitelist(methods=["POST"])
def get_my_attendance(course: str) -> list[dict]:
	"""The caller's own attendance for a course, newest session first."""
	self_user = frappe.session.user
	if self_user == "Guest":
		frappe.throw(_("Sign in to see your attendance."), frappe.PermissionError)
	if not frappe.db.exists("LMS Enrollment", {"member": self_user, "course": course}):
		return []
	return frappe.get_all(
		"LMS Session Attendance",
		filters={"course": course, "member": self_user},
		fields=["session_id", "session_date", "session_title", "status"],
		order_by="session_date desc",
	)


def _session(course: str, session_id: str):
	doc = frappe.get_doc("LMS Course", course)
	for row in doc.sessions:
		if row.session_id == session_id:
			return row
	frappe.throw(
		_("This course has no session with that id."),
		frappe.ValidationError,
	)


def _validated_rows(course: str, rows) -> list[dict]:
	if isinstance(rows, str):
		try:
			rows = json.loads(rows)
		except ValueError:
			frappe.throw(_("The attendance list is not readable."), frappe.ValidationError)
	if not isinstance(rows, list):
		frappe.throw(_("The attendance list is not readable."), frappe.ValidationError)

	cleaned = []
	for row in rows:
		if not isinstance(row, dict):
			continue
		member, status = row.get("member"), row.get("status")
		if not member:
			continue
		if status not in STATUSES:
			frappe.throw(
				_("Status must be one of {0}.").format(", ".join(STATUSES)),
				frappe.ValidationError,
			)
		if not frappe.db.exists("LMS Enrollment", {"member": member, "course": course}):
			frappe.throw(
				_("{0} is not enrolled in this course.").format(member),
				frappe.ValidationError,
			)
		cleaned.append({"member": member, "status": status})
	return cleaned


def _require_course_staff(course: str) -> None:
	if not can_author_course(course):
		frappe.throw(
			_("Only this course's instructors and Moderators may mark attendance."),
			frappe.PermissionError,
		)
