# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""The session report of one training — a course or a batch: every person against every
session, with what they did in each and whether they finished, as a page and as a file.

The view across an organisation's courses is a separate module (the organisation
dashboard); this one computes only from the course and batch dashboards' own queries
and reads no LMS Nudge record."""

import frappe
from frappe import _
from frappe.query_builder.functions import Cast_
from frappe.utils import cint, flt, get_datetime, getdate
from pypika import functions as fn

from lms.lms.dashboard.batch import (
	_batch_course_lessons,
	_batch_dashboard_context,
	_batch_students_query,
	_check_batch_dashboard_access,
	_isin,
)
from lms.lms.dashboard.common import _clamp_page, _lesson_assessment_results, _validate_search
from lms.lms.dashboard.course import (
	_check_dashboard_access,
	_course_lesson_names,
	_course_students_query,
)
from lms.lms.downloads import send_grid

TRAINING_TYPES = ("course", "batch")


LESSON_ORDER_FIELDS = ("member_name", "last_active", "progress")


# A batch's rows can also be ranked by how many classes their member sat through.
ORDER_FIELDS = {"course": LESSON_ORDER_FIELDS, "batch": (*LESSON_ORDER_FIELDS, "attendance")}


PROGRESS_STATUSES = {
	"Complete": "complete",
	"Partially Complete": "partial",
	"Incomplete": "incomplete",
}


ASSESSMENT_KINDS = {"quiz": "Quiz", "assignment": "Assignment", "exercise": "Exercise"}


DATE_PATTERN = "%d/%m/%Y"


DATETIME_PATTERN = "%d/%m/%Y %H:%M"


NOT_ISSUED = get_datetime("1000-01-01")


@frappe.whitelist(methods=["GET"])
def get_training_report(
	training_type: str,
	training: str,
	search: str | None = None,
	start: int = 0,
	page_length: int = 100,
	order_by: str | None = None,
	order: str = "asc",
) -> dict:
	"""Every person of the training against every session, one page of rows at a time."""
	training_type = _validate_training_type(training_type)
	_check_training_access(training_type, training)
	search = _validate_search(search)
	start, page_length = _clamp_page(start, page_length)
	order_by, order = _validate_order(order_by, order, training_type)

	report = _training_report(training_type, training, search, order_by, order, (start, page_length))
	return {
		"training": report.training,
		"training_type": training_type,
		"title": report.title,
		"total": report.total,
		"sessions": report.sessions,
		"courses": report.courses,
		"rows": report.rows,
	}


@frappe.whitelist(methods=["GET"])
def export_training_report(
	training_type: str,
	training: str,
	search: str | None = None,
	order_by: str | None = None,
	order: str = "asc",
	file_format: str = "xlsx",
) -> None:
	"""The same report with no paging limit, as an Excel or CSV download. `send_grid`
	refuses a format outside the two."""
	training_type = _validate_training_type(training_type)
	_check_training_access(training_type, training)
	search = _validate_search(search)
	order_by, order = _validate_order(order_by, order, training_type)

	report = _training_report(training_type, training, search, order_by, order, None)
	send_grid(
		filename_stem=f"{report.title} session report",
		header=_report_header(training_type, report.sessions, report.lesson_courses, report.courses),
		rows=[_report_row(row, training_type, report.sessions) for row in report.rows],
		file_format=file_format,
		sheet_name=_("Sessions"),
	)


def _validate_training_type(training_type) -> str:
	if not isinstance(training_type, str) or training_type not in TRAINING_TYPES:
		frappe.throw(
			_("Training type must be course or batch, got {0}.").format(repr(training_type)),
			title=_("Invalid training type"),
		)
	return training_type


def _check_training_access(training_type: str, training: str) -> None:
	if training_type == "course":
		_check_dashboard_access(training)
	else:
		_check_batch_dashboard_access(training)


def _validate_order(order_by, order, training_type: str) -> tuple[str, str]:
	allowed = ORDER_FIELDS[training_type]
	if order_by is None or order_by == "":
		order_by = "member_name"
	if not isinstance(order_by, str) or order_by not in allowed:
		frappe.throw(
			_("Order by must be one of {0}, got {1}.").format(", ".join(allowed), repr(order_by)),
			title=_("Invalid order"),
		)
	if order not in ("asc", "desc"):
		frappe.throw(_("Order must be asc or desc, got {0}.").format(repr(order)), title=_("Invalid order"))
	return order_by, order


def _training_report(training_type: str, training: str, search, order_by, order, page) -> frappe._dict:
	"""The sessions in order and every member's row sorted, cut to the page when one was
	asked for; the export calls this with `page` = None and gets everyone."""
	frame = _course_frame(training, search) if training_type == "course" else _batch_frame(training, search)
	lessons_by_course = {course["name"]: [] for course in frame.courses}
	for session in frame.sessions:
		if session["kind"] == "lesson":
			lessons_by_course[frame.lesson_courses[session["key"]]].append(session["key"])

	members = frame.query.select(*frame.fields).run(as_dict=True)
	member_names = [row.member for row in members]
	course_names = [course["name"] for course in frame.courses]
	lesson_keys = [session["key"] for session in frame.sessions if session["kind"] == "lesson"]
	class_keys = [session["key"] for session in frame.sessions if session["kind"] == "live_class"]

	progress_data = _progress_data(member_names, lessons_by_course)
	certificates = _latest_certificates(member_names, course_names)
	watch = _watch_minutes(member_names, lesson_keys)
	participants = _class_participants(member_names, class_keys)

	rows = [
		_member_row(member, frame, lessons_by_course, progress_data, certificates, watch, participants)
		for member in members
	]
	# A batch's progress percent is ranked by its first course; a course's row is flat.
	first_course = frame.courses[0]["name"] if frame.is_batch and frame.courses else None
	_sort_member_rows(rows, order_by, order, first_course)

	report = frappe._dict(
		training=frame.name,
		title=frame.title,
		total=len(rows),
		courses=frame.courses,
		sessions=frame.sessions,
		lesson_courses=frame.lesson_courses,
		rows=rows,
	)
	if page:
		start, page_length = page
		report.rows = rows[start : start + page_length]
	_fill_assessments(report.rows, lesson_keys)
	return report


def _course_frame(training: str, search) -> frappe._dict:
	"""The course's sessions (its lessons in outline order) and its members query."""
	lessons = _course_lesson_names(training)
	query, fields, _Enrollment = _course_students_query(training, lessons, None, search)
	name, title = frappe.db.get_value("LMS Course", training, ["name", "title"])
	course = {"name": name, "title": title or name}
	sessions, lesson_courses = [], {}
	for row in _lesson_rows([name]):
		lesson_courses[row.lesson] = name
		sessions.append(_lesson_session(row, row.chapter_title))
	return frappe._dict(
		name=name,
		title=title or name,
		courses=[course],
		sessions=sessions,
		lesson_courses=lesson_courses,
		held=[],
		is_batch=False,
		query=query,
		fields=fields,
	)


def _batch_frame(training: str, search) -> frappe._dict:
	"""The batch's sessions (its live classes by date, then each course's lessons in the
	batch's course order) and its students query."""
	context = _batch_dashboard_context(training)
	query, fields, _Enrollment = _batch_students_query(context, None, search)
	courses = [{"name": row.course, "title": row.title or row.course} for row in context.courses]
	sessions = [
		{
			"key": row.name,
			"kind": "live_class",
			"title": row.title,
			"group": _("Live classes"),
			"date": row.date,
			"duration": cint(row.duration) or None,
			"ended": row.name in context.held,
		}
		for row in context.classes
	]
	lesson_courses, lesson_rows = {}, _lesson_rows([course["name"] for course in courses])
	for course in courses:
		for row in (row for row in lesson_rows if row.course == course["name"]):
			lesson_courses[row.lesson] = course["name"]
			sessions.append(_lesson_session(row, f"{course['title']} · {row.chapter_title}"))
	return frappe._dict(
		name=context.name,
		title=frappe.db.get_value("LMS Batch", context.name, "title") or context.name,
		courses=courses,
		sessions=sessions,
		lesson_courses=lesson_courses,
		held=context.held,
		is_batch=True,
		query=query,
		fields=fields,
	)


def _lesson_rows(courses: list[str]) -> list[frappe._dict]:
	"""Every lesson of these courses with its chapter, each course in outline order."""
	return _batch_course_lessons(frappe._dict(course_names=courses))


def _lesson_session(row: frappe._dict, group: str) -> dict:
	return {
		"key": row.lesson,
		"kind": "lesson",
		"title": row.lesson_title or row.lesson,
		"group": group,
		"date": None,
		"duration": None,
		"ended": None,
	}


def _progress_data(members: list[str], lessons_by_course: dict) -> frappe._dict:
	"""The latest progress row per member and lesson, and, per member and course, the
	distinct lessons they completed and when the last of them was."""
	Progress = frappe.qb.DocType("LMS Course Progress")
	rows = (
		frappe.qb.from_(Progress)
		.select(
			Progress.member,
			Progress.course,
			Progress.lesson,
			Progress.status,
			Progress.modified,
			Progress.creation,
		)
		.where(_isin(Progress.course, list(lessons_by_course)) & _isin(Progress.member, members))
		.orderby(Progress.modified)
		.orderby(Progress.name)
		.run(as_dict=True)
	)
	latest, completed = {}, {}
	for row in rows:
		latest[(row.member, row.lesson)] = row
		if row.status != "Complete" or row.lesson not in lessons_by_course.get(row.course, ()):
			continue
		done = completed.setdefault((row.member, row.course), frappe._dict(lessons=set(), last_at=None))
		done.lessons.add(row.lesson)
		if done.last_at is None or row.creation > done.last_at:
			done.last_at = row.creation
	return frappe._dict(latest=latest, completed=completed)


def _watch_minutes(members: list[str], lessons: list[str]) -> dict:
	"""Whole minutes of video each member watched in each lesson. `watch_time` holds
	seconds (the player reports them so), summed over the lesson's videos."""
	if not members or not lessons:
		return {}
	Watch = frappe.qb.DocType("LMS Video Watch Duration")
	return {
		(row.member, row.lesson): int(flt(row.seconds) // 60)
		for row in (
			frappe.qb.from_(Watch)
			.select(
				Watch.member,
				Watch.lesson,
				fn.Sum(Cast_(Watch.watch_time, "DECIMAL(12,2)")).as_("seconds"),
			)
			.where(_isin(Watch.member, members) & _isin(Watch.lesson, lessons))
			.groupby(Watch.member, Watch.lesson)
			.run(as_dict=True)
		)
	}


def _class_participants(members: list[str], classes: list[str]) -> dict:
	"""Per member and class: their total minutes over their participant rows, and their
	first join. A member may hold several rows of one class (Zoom logs a join per turn)."""
	if not members or not classes:
		return {}
	Participant = frappe.qb.DocType("LMS Live Class Participant")
	return {
		(row.member, row.live_class): row
		for row in (
			frappe.qb.from_(Participant)
			.select(
				Participant.member,
				Participant.live_class,
				fn.Sum(fn.Coalesce(Participant.duration, 0)).as_("minutes"),
				fn.Min(Participant.joined_at).as_("joined_at"),
			)
			.where(_isin(Participant.member, members) & _isin(Participant.live_class, classes))
			.groupby(Participant.member, Participant.live_class)
			.run(as_dict=True)
		)
	}


def _latest_certificates(members: list[str], courses: list[str]) -> dict:
	"""The member's latest certificate per course — `get_latest_certificate`'s preference:
	a course-level one first, then the most recently issued, then the most recently made."""
	if not members or not courses:
		return {}
	Certificate = frappe.qb.DocType("LMS Certificate")
	rows = (
		frappe.qb.from_(Certificate)
		.select(
			Certificate.member,
			Certificate.course,
			Certificate.name,
			Certificate.batch_name,
			Certificate.issue_date,
			Certificate.expiry_date,
			Certificate.creation,
		)
		.where(_isin(Certificate.course, courses) & _isin(Certificate.member, members))
		.run(as_dict=True)
	)
	rows = sorted(rows, key=lambda row: get_datetime(row.creation), reverse=True)
	rows = sorted(rows, key=lambda row: get_datetime(row.issue_date or NOT_ISSUED), reverse=True)
	rows = sorted(rows, key=lambda row: bool(row.batch_name))
	latest = {}
	for row in rows:
		latest.setdefault((row.member, row.course), row)
	return latest


def _member_row(
	member: frappe._dict,
	frame: frappe._dict,
	lessons_by_course: dict,
	progress_data: frappe._dict,
	certificates: dict,
	watch: dict,
	participants: dict,
) -> dict:
	progress = {
		course["name"]: _course_progress(
			lessons_by_course[course["name"]],
			progress_data.completed.get((member.member, course["name"])),
			certificates.get((member.member, course["name"])),
		)
		for course in frame.courses
	}
	row = {
		"member": member.member,
		"member_name": member.member_name,
		"email": member.email,
		"last_active": member.last_active,
		"progress": progress if frame.is_batch else progress[frame.courses[0]["name"]],
		"attendance": None,
		"certificates": [
			certificate.name
			for certificate in (certificates.get((member.member, course["name"])) for course in frame.courses)
			if certificate
		],
		"sessions": {},
	}
	for session in frame.sessions:
		if session["kind"] == "lesson":
			row["sessions"][session["key"]] = _lesson_cell(
				progress_data.latest.get((member.member, session["key"])),
				watch.get((member.member, session["key"])),
			)
		else:
			row["sessions"][session["key"]] = _class_cell(
				participants.get((member.member, session["key"])), session["ended"]
			)
	if frame.is_batch:
		joined = [
			participants[(member.member, key)] for key in frame.held if (member.member, key) in participants
		]
		row["attendance"] = {
			"held": len(frame.held),
			"attended": len(joined),
			"minutes": sum(cint(joined_class.minutes) for joined_class in joined),
		}
	return row


def _course_progress(lesson_keys: list, done, certificate) -> dict:
	lessons_completed = len(done.lessons) if done else 0
	total = len(lesson_keys)
	return {
		"lessons_completed": lessons_completed,
		"total_lessons": total,
		"percent": round(lessons_completed * 100 / total) if total else None,
		"completed_on": done.last_at if done and total and lessons_completed >= total else None,
		"certificate": certificate.name if certificate else None,
		"certificate_expires": certificate.expiry_date if certificate else None,
	}


def _lesson_cell(latest, watched_minutes) -> dict:
	return {
		"status": PROGRESS_STATUSES.get(latest.status, "incomplete") if latest else "incomplete",
		"on": latest.modified if latest else None,
		"watch_minutes": watched_minutes,
		"assessments": [],
	}


def _class_cell(joined, ended: bool) -> dict:
	if not ended:
		status = "pending"
	elif joined:
		status = "attended"
	else:
		status = "absent"
	return {
		"status": status,
		"minutes": cint(joined.minutes) if joined else None,
		"joined_at": joined.joined_at if joined else None,
	}


def _sort_member_rows(rows: list, order_by: str, order: str, first_course: str | None) -> None:
	"""member_name is the tiebreak under every other column. Nulls sort last in ascending
	order, and stay last when it is reversed."""
	rows.sort(key=lambda row: (row["member_name"] or "").casefold())
	if order_by == "member_name":
		if order == "desc":
			rows.reverse()
		return
	if order_by == "progress":

		def value_of(row):
			progress = row["progress"]
			return progress[first_course]["percent"] if first_course else progress.get("percent")

	elif order_by == "attendance":

		def value_of(row):
			return (cint(row["attendance"]["attended"]), cint(row["attendance"]["minutes"]))

	else:

		def value_of(row):
			return row["last_active"]

	valued = [row for row in rows if value_of(row) is not None]
	rest = [row for row in rows if value_of(row) is None]
	valued.sort(key=value_of, reverse=order == "desc")
	rows[:] = [*valued, *rest]


def _fill_assessments(rows: list, lesson_keys: list) -> None:
	"""The quizzes, assignments and exercises each lesson holds, with the paged member's
	result on each."""
	for row in rows:
		results = _lesson_assessment_results(lesson_keys, row["member"])
		for key in lesson_keys:
			row["sessions"][key]["assessments"] = [
				{
					"type": result["type"],
					"title": result["title"],
					"status": result["status"],
					"score": result["score"],
				}
				for result in results.get(key, [])
			]


def _report_header(training_type: str, sessions: list, lesson_courses: dict, courses: list) -> list[str]:
	titles = {course["name"]: course["title"] for course in courses}
	header = [_("Member"), _("Email")]
	for session in sessions:
		if session["kind"] == "lesson":
			title = session["title"]
			if training_type == "batch":
				title = f"{titles[lesson_courses[session['key']]]} · {title}"
		else:
			title = _("{0} ({1})").format(session["title"], _date_text(session["date"]))
		header.append(title)
	if training_type == "batch":
		header.append(_("Sessions attended"))
	return [*header, _("Lessons done"), _("Progress (%)"), _("Completed on"), _("Certificate"), _("Expires")]


def _report_row(row: dict, training_type: str, sessions: list) -> list:
	cells = [row["member_name"], row["email"]]
	for session in sessions:
		cell = row["sessions"][session["key"]]
		cells.append(
			_lesson_cell_text(cell)
			if session["kind"] == "lesson"
			else _class_cell_text(cell, session["duration"])
		)
	if training_type == "batch":
		attendance = row["attendance"]
		cells.append(_("{0} of {1}").format(attendance["attended"], attendance["held"]))
		totals = _batch_totals(row)
	else:
		totals = _course_totals(row["progress"])
	cells.append(totals.lessons_done)
	cells.append(totals.percent)
	cells.append(_datetime_text(totals.completed_on))
	cells.append(", ".join(totals.certificates) or None)
	cells.append(", ".join(totals.expiries) or None)
	return cells


def _course_totals(progress: dict) -> frappe._dict:
	return frappe._dict(
		lessons_done=progress["lessons_completed"],
		percent=progress["percent"],
		completed_on=progress["completed_on"],
		certificates=[progress["certificate"]] if progress["certificate"] else [],
		expiries=[_date_text(progress["certificate_expires"])] if progress["certificate"] else [],
	)


def _batch_totals(row: dict) -> frappe._dict:
	per_course = list(row["progress"].values())
	lessons_done = sum(course["lessons_completed"] for course in per_course)
	total_lessons = sum(course["total_lessons"] for course in per_course)
	finished = [course["completed_on"] for course in per_course if course["completed_on"]]
	return frappe._dict(
		lessons_done=lessons_done,
		percent=round(lessons_done * 100 / total_lessons) if total_lessons else None,
		completed_on=max(finished) if finished else None,
		certificates=row["certificates"],
		# In the same course order as the certificate names, so the two columns pair up.
		expiries=[
			_date_text(course["certificate_expires"]) for course in per_course if course["certificate"]
		],
	)


def _lesson_cell_text(cell: dict) -> str:
	if cell["status"] == "complete":
		text = _("Complete {0}").format(_date_text(cell["on"]))
	elif cell["status"] == "partial":
		text = _("In progress")
	else:
		text = _("Not started")
	return " · ".join([text, *(_assessment_text(result) for result in cell["assessments"])])


def _assessment_text(result: dict) -> str:
	kind = _(ASSESSMENT_KINDS.get(result["type"], result["type"]))
	state = {
		"passed": _("passed"),
		"failed": _("failed"),
		"to_review": _("to review"),
		"not_attempted": _("not attempted"),
	}[result["status"]]
	if result["type"] == "quiz" and result["status"] in ("passed", "failed"):
		return _("{0} {1} {2}%").format(kind, state, f"{flt(result['score'], 1):g}")
	return f"{kind} {state}"


def _class_cell_text(cell: dict, duration) -> str:
	if cell["status"] == "pending":
		return _("Not yet held")
	if cell["status"] == "absent":
		return _("Absent")
	minutes = cint(cell["minutes"])
	if duration:
		return _("Attended {0} of {1} min").format(minutes, duration)
	return _("Attended {0} min").format(minutes)


def _date_text(value) -> str:
	return getdate(value).strftime(DATE_PATTERN) if value else ""


def _datetime_text(value) -> str:
	return get_datetime(value).strftime(DATETIME_PATTERN) if value else ""
