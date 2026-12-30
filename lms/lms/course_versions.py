"""Which version of a course someone was trained on, and what it contained.

A completion is stamped with the course's version at that moment, and every
version anyone completed, or that was published, keeps its lessons as they were.
"""

import json

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from lms.lms.permissions import can_author_course, can_manage_organisation


def _require_staff(course: str) -> None:
	if not (can_author_course(course) or can_manage_organisation(course, user=frappe.session.user)):
		frappe.throw(_("You cannot read or publish this course's versions."), frappe.PermissionError)


def _lessons(course: str) -> list[dict]:
	chapters = frappe.get_all("Chapter Reference", {"parent": course}, order_by="idx", pluck="chapter")
	lessons = []
	for chapter in chapters:
		title = frappe.db.get_value("Course Chapter", chapter, "title")
		for name in frappe.get_all("Lesson Reference", {"parent": chapter}, order_by="idx", pluck="lesson"):
			row = frappe.db.get_value("Course Lesson", name, ["title", "content", "body"], as_dict=True)
			if row:
				lessons.append(
					{
						"chapter": title,
						"lesson": row.title,
						"content": row.content or row.body or "",
					}
				)
	return lessons


def _current(course: str) -> int:
	return cint(frappe.db.get_value("LMS Course", course, "version")) or 1


def ensure_snapshot(course: str, version: int, note: str = "") -> str:
	"""Keep the lessons of `version` once; later edits do not rewrite history."""
	existing = frappe.db.exists("LMS Course Version", {"course": course, "version": version})
	if existing:
		return existing
	doc = frappe.get_doc(
		{
			"doctype": "LMS Course Version",
			"course": course,
			"version": version,
			"released_on": now_datetime(),
			"released_by": frappe.session.user,
			"note": note,
			"snapshot": json.dumps(_lessons(course), ensure_ascii=False),
		}
	)
	# nosemgrep: lms-unjustified-ignore-permissions - a record the system keeps of its own content
	doc.insert(ignore_permissions=True)
	return doc.name


def stamp_completion(enrollment: str, course: str) -> None:
	"""Record the version a learner finished. The first completion stands."""
	if frappe.db.get_value("LMS Enrollment", enrollment, "completed_on"):
		return
	version = _current(course)
	ensure_snapshot(course, version)
	frappe.db.set_value(
		"LMS Enrollment",
		enrollment,
		{"completed_version": version, "completed_on": now_datetime()},
		update_modified=False,
	)


@frappe.whitelist(methods=["POST"])
def publish_version(course: str, note: str) -> dict:
	"""The lessons as they stand become a new version; completions from now on carry it."""
	_require_staff(course)
	note = (note or "").strip()
	if not note:
		frappe.throw(_("Say what changed, so the record explains itself later."))
	# Locked so two publications cannot take the same number.
	frappe.db.get_value("LMS Course", course, "name", for_update=True)
	# The version being replaced is kept too, if nobody completing it has done so yet.
	version = _current(course) + 1
	frappe.db.set_value("LMS Course", course, "version", version)
	ensure_snapshot(course, version, note[:500])
	return {"version": version}


@frappe.whitelist(methods=["POST"])
def get_versions(course: str) -> dict:
	_require_staff(course)
	return {
		"current": _current(course),
		"history": frappe.get_all(
			"LMS Course Version",
			{"course": course},
			["name", "version", "released_on", "released_by", "note"],
			order_by="version desc",
		),
	}


@frappe.whitelist(methods=["POST"])
def get_version_lessons(course: str, version: int) -> list[dict]:
	_require_staff(course)
	snapshot = frappe.db.get_value(
		"LMS Course Version", {"course": course, "version": cint(version)}, "snapshot"
	)
	if snapshot is None:
		frappe.throw(_("That version was never recorded."), frappe.DoesNotExistError)
	return json.loads(snapshot or "[]")
