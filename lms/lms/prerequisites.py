"""Courses a learner finishes before joining another, such as a site induction.

The rule binds a learner enrolling themselves. Staff who add someone to a course
are trusted to know why, and a purchase already paid for is never refused.
"""

import frappe
from frappe import _
from frappe.utils import today


def prerequisite_courses(course: str) -> list[str]:
	return frappe.get_all(
		"LMS Course Prerequisite",
		filters={"parent": course, "parenttype": "LMS Course"},
		order_by="idx",
		pluck="course",
	)


def has_completed(course: str, member: str) -> bool:
	"""All its lessons done, or a certificate that has not lapsed."""
	if frappe.db.exists("LMS Enrollment", {"course": course, "member": member, "progress": (">=", 100)}):
		return True
	for row in frappe.get_all(
		"LMS Certificate",
		filters={"course": course, "member": member, "published": 1},
		fields=["expiry_date"],
	):
		if not row.expiry_date or str(row.expiry_date) >= today():
			return True
	return False


def prerequisite_status(course: str, member: str | None) -> list[dict]:
	rows = []
	for name in prerequisite_courses(course):
		rows.append(
			{
				"name": name,
				"title": frappe.db.get_value("LMS Course", name, "title"),
				"completed": bool(member and member != "Guest" and has_completed(name, member)),
			}
		)
	return rows


def require_prerequisites(course: str, member: str) -> None:
	missing = [row["title"] for row in prerequisite_status(course, member) if not row["completed"]]
	if missing:
		frappe.throw(
			_("Finish these courses first: {0}").format(", ".join(missing)),
			frappe.ValidationError,
			title=_("Prerequisites not met"),
		)


def validate_prerequisites(course) -> None:
	"""No course may require itself, directly or round a loop."""
	chosen = [row.course for row in course.get("prerequisites") or []]
	if len(chosen) != len(set(chosen)):
		frappe.throw(_("A course is listed twice in the prerequisites."))
	seen, queue = set(), list(chosen)
	while queue:
		name = queue.pop()
		if name == course.name:
			frappe.throw(_("These prerequisites would require the course itself, so nobody could start it."))
		if name not in seen:
			seen.add(name)
			queue.extend(prerequisite_courses(name))
