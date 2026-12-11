# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt
"""The Quiz Submissions list, handed to the browser as a file.

Same access as the list itself: the rows are read the way the list reads them, and
only someone whose reach on the list goes beyond their own submissions — a quiz's
authors, course and batch staff, an organisation's supervisors, a Moderator — can
take them away. A learner holding only their own rows is refused; the export is a
staff tool, not a roundabout way to one's own answers.
"""

import frappe
from frappe import _
from frappe.utils import cint

from lms.lms.dashboard.common import MAX_EXPORT_ROWS, _display_datetime, _validate_student_order
from lms.lms.downloads import send_grid
from lms.lms.permissions import (
	_is_unrestricted,
	can_administer_assessment,
	can_author_course,
	can_manage_organisation,
)

QUIZ_ORDER_FIELDS = ("member", "member_name", "quiz_title", "score", "percentage", "creation")

SUBMISSION_FIELDS = [
	"name",
	"member",
	"member_name",
	"quiz_title",
	"score",
	"score_out_of",
	"percentage",
	"passing_percentage",
	"submission_reason",
	"violation_count",
	"creation",
]

RESULT_FIELDS = ["parent", "question_name", "question_type", "answer", "is_correct", "marks", "marks_out_of"]


@frappe.whitelist()
def export_quiz_submissions(
	quiz: str | None = None,
	member: str | None = None,
	course: str | None = None,
	order_by: str | None = None,
	order: str | None = None,
	file_format: str = "xlsx",
) -> None:
	"""The Quiz Submissions list as the staff member filtered it — its quiz, member and
	course filters and its order — as an Excel or CSV download."""
	quiz = _validate_scope(quiz, "quiz")
	member = _validate_scope(member, "member")
	course = _validate_scope(course, "course")
	order_by, order = _validate_student_order(order_by, order, QUIZ_ORDER_FIELDS, "creation")
	scope = _scope(quiz, member, course)
	_check_export_access(scope)

	_check_export_cap(frappe.db.count("LMS Quiz Submission", scope))
	submissions = frappe.get_list(
		"LMS Quiz Submission",
		filters=scope,
		fields=SUBMISSION_FIELDS,
		order_by=f"{order_by} {order}",
		limit_page_length=MAX_EXPORT_ROWS,
	)
	summary_rows, answer_rows = quiz_export_rows(submissions, _results_by_submission(submissions))
	quiz_title = frappe.db.get_value("LMS Quiz", quiz, "title") if quiz else None
	send_grid(
		filename_stem=f"{quiz_title or 'quiz'} submissions",
		header=_summary_header(),
		rows=summary_rows,
		file_format=file_format,
		sheet_name=_("Summary"),
		extra_sheets=[(_("Answers"), _answers_header(), answer_rows)] if file_format == "xlsx" else None,
	)


def quiz_export_rows(
	submissions: list[dict], results_by_submission: dict[str, list[dict]]
) -> tuple[list[list], list[list]]:
	"""The export's rows, exactly as the sheets hold them: one summary row per
	submission, and one row per question a submission answered, both columns in the
	sheets' order. Submissions missing from `results_by_submission` answered nothing
	the sheets can show, so they contribute no answer rows."""
	summary_rows = []
	answer_rows = []
	for submission in submissions:
		percentage = submission.get("percentage")
		summary_rows.append(
			[
				submission.get("member"),
				submission.get("member_name"),
				submission.get("quiz_title"),
				submission.get("score"),
				submission.get("score_out_of"),
				percentage,
				_pass_or_fail(percentage, submission.get("passing_percentage")),
				submission.get("submission_reason"),
				submission.get("violation_count"),
				_display_datetime(submission.get("creation")),
			]
		)
		for result in results_by_submission.get(submission.get("name"), []):
			answer_rows.append(
				[
					submission.get("member"),
					submission.get("quiz_title"),
					result.get("question_name"),
					result.get("question_type"),
					result.get("answer"),
					_("Yes") if result.get("is_correct") else _("No"),
					result.get("marks"),
					result.get("marks_out_of"),
				]
			)
	return summary_rows, answer_rows


def _pass_or_fail(percentage, passing_percentage) -> str:
	"""The quiz's own bar: at or above it passes — the boundary included — and a quiz
	that names no bar passes everyone."""
	if passing_percentage is None or passing_percentage == 0:
		return _("Pass")
	return _("Pass") if (percentage or 0) >= passing_percentage else _("Fail")


def _validate_scope(value, label: str) -> str | None:
	"""A filter the list reads: absent when blank, refused when it is not text."""
	if value is None or value == "":
		return None
	if not isinstance(value, str):
		frappe.throw(
			_("Pass the {0} name as text.").format(_(label)), title=_("Invalid {0}").format(_(label))
		)
	return value


def _scope(quiz: str | None, member: str | None, course: str | None) -> dict:
	"""The filters the list reads — each only when named."""
	scope = {}
	if quiz:
		scope["quiz"] = quiz
	if member:
		scope["member"] = member
	if course:
		scope["course"] = course
	return scope


def _check_export_access(scope: dict) -> None:
	"""The list's own access, with the staff half of it: the rows are read under the
	same permission-checked query the list reads under, and the caller must reach the
	list beyond their own submissions — which a learner never does, so they are
	refused before the file is even shaped."""
	user = frappe.session.user
	if _is_unrestricted(user):
		return
	# The reach that matters is staff reach, so the caller's own rows don't count
	# towards it; a scope already naming the caller is their own rows alone.
	exists_scope = dict(scope)
	exists_scope["member"] = ("!=", user)
	if frappe.get_list("LMS Quiz Submission", filters=exists_scope, limit_page_length=1):
		return
	# On an empty scope the rows cannot prove reach — a quiz nobody has submitted
	# to shows no other member's row even to its own staff — so the scope's own
	# target decides. Nothing beyond the caller's reach is revealed: the rows are
	# still read under the permission-checked frappe.get_list.
	if scope.get("quiz") and can_administer_assessment("LMS Quiz", scope["quiz"], user=user):
		return
	if scope.get("course") and (
		can_author_course(scope["course"], user=user) or can_manage_organisation(scope["course"], user=user)
	):
		return
	frappe.throw(
		_("Only staff who can see the Quiz Submissions list can export its submissions."),
		frappe.PermissionError,
		title=_("Not permitted"),
	)


def _check_export_cap(total) -> None:
	"""The cap every dashboard export holds: a list beyond it is refused rather than
	silently cut, so the file never reads as complete while missing rows."""
	if cint(total) > MAX_EXPORT_ROWS:
		frappe.throw(
			_(
				"The list holds {0} submissions; an export can hold at most {1}. Narrow the quiz, member or course filters."
			).format(cint(total), MAX_EXPORT_ROWS),
			title=_("Too many submissions"),
		)


def _results_by_submission(submissions: list[dict]) -> dict[str, list[dict]]:
	"""Each submission's `LMS Quiz Result` rows, keyed by its name, in the order the
	quiz asked its questions."""
	if not submissions:
		return {}
	results = frappe.get_all(
		"LMS Quiz Result",
		filters={"parent": ("in", [submission["name"] for submission in submissions])},
		fields=RESULT_FIELDS,
		order_by="parent asc, idx asc",
	)
	grouped: dict[str, list[dict]] = {}
	for result in results:
		grouped.setdefault(result["parent"], []).append(result)
	return grouped


def _summary_header() -> list[str]:
	return [
		_("Member"),
		_("Member name"),
		_("Quiz title"),
		_("Score"),
		_("Score out of"),
		_("Percentage"),
		_("Result"),
		_("Submission reason"),
		_("Violations"),
		_("Created on"),
	]


def _answers_header() -> list[str]:
	return [
		_("Member"),
		_("Quiz title"),
		_("Question name"),
		_("Question type"),
		_("Answer"),
		_("Is correct"),
		_("Marks"),
		_("Marks out of"),
	]
