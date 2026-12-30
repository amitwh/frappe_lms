# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""The organisation dashboard: every member against every course the organisation owns.

Where the course dashboard answers "where is each of my students in this course?",
this one answers the sponsor's question "where is each of my people?" across all
their courses at once, with the counts, the certificates and the export behind it.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, getdate, now_datetime
from pypika import functions as fn

from lms.lms.dashboard.common import (
	INACTIVE_AFTER_DAYS,
	_clamp_page,
	_escape_like,
	_validate_search,
	_validate_stage,
)
from lms.lms.dashboard.course import (
	ACTIVE_WINDOW_DAYS,
	_course_lesson_names,
	_last_activity_by_member,
	_lessons_completed_query,
)
from lms.lms.doctype.lms_certificate.lms_certificate import get_latest_certificate
from lms.lms.downloads import send_grid
from lms.lms.organisation_members import normalise_phone
from lms.lms.permissions import user_organisations
from lms.lms.utils import has_moderator_role

# The six stages a member stands in, exactly one each, judged in this order: the
# first match wins, so a stalled member who also holds a certificate shows stalled.
ORGANISATION_STAGES = (
	"never_signed_in",
	"stalled",
	"certified",
	"completed",
	"not_started",
	"not_enrolled",
	"in_progress",
)

CERTIFICATE_EXPIRY_WINDOW_DAYS = 90

ORDER_BY_FIELDS = ("member_name", "role", "stage", "last_login", "last_active", "last_nudge")


@frappe.whitelist()
def get_organisation_dashboard(organisation: str) -> dict:
	"""The headline counts: members by sign-in and stage, per-course progress, certificates by expiry, the nudge settings."""
	org = _check_organisation_access(organisation)
	courses, rows = _organisation_report(organisation)
	now = now_datetime()
	today = getdate(now)
	expiring_from = add_days(today, CERTIFICATE_EXPIRY_WINDOW_DAYS)
	expiries = _certificate_expiry_dates(organisation)
	return {
		"organisation": org.name,
		"organisation_name": org.organisation_name,
		"members": {
			"total": len(rows),
			"signed_in": sum(1 for row in rows if row["last_login"]),
			"never_signed_in": sum(1 for row in rows if not row["last_login"]),
			"active_7d": sum(
				1
				for row in rows
				if row["last_active"] and row["last_active"] >= add_days(now, -ACTIVE_WINDOW_DAYS)
			),
			"stalled": sum(1 for row in rows if row["stage"] == "stalled"),
			"completed": sum(1 for row in rows if row["stage"] == "completed"),
			"certified": sum(
				1 for row in rows if any(entry["certificate"] for entry in row["progress"].values())
			),
		},
		"courses": [_course_row(course, rows) for course in courses],
		"certificates": {
			"expired": sum(1 for expiry in expiries if expiry and expiry < today),
			"expiring_90d": sum(1 for expiry in expiries if expiry and today <= expiry <= expiring_from),
			"valid": sum(1 for expiry in expiries if not expiry or expiry > expiring_from),
		},
		"nudges": {
			"never_signed_in": cint(org.nudge_never_signed_in),
			"after_days": cint(org.nudge_after_days),
			"stalled": cint(org.nudge_stalled),
			"interval_days": cint(org.nudge_interval_days),
			"weekly_digest": cint(org.weekly_digest),
			"expiring_certificates": cint(org.nudge_expiring_certificates),
		},
	}


@frappe.whitelist()
def get_organisation_progress(
	organisation: str,
	course: str | None = None,
	stage: str | None = None,
	search: str | None = None,
	start: int = 0,
	page_length: int = 50,
	order_by: str | None = None,
	order="asc",
) -> dict:
	"""One row per active member against every course of the organisation, filtered, ordered and paged."""
	_check_organisation_access(organisation)
	courses, rows = _organisation_report(organisation, course, stage, search, order_by, order)
	total = len(rows)
	start, page_length = _clamp_page(start, page_length)
	return {
		"total": total,
		"courses": [row.name for row in courses],
		"rows": rows[start : start + page_length],
	}


@frappe.whitelist()
def export_organisation_progress(
	organisation: str,
	course: str | None = None,
	stage: str | None = None,
	search: str | None = None,
	order_by: str | None = None,
	order="asc",
	file_format: str = "xlsx",
) -> None:
	"""The progress grid as an Excel or CSV download, with every row the filters leave."""
	org = _check_organisation_access(organisation)
	courses, rows = _organisation_report(organisation, course, stage, search, order_by, order)
	header = [
		_("Member"),
		_("Email"),
		_("Role"),
		_("Stage"),
		_("Last sign-in"),
		_("Last active"),
		_("Last nudged"),
		_("Phone"),
	]
	for course_row in courses:
		header += [
			_("{0} (%)").format(course_row.title),
			_("{0} certificate expires").format(course_row.title),
		]
	send_grid(
		filename_stem=f"{org.organisation_name} progress",
		header=header,
		rows=[_export_row(row, courses) for row in rows],
		file_format=file_format,
		sheet_name=_("Progress"),
	)


def _export_row(row: dict, courses: list) -> list:
	cells = [
		row["member_name"],
		row["member"],
		row["role"],
		_stage_labels()[row["stage"]],
		_sheet_datetime(row["last_login"]),
		_sheet_datetime(row["last_active"]),
		_sheet_datetime(row["last_nudge"]),
		row["mobile_no"] or "",
	]
	for course in courses:
		entry = row["progress"][course.name]
		cells += [
			entry["percent"] if entry["percent"] is not None else "",
			_sheet_date(entry["certificate_expires"]),
		]
	return cells


def _stage_labels() -> dict:
	"""The stages as a reader of the sheet reads them, not as the API names them."""
	return {
		"never_signed_in": _("Never signed in"),
		"stalled": _("Stalled"),
		"certified": _("Certified"),
		"completed": _("Completed"),
		"not_started": _("Not started"),
		"not_enrolled": _("Not enrolled"),
		"in_progress": _("In progress"),
	}


def _sheet_date(value) -> str:
	return getdate(value).strftime("%d/%m/%Y") if value else ""


def _sheet_datetime(value) -> str:
	return get_datetime(value).strftime("%d/%m/%Y %H:%M") if value else ""


def _check_organisation_access(organisation) -> frappe._dict:
	"""The organisation's own row, after refusing anyone with no stake in it.

	The person at the desk, a Moderator, or an Admin or Supervisor of this
	organisation may read its progress. An outsider is refused before it is
	said whether the organisation even exists; a missing or inactive one is
	a validation error for those who may ask.
	"""
	if not isinstance(organisation, str) or not organisation:
		frappe.throw(_("Pass the organisation name as text."), title=_("Invalid organisation"))
	if (
		frappe.session.user != "Administrator"
		and not has_moderator_role()
		and organisation not in user_organisations()
	):
		frappe.throw(
			_("Only this organisation's people and Moderators can see its progress."),
			frappe.PermissionError,
			title=_("Not permitted"),
		)
	org = frappe.db.get_value(
		"LMS Organisation",
		organisation,
		[
			"name",
			"organisation_name",
			"active",
			"nudge_never_signed_in",
			"nudge_after_days",
			"nudge_stalled",
			"nudge_interval_days",
			"weekly_digest",
			"nudge_expiring_certificates",
		],
		as_dict=True,
	)
	if not org:
		frappe.throw(
			_("No organisation found with the name {0}.").format(organisation), frappe.ValidationError
		)
	if not cint(org.active):
		frappe.throw(_("The organisation {0} is not active.").format(organisation), frappe.ValidationError)
	return org


def _organisation_report(
	organisation: str, course=None, stage=None, search=None, order_by=None, order="asc"
) -> tuple[list, list]:
	"""The organisation's courses and one row per active member, filtered and ordered, unpaged.

	Both the paged list and the export show these rows, and the dashboard counts
	them; the queries run once here and nowhere else."""
	courses = _organisation_courses(organisation)
	course = _validate_course(course, courses)
	stage = _validate_stage(stage, ORGANISATION_STAGES)
	order = _validate_order(order)
	order_by = _validate_order_by(order_by, courses)
	rows = _member_rows(organisation, courses, search)
	if course:
		rows = [row for row in rows if row["progress"][course]["enrolled"]]
	if stage:
		rows = [row for row in rows if row["stage"] == stage]
	_sort_rows(rows, order_by, order)
	return courses, rows


def _organisation_courses(organisation: str) -> list[frappe._dict]:
	"""The organisation's courses by title, each with its lesson count."""
	Course = frappe.qb.DocType("LMS Course")
	courses = (
		frappe.qb.from_(Course)
		.select(Course.name, Course.title)
		.where(Course.organisation == organisation)
		.orderby(Course.title)
		.run(as_dict=True)
	)
	for course in courses:
		course.total_lessons = len(_course_lesson_names(course.name))
	return courses


def _validate_course(course, courses: list) -> str | None:
	if course is None or course == "":
		return None
	if not isinstance(course, str) or course not in {row.name for row in courses}:
		frappe.throw(
			_("Course {0} is not one of this organisation's courses.").format(course),
			frappe.ValidationError,
			title=_("Invalid course"),
		)
	return course


def _validate_order(order) -> str:
	if order not in ("asc", "desc"):
		frappe.throw(
			_("Order must be {0}, got {1}.").format(" or ".join(("asc", "desc")), repr(order)),
			title=_("Invalid order"),
		)
	return order


def _validate_order_by(order_by, courses: list) -> str | None:
	"""One of the fixed keys, or `progress:<course name>` for one of the organisation's courses."""
	if order_by is None or order_by == "":
		return None
	if isinstance(order_by, str):
		if order_by in ORDER_BY_FIELDS:
			return order_by
		if order_by.startswith("progress:"):
			if order_by[len("progress:") :] in {row.name for row in courses}:
				return order_by
	frappe.throw(
		_("Order by must be one of {0}, or progress:<course name>, got {1}.").format(
			", ".join(ORDER_BY_FIELDS), repr(order_by)
		),
		title=_("Invalid order by"),
	)


def _sort_rows(rows: list, order_by: str | None, order: str) -> None:
	"""Order the rows in place; nulls fall in last ascending, first descending. Rows arrive
	in member-name order, which is also the default key and the tie-breaker for equal keys."""

	def key(row: dict):
		if order_by is None or order_by == "member_name":
			return (row["member_name"] or "").lower()
		if order_by == "role":
			return (row["role"] or "").lower()
		if order_by == "stage":
			# The stages in their own order, so the people who need a hand come first.
			return ORGANISATION_STAGES.index(row["stage"])
		if order_by.startswith("progress:"):
			return _null_last(row["progress"][order_by[len("progress:") :]]["percent"])
		return _null_last(row[order_by])

	rows.sort(key=key, reverse=order == "desc")


def _null_last(value):
	return (value is None, value)


def _member_rows(organisation: str, courses: list, search=None) -> list[dict]:
	"""One row per active member: who they are, where they stand, and an entry for every course."""
	members = _active_members(organisation, search)
	names = [member["member"] for member in members]
	if not names:
		return []

	users = _user_fields(names)
	nudges = _last_nudge_by_member(organisation, names)
	progress = {name: {} for name in names}
	activity = {name: None for name in names}
	enrolled_on = {name: None for name in names}

	for course in courses:
		lessons = _course_lesson_names(course.name)
		total_lessons = len(lessons)
		enrollments = _enrollments_by_member(course.name, names)
		completions = _completions_by_member(course.name, lessons, names)
		last_active = _activity_by_member(course.name, names)
		for name in names:
			# A member who left the course behind reads as zero, not as what they once did.
			completion = completions.get(name) if name in enrollments else None
			lessons_completed = cint(completion.lessons_completed) if completion else 0
			complete = bool(total_lessons) and lessons_completed >= total_lessons
			certificate = get_latest_certificate(name, course.name)
			progress[name][course.name] = {
				"enrolled": name in enrollments,
				"lessons_completed": lessons_completed,
				"total_lessons": total_lessons,
				"percent": round(lessons_completed * 100 / total_lessons) if total_lessons else None,
				"completed_on": completion.last_completed_at if complete else None,
				"certificate": certificate.name if certificate else None,
			}
			if last_active.get(name) and (
				not activity[name] or get_datetime(last_active[name]) > get_datetime(activity[name])
			):
				activity[name] = last_active[name]
			enrollment_on = enrollments.get(name)
			if enrollment_on and (
				not enrolled_on[name] or get_datetime(enrollment_on) < get_datetime(enrolled_on[name])
			):
				enrolled_on[name] = enrollment_on

	_set_certificate_expiry(progress)

	inactive_before = add_days(now_datetime(), -INACTIVE_AFTER_DAYS)
	rows = []
	for member in members:
		name = member["member"]
		user = users.get(name) or frappe._dict()
		row = {
			"member": name,
			"member_name": member["member_name"],
			"role": member["role"],
			"last_login": user.last_login,
			"last_active": activity[name],
			"last_nudge": nudges.get(name),
			"mobile_no": normalise_phone(user.mobile_no),
			"progress": progress[name],
		}
		row["stage"] = _member_stage(row, enrolled_on[name], inactive_before)
		rows.append(row)
	return rows


def _set_certificate_expiry(progress: dict) -> None:
	"""The expiry date of every certificate the grid holds, read in one go."""
	names = sorted(
		{
			entry["certificate"]
			for entries in progress.values()
			for entry in entries.values()
			if entry["certificate"]
		}
	)
	if not names:
		return
	Certificate = frappe.qb.DocType("LMS Certificate")
	expiries = dict(
		frappe.qb.from_(Certificate)
		.select(Certificate.name, Certificate.expiry_date)
		.where(Certificate.name.isin(names))
		.run()
	)
	for entries in progress.values():
		for entry in entries.values():
			entry["certificate_expires"] = expiries.get(entry["certificate"])


def _member_stage(row: dict, oldest_enrolled_on, inactive_before) -> str:
	"""The one stage the member stands in, first rule that matches wins.

	Stalled needs a course left unfinished and two weeks of silence; a member
	who never moved at all only stalls once their oldest enrollment is that old."""
	if not row["last_login"]:
		return "never_signed_in"
	enrolled = [entry for entry in row["progress"].values() if entry["enrolled"]]
	complete = bool(enrolled) and all(_course_complete(entry) for entry in enrolled)
	if enrolled and not complete:
		if row["last_active"]:
			if get_datetime(row["last_active"]) < inactive_before:
				return "stalled"
		elif oldest_enrolled_on and get_datetime(oldest_enrolled_on) <= inactive_before:
			return "stalled"
	if any(entry["certificate"] for entry in row["progress"].values()):
		return "certified"
	if complete:
		return "completed"
	# Someone enrolled nowhere is not "in progress": an Admin or a Supervisor of the
	# organisation, or a member whose courses have not been assigned yet.
	if not enrolled:
		return "not_enrolled"
	if not any(entry["lessons_completed"] for entry in enrolled):
		return "not_started"
	return "in_progress"


def _course_complete(entry: dict) -> bool:
	"""Every lesson of the course done; a course with no lessons is never complete."""
	return bool(entry["total_lessons"]) and entry["lessons_completed"] >= entry["total_lessons"]


def _course_row(course: frappe._dict, rows: list) -> dict:
	entries = [row["progress"][course.name] for row in rows]
	enrolled = [entry for entry in entries if entry["enrolled"]]
	return {
		"name": course.name,
		"title": course.title,
		"enrolled": len(enrolled),
		"started": sum(1 for entry in enrolled if entry["lessons_completed"] > 0),
		"completed": sum(1 for entry in enrolled if _course_complete(entry)),
		"certified": sum(1 for entry in enrolled if entry["certificate"]),
		"total_lessons": course.total_lessons,
	}


def _active_members(organisation: str, search=None) -> list[frappe._dict]:
	"""The organisation's active members, every role, by name.

	Active as the membership table means it: the flag set, and the window when
	given covering today."""
	search = _validate_search(search)
	Member = frappe.qb.DocType("LMS Organisation Member")
	query = (
		frappe.qb.from_(Member)
		.select(Member.member, Member.member_name, Member.role, Member.from_date, Member.to_date)
		.where((Member.organisation == organisation) & (Member.active == 1))
		.orderby(Member.member_name)
	)
	if search:
		pattern = f"%{_escape_like(search)}%"
		query = query.where(Member.member_name.like(pattern) | Member.member.like(pattern))
	today = getdate()
	return [
		row
		for row in query.run(as_dict=True)
		if not (row.from_date and row.from_date > today) and not (row.to_date and row.to_date < today)
	]


def _user_fields(names: list[str]) -> dict:
	User = frappe.qb.DocType("User")
	return {
		row.name: row
		for row in frappe.qb.from_(User)
		.select(User.name, User.last_login, User.mobile_no)
		.where(User.name.isin(names))
		.run(as_dict=True)
	}


def _last_nudge_by_member(organisation: str, names: list[str]) -> dict:
	"""Each member's newest nudge from this organisation."""
	Nudge = frappe.qb.DocType("LMS Nudge")
	return dict(
		frappe.qb.from_(Nudge)
		.select(Nudge.member, fn.Max(Nudge.sent_on).as_("last_nudge"))
		.where((Nudge.organisation == organisation) & Nudge.member.isin(names))
		.groupby(Nudge.member)
		.run()
	)


def _enrollments_by_member(course: str, names: list[str]) -> dict:
	"""Each member's oldest enrollment creation in the course — the stalled clock's start."""
	Enrollment = frappe.qb.DocType("LMS Enrollment")
	return dict(
		frappe.qb.from_(Enrollment)
		.select(Enrollment.member, fn.Min(Enrollment.creation).as_("enrolled_on"))
		.where((Enrollment.course == course) & Enrollment.member.isin(names))
		.groupby(Enrollment.member)
		.run()
	)


def _completions_by_member(course: str, lessons: list[str], names: list[str]) -> dict:
	"""Each member's completed lessons and the last completion in the course, as the course dashboard counts them."""
	if not lessons:
		return {}
	members = set(names)
	return {
		row.member: row
		for row in _lessons_completed_query(course, lessons).run(as_dict=True)
		if row.member in members
	}


def _activity_by_member(course: str, names: list[str]) -> dict:
	"""Each member's last activity in the course, as the course dashboard reports it."""
	activity = _last_activity_by_member(course)
	members = set(names)
	return {
		row.member: row.last_active
		for row in frappe.qb.from_(activity).select(activity.member, activity.last_active).run(as_dict=True)
		if row.member in members
	}


def _certificate_expiry_dates(organisation: str) -> list:
	"""The expiry dates of every certificate recorded for the organisation, None when it has none."""
	Certificate = frappe.qb.DocType("LMS Certificate")
	return [
		getdate(expiry) if expiry else None
		for expiry in frappe.qb.from_(Certificate)
		.select(Certificate.expiry_date)
		.where(Certificate.organisation == organisation)
		.run(pluck=True)
	]
