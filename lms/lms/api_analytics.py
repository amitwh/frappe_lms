# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Site-wide and instructor analytics, and the course report workbook.

Who may call what is decided here, not in the client:

- get_admin_overview: Moderators and System Managers;
- get_instructor_overview: the course's instructors and Moderators. Without a
  course it lists the courses the caller instructs;
- export_course_report_xlsx: the same people as the instructor view of that course.

Definitions:

- a completion is an enrollment whose progress has reached 100;
- revenue is what received payments charged (the GST-inclusive amount when there
  is one), kept apart per currency and dated by when the payment was created;
- an at-risk learner is a student enrolled for more than `at_risk_after_days`
  whose completed share of the course's lessons is under `at_risk_below_percent`.
  Lapsed enrollments and courses without lessons are left out.
"""

import re

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, flt, get_datetime, get_first_day, getdate, now_datetime
from frappe.utils.xlsxutils import make_xlsx

from lms.lms.analytics_report import SHEET_COLUMN_WIDTH, sheet_cell
from lms.lms.dashboard.common import _newest_first, _percent
from lms.lms.dashboard.course import (
	_check_dashboard_access,
	_course_lesson_names,
	_course_students_query,
	_student_row,
)
from lms.lms.permissions import is_site_administrator
from lms.lms.utils import has_course_instructor_role, has_moderator_role

AT_RISK_AFTER_DAYS = 30
AT_RISK_BELOW_PERCENT = 20
AT_RISK_LIMIT = 100
TOP_COURSE_LIMIT = 5
TREND_MONTHS = 12


@frappe.whitelist()
def get_admin_overview(
	at_risk_after_days: int = AT_RISK_AFTER_DAYS, at_risk_below_percent: float = AT_RISK_BELOW_PERCENT
) -> dict:
	"""Totals, the last twelve months of enrollments and revenue, the busiest courses and
	the learners falling behind."""
	_require_admin()
	days, percent = _validate_thresholds(at_risk_after_days, at_risk_below_percent)

	months = _trend_months()
	return {
		"totals": _totals(),
		"monthly_enrollments": _monthly_enrollments(months),
		"monthly_revenue": _monthly_revenue(months),
		"top_courses": _top_courses(),
		"at_risk": _at_risk_learners(days, percent),
	}


@frappe.whitelist()
def get_instructor_overview(course: str | None = None) -> dict:
	"""Enrollments, completion rate and average progress, for one course or for every
	course the caller instructs."""
	if course:
		_require_course_manager(course)
		return {"courses": _course_metrics([course])}

	courses = frappe.get_all(
		"Course Instructor",
		filters={"instructor": frappe.session.user, "parenttype": "LMS Course"},
		pluck="parent",
	)
	# An author with nothing yet gets an empty list; someone who authors nothing is refused.
	# A bare System Manager (no Moderator role, no authored courses) is admitted
	# with an empty list rather than an error — the SPA offers them this tab.
	if not courses and not (is_site_administrator() or has_moderator_role() or has_course_instructor_role()):
		frappe.throw(
			_("Only instructors and Moderators can see course analytics."),
			frappe.PermissionError,
			title=_("Not permitted"),
		)
	return {"courses": _course_metrics(courses)}


@frappe.whitelist(methods=["GET"])
def export_course_report_xlsx(course: str) -> None:
	"""Download every enrollment of the course with its progress and best quiz scores."""
	_require_course_manager(course)

	filename = re.sub(r"[^A-Za-z0-9_-]+", "-", course)
	rows = _course_report_rows(course)
	widths = [SHEET_COLUMN_WIDTH] * len(rows[0])
	frappe.response.filename = f"{filename}-report.xlsx"
	frappe.response.filecontent = make_xlsx(rows, _("Course report"), column_widths=widths).getvalue()
	frappe.response.type = "binary"


def _require_admin() -> None:
	if not (is_site_administrator() or has_moderator_role()):
		frappe.throw(
			_("Only Moderators and System Managers can see site analytics."),
			frappe.PermissionError,
			title=_("Not permitted"),
		)


def _require_course_manager(course: str) -> None:
	# Access first, so someone without it learns nothing about which courses exist.
	_check_dashboard_access(course)
	if not frappe.db.exists("LMS Course", course):
		frappe.throw(_("Course {0} was not found.").format(course), frappe.DoesNotExistError)


def _validate_thresholds(days: int, percent: float) -> tuple[int, float]:
	days, percent = cint(days), flt(percent)
	if days < 0:
		frappe.throw(_("The number of days cannot be negative."), title=_("Invalid threshold"))
	if not 0 < percent <= 100:
		frappe.throw(
			_("The completion percentage must be above 0 and at most 100."), title=_("Invalid threshold")
		)
	return days, percent


def _totals() -> dict:
	revenue = frappe.db.sql(
		"""
		SELECT currency, SUM(COALESCE(NULLIF(amount_with_gst, 0), amount)) AS amount
		FROM `tabLMS Payment`
		WHERE payment_received = %(received)s
		GROUP BY currency
		ORDER BY currency
		""",
		{"received": 1},
		as_dict=True,
	)
	return {
		"courses": frappe.db.count("LMS Course"),
		"published_courses": frappe.db.count("LMS Course", {"published": 1}),
		"enrollments": frappe.db.count("LMS Enrollment"),
		"completions": frappe.db.count("LMS Enrollment", {"progress": [">=", 100]}),
		"certificates": frappe.db.count("LMS Certificate"),
		"revenue": [{"currency": row.currency, "amount": flt(row.amount, 2)} for row in revenue],
	}


def _trend_months() -> list:
	"""The first day of each of the last TREND_MONTHS months, oldest first, ending with this one."""
	this_month = get_first_day(getdate(now_datetime()))
	return [add_months(this_month, offset) for offset in range(1 - TREND_MONTHS, 1)]


def _month_key(year, month) -> str:
	return f"{cint(year):04d}-{cint(month):02d}"


def _monthly_enrollments(months: list) -> list[dict]:
	# EXTRACT rather than DATE_FORMAT: MariaDB and Postgres both read it.
	rows = frappe.db.sql(
		"""
		SELECT
			EXTRACT(YEAR FROM creation) AS report_year,
			EXTRACT(MONTH FROM creation) AS report_month,
			COUNT(*) AS enrollments
		FROM `tabLMS Enrollment`
		WHERE creation >= %(since)s
		GROUP BY EXTRACT(YEAR FROM creation), EXTRACT(MONTH FROM creation)
		""",
		{"since": months[0]},
		as_dict=True,
	)
	counts = {_month_key(row.report_year, row.report_month): cint(row.enrollments) for row in rows}
	keys = [_month_key(month.year, month.month) for month in months]
	return [{"month": key, "enrollments": counts.get(key, 0)} for key in keys]


def _monthly_revenue(months: list) -> list[dict]:
	"""One zero-filled series per currency that took money in the period."""
	rows = frappe.db.sql(
		"""
		SELECT
			currency,
			EXTRACT(YEAR FROM creation) AS report_year,
			EXTRACT(MONTH FROM creation) AS report_month,
			SUM(COALESCE(NULLIF(amount_with_gst, 0), amount)) AS amount
		FROM `tabLMS Payment`
		WHERE payment_received = %(received)s AND creation >= %(since)s
		GROUP BY currency, EXTRACT(YEAR FROM creation), EXTRACT(MONTH FROM creation)
		""",
		{"received": 1, "since": months[0]},
		as_dict=True,
	)
	by_currency = {}
	for row in rows:
		series = by_currency.setdefault(row.currency or "", {})
		series[_month_key(row.report_year, row.report_month)] = flt(row.amount, 2)
	keys = [_month_key(month.year, month.month) for month in months]
	return [
		{"currency": currency, "months": [{"month": key, "amount": series.get(key, 0.0)} for key in keys]}
		for currency, series in sorted(by_currency.items())
	]


def _top_courses() -> list[dict]:
	rows = frappe.db.sql(
		"""
		SELECT
			e.course,
			c.title,
			COUNT(e.name) AS enrollments,
			SUM(CASE WHEN e.progress >= 100 THEN 1 ELSE 0 END) AS completions,
			AVG(COALESCE(e.progress, 0)) AS average_progress
		FROM `tabLMS Enrollment` e
		INNER JOIN `tabLMS Course` c ON c.name = e.course
		GROUP BY e.course, c.title
		ORDER BY enrollments DESC, c.title
		LIMIT %(limit)s
		""",
		{"limit": TOP_COURSE_LIMIT},
		as_dict=True,
	)
	return [_metric_row(row) for row in rows]


def _course_metrics(courses: list[str]) -> list[dict]:
	"""The same numbers for the named courses, those nobody has joined included."""
	if not courses:
		return []
	rows = frappe.db.sql(
		"""
		SELECT
			c.name AS course,
			c.title,
			COUNT(e.name) AS enrollments,
			SUM(CASE WHEN e.progress >= 100 THEN 1 ELSE 0 END) AS completions,
			AVG(COALESCE(e.progress, 0)) AS average_progress
		FROM `tabLMS Course` c
		LEFT JOIN `tabLMS Enrollment` e ON e.course = c.name
		WHERE c.name IN %(courses)s
		GROUP BY c.name, c.title
		ORDER BY enrollments DESC, c.title
		""",
		{"courses": tuple(courses)},
		as_dict=True,
	)
	return [_metric_row(row) for row in rows]


def _metric_row(row: frappe._dict) -> dict:
	enrollments = cint(row.enrollments)
	completions = cint(row.completions)
	return {
		"course": row.course,
		"title": row.title,
		"enrollments": enrollments,
		"completions": completions,
		# None, not zero, when there is nobody to measure.
		"completion_rate": _percent(completions, enrollments),
		"average_progress": flt(row.average_progress, 1) if enrollments else None,
	}


def _at_risk_learners(days: int, percent: float) -> dict:
	"""Oldest enrollments first, capped at AT_RISK_LIMIT; `total` counts them all."""
	now = now_datetime()
	# Only lessons still in the course outline count, as in the course's own progress.
	rows = frappe.db.sql(
		"""
		SELECT
			e.name AS enrollment,
			e.member,
			e.member_name,
			e.course,
			c.title AS course_title,
			e.creation AS enrolled_on,
			COALESCE(done.lessons_completed, 0) AS lessons_completed,
			outline.total_lessons,
			COUNT(*) OVER () AS total
		FROM `tabLMS Enrollment` e
		INNER JOIN `tabLMS Course` c ON c.name = e.course
		INNER JOIN (
			SELECT cr.parent AS course, COUNT(DISTINCT lr.lesson) AS total_lessons
			FROM `tabChapter Reference` cr
			INNER JOIN `tabLesson Reference` lr ON lr.parent = cr.chapter
			WHERE cr.parenttype = %(course_doctype)s
			GROUP BY cr.parent
		) outline ON outline.course = e.course
		LEFT JOIN (
			SELECT p.member, p.course, COUNT(DISTINCT p.lesson) AS lessons_completed
			FROM `tabLMS Course Progress` p
			INNER JOIN `tabChapter Reference` cr
				ON cr.parent = p.course AND cr.parenttype = %(course_doctype)s
			INNER JOIN `tabLesson Reference` lr ON lr.parent = cr.chapter AND lr.lesson = p.lesson
			WHERE p.status = %(complete)s
			GROUP BY p.member, p.course
		) done ON done.member = e.member AND done.course = e.course
		WHERE e.creation < %(enrolled_before)s
			AND COALESCE(e.member_type, %(student)s) = %(student)s
			AND (e.access_until IS NULL OR e.access_until > %(now)s)
			AND COALESCE(done.lessons_completed, 0) * 100 < %(percent)s * outline.total_lessons
		ORDER BY e.creation, e.name
		LIMIT %(limit)s
		""",
		{
			"course_doctype": "LMS Course",
			"complete": "Complete",
			"student": "Student",
			"enrolled_before": add_days(now, -days),
			"now": now,
			"percent": percent,
			"limit": AT_RISK_LIMIT,
		},
		as_dict=True,
	)
	learners = [
		{
			"enrollment": row.enrollment,
			"member": row.member,
			"member_name": row.member_name or row.member,
			"course": row.course,
			"course_title": row.course_title,
			"enrolled_on": row.enrolled_on,
			"days_enrolled": (now - get_datetime(row.enrolled_on)).days,
			"completion_percent": flt(cint(row.lessons_completed) * 100 / cint(row.total_lessons), 1),
		}
		for row in rows
	]
	return {
		"after_days": days,
		"below_percent": percent,
		"total": cint(rows[0].total) if rows else 0,
		"learners": learners,
	}


def _course_report_rows(course: str) -> list[list]:
	"""The header row, then one row per enrollment, newest first."""
	lessons = _course_lesson_names(course)
	query, fields, Enrollment, _orders = _course_students_query(course, lessons, None, None)
	students = [
		_student_row(row, len(lessons))
		for row in _newest_first(query.select(*fields), Enrollment).run(as_dict=True)
	]
	quizzes, scores = _quiz_scores(course)

	header = [
		_("Name"),
		_("Email"),
		_("Enrolled on"),
		_("Lessons completed"),
		_("Total lessons"),
		_("Progress (%)"),
		_("Certificate"),
		*(f"{title} (%)" for title in quizzes.values()),
		_("Average quiz score (%)"),
	]
	rows = [header]
	for student in students:
		own = scores.get(student["member"], {})
		rows.append(
			[
				student["member_name"],
				student["email"],
				get_datetime(student["enrolled_on"]).strftime("%d/%m/%Y"),
				student["lessons_completed"],
				len(lessons),
				flt(student["progress"], 2),
				student["certificate"],
				*(own.get(quiz) for quiz in quizzes),
				flt(sum(own.values()) / len(own), 2) if own else None,
			]
		)
	# Names and titles are typed by users, so no cell may run as a formula.
	return [[sheet_cell(cell) for cell in row] for row in rows]


def _quiz_scores(course: str) -> tuple[dict, dict]:
	"""`{quiz: title}` in title order, and each member's best percentage per quiz.

	Covers the course's own quizzes and any other quiz answered inside the course."""
	own = frappe.get_all("LMS Quiz", filters={"course": course}, fields=["name", "title"], as_list=True)
	titles = dict(own)
	rows = frappe.db.sql(
		"""
		SELECT
			s.member,
			s.quiz,
			MAX(COALESCE(q.title, s.quiz_title)) AS title,
			MAX(s.percentage) AS score
		FROM `tabLMS Quiz Submission` s
		LEFT JOIN `tabLMS Quiz` q ON q.name = s.quiz
		WHERE s.course = %(course)s
		GROUP BY s.member, s.quiz
		""",
		{"course": course},
		as_dict=True,
	)
	scores = {}
	for row in rows:
		titles.setdefault(row.quiz, row.title or row.quiz)
		scores.setdefault(row.member, {})[row.quiz] = flt(row.score, 2)
	ordered = sorted(titles.items(), key=lambda item: (item[1] or item[0]).lower())
	return dict(ordered), scores
