# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Leaderboard API over the points ledger (lms.lms.points).

One whitelisted read: get_leaderboard. Who may call it with which scope is
decided here, not in the client:

- guests: nobody, any scope;
- course scope: logged-in users enrolled in that course (the Phase A
  access_until window applies -- an expired enrollment reads as not
  enrolled, exactly as at the lesson-content gates);
- batch scope: logged-in users enrolled in that batch;
- global scope (no course, no batch): LMS Students only.

Authors, evaluators and moderators see these boards the same way everyone
else does: by being part of the cohort. Scope sums are course-honest -- a
batch board counts only points earned in that batch's courses, by members
of that batch -- and every board is capped at 50 rows, highest total
first, ties broken by member for a stable order.
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Sum
from frappe.utils import cint, get_first_day, nowdate

from lms.lms.permissions import enrollment_is_current
from lms.lms.points import EVENT_DOCTYPE
from lms.lms.utils import get_membership

LEADERBOARD_LIMIT = 50
PERIODS = ("all", "month")


@frappe.whitelist()
def get_leaderboard(course: str | None = None, batch: str | None = None, period: str = "all") -> list:
	"""Points totals per member, highest first, at most 50 rows.

	:param course: restrict to one course's points (caller must be enrolled)
	:param batch: restrict to one batch's courses and members (caller must
		be enrolled in the batch)
	:param period: "all" or "month" -- month keeps the current calendar
		month's awards. awarded_on and the boundary are both stored
		system-timezone naive (System Settings time_zone, per frappe
		v16's now_datetime), so month edges are exact for every row this
		app awards; a row written naive in another zone (e.g. UTC from an
		integration) could sit up to one offset astride the edge
		(accepted for v1)
	"""
	_require_logged_in()
	# An empty querystring parameter is not a scope; coerce before deciding.
	course, batch = course or None, batch or None
	if period not in PERIODS:
		frappe.throw(_("period must be one of: {0}").format(", ".join(PERIODS)))
	if course and batch:
		frappe.throw(_("Pass either course or batch, not both."))

	event = frappe.qb.DocType(EVENT_DOCTYPE)
	user = frappe.qb.DocType("User")
	total = Sum(event.points).as_("points")
	# member_name, never member: the rows go to every cohort member, and a
	# login email is PII the board has no need to show. The query still groups
	# and tie-breaks on event.member internally — the identity just never
	# leaves the server.
	query = (
		frappe.qb.from_(event)
		.left_join(user)
		.on(user.name == event.member)
		.select(user.full_name.as_("member_name"), total)
		.groupby(event.member)
		.orderby(total, order=frappe.qb.desc)
		.orderby(event.member)
		.limit(LEADERBOARD_LIMIT)
	)

	if period == "month":
		query = query.where(event.awarded_on >= get_first_day(nowdate()))

	if course:
		_require_course_member(course)
		query = query.where(_events_of_courses(event, [course]))
	elif batch:
		_require_batch_member(batch)
		query = query.where(_events_of_courses(event, _batch_courses(batch)) & _batch_members(event, batch))
	elif "LMS Student" not in frappe.get_roles():
		frappe.throw(_("The global leaderboard is visible to LMS Students only."), frappe.PermissionError)

	rows = query.run(as_dict=True)
	for row in rows:
		row.points = cint(row.points)
	return rows


def _require_logged_in():
	if frappe.session.user in ("Guest", None):
		frappe.throw(_("Please log in to view a leaderboard."), frappe.PermissionError)


def _require_course_member(course: str):
	if not frappe.db.exists("LMS Course", course):
		frappe.throw(_("Course {0} was not found.").format(course), frappe.DoesNotExistError)
	membership = get_membership(course)
	if not (membership and enrollment_is_current(membership.name)):
		frappe.throw(
			_("You must be enrolled in this course to view its leaderboard."), frappe.PermissionError
		)


def _require_batch_member(batch: str):
	if not frappe.db.exists("LMS Batch", batch):
		frappe.throw(_("Batch {0} was not found.").format(batch), frappe.DoesNotExistError)
	if not frappe.db.exists("LMS Batch Enrollment", {"batch": batch, "member": frappe.session.user}):
		frappe.throw(_("You must be enrolled in this batch to view its leaderboard."), frappe.PermissionError)


def _batch_courses(batch: str) -> list[str]:
	# The plain child-table read, not utils.get_batch_courses: the caller is
	# already verified as a member, and the details projection would fetch
	# every course for the sake of its name.
	return frappe.get_all("Batch Course", {"parent": batch}, pluck="course")


def _batch_members(event, batch: str):
	enrollment = frappe.qb.DocType("LMS Batch Enrollment")
	return event.member.isin(
		frappe.qb.from_(enrollment).select(enrollment.member).where(enrollment.batch == batch)
	)


def _events_of_courses(event, courses: list[str]):
	"""The ledger rows that were earned inside `courses`, one branch per ref
	convention (see lms.lms.points): lesson completions via their progress
	row, quiz first passes and assignment awards via the assessment's own
	course, course completions directly. question_accepted refs carry no
	course and so never appear on a scoped board.

	An empty `courses` yields nothing rather than everything: a batch with
	no courses has no board (fail closed).
	"""
	if not courses:
		# ref_doctype is never empty on a ledger row, so this matches nothing.
		return event.ref_doctype == ""

	progress = frappe.qb.DocType("LMS Course Progress")
	quiz = frappe.qb.DocType("LMS Quiz")
	assignment = frappe.qb.DocType("LMS Assignment")
	return (
		(
			(event.ref_doctype == "LMS Course Progress")
			& event.ref_name.isin(
				frappe.qb.from_(progress).select(progress.name).where(progress.course.isin(courses))
			)
		)
		| (
			(event.ref_doctype == "LMS Quiz")
			& event.ref_name.isin(frappe.qb.from_(quiz).select(quiz.name).where(quiz.course.isin(courses)))
		)
		| (
			(event.ref_doctype == "LMS Assignment")
			& event.ref_name.isin(
				frappe.qb.from_(assignment).select(assignment.name).where(assignment.course.isin(courses))
			)
		)
		| ((event.ref_doctype == "LMS Course") & event.ref_name.isin(courses))
	)
