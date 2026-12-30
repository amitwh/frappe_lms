"""One person's training history: what they took, finished, scored and hold.

A person reads their own. Someone in their organisation, or a Moderator, reads
it too; nobody else does.
"""

import frappe
from frappe import _
from frappe.utils import cint, today

from lms.lms.permissions import can_view_learner
from lms.lms.skills import signoffs_of
from lms.lms.team import reports_of
from lms.lms.utils import has_moderator_role


@frappe.whitelist(methods=["POST"])
def get_training_record(member: str | None = None) -> dict:
	user = frappe.session.user
	member = member or user
	if not isinstance(member, str) or user == "Guest":
		raise frappe.PermissionError
	if member != user and not (has_moderator_role() or can_view_learner(member) or member in reports_of()):
		frappe.throw(_("You cannot read this person's training record."), frappe.PermissionError)

	person = frappe.db.get_value("User", member, ["full_name", "email"], as_dict=True)
	if not person:
		frappe.throw(_("No such user."), frappe.DoesNotExistError)

	courses = _courses(member)
	certificates = _certificates(member)
	return {
		"member": member,
		"full_name": person.full_name,
		"email": person.email,
		"courses": courses,
		"certificates": certificates,
		"signoffs": signoffs_of(member),
		"totals": {
			"courses": len(courses),
			"completed": sum(1 for row in courses if row["completed_on"]),
			"video_seconds": sum(row["video_seconds"] for row in courses),
			"valid_certificates": sum(1 for row in certificates if not row["expired"]),
		},
	}


def _courses(member: str) -> list[dict]:
	enrollments = frappe.get_all(
		"LMS Enrollment",
		filters={"member": member, "member_type": "Student"},
		fields=["course", "progress", "creation", "completed_version"],
		order_by="creation asc",
	)
	names = [row.course for row in enrollments]
	if not names:
		return []
	titles = dict(frappe.get_all("LMS Course", {"name": ("in", names)}, ["name", "title"], as_list=True))
	finished, scores, watched = {}, {}, {}
	for row in frappe.get_all(
		"LMS Course Progress",
		filters={"member": member, "course": ("in", names), "status": "Complete"},
		fields=["course", "creation"],
	):
		finished[row.course] = max(finished.get(row.course) or row.creation, row.creation)
	for row in frappe.get_all(
		"LMS Quiz Submission",
		filters={"member": member, "course": ("in", names)},
		fields=["course", "quiz", "quiz_title", "percentage"],
	):
		best = scores.setdefault(row.course, {})
		if row.quiz not in best or row.percentage > best[row.quiz]["percentage"]:
			best[row.quiz] = {"title": row.quiz_title, "percentage": cint(row.percentage)}
	for row in frappe.get_all(
		"LMS Video Watch Duration",
		filters={"member": member, "course": ("in", names)},
		fields=["course", "watch_time"],
	):
		watched[row.course] = watched.get(row.course, 0) + cint(row.watch_time)

	return [
		{
			"course": row.course,
			"title": titles.get(row.course, row.course),
			"enrolled_on": str(row.creation.date()),
			"progress": cint(row.progress),
			"version": cint(row.completed_version) or None,
			"completed_on": str(finished[row.course].date())
			if cint(row.progress) >= 100 and row.course in finished
			else None,
			"quizzes": sorted(scores.get(row.course, {}).values(), key=lambda q: q["title"] or ""),
			"video_seconds": watched.get(row.course, 0),
		}
		for row in enrollments
	]


def _certificates(member: str) -> list[dict]:
	return [
		{
			"name": row.name,
			"title": row.course_title or row.batch_title,
			"issued_on": str(row.issue_date) if row.issue_date else None,
			"expires_on": str(row.expiry_date) if row.expiry_date else None,
			"expired": bool(row.expiry_date and str(row.expiry_date) < today()),
		}
		for row in frappe.get_all(
			"LMS Certificate",
			filters={"member": member, "published": 1},
			fields=["name", "course_title", "batch_title", "issue_date", "expiry_date"],
			order_by="issue_date asc",
		)
	]
