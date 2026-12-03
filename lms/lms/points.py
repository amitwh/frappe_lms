# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""The append-only points ledger: rules, the award entry point, and the
doc-event handlers hooks.py wires in.

How much each event is worth lives in the LMS Point Rule single. It ships
with the spec defaults (10/25/40/100/15) but stays dormant: tabSingles has
no row for it until an operator opens it and saves, and until then award()
creates nothing at all -- the feature is off by default, not on with
default numbers. The first save switches it on; from then on the stored
numbers are the prices, and a stored 0 is a price too (that event records
zero-point rows), not a way back to dormancy (get_rule_points decides
this, fail closed).

Each ledger row names what it was awarded for. The ref conventions are
chosen so that the ledger's one-award-per-(member, event, ref_name) rule
is also the domain rule for the event:

=========== ========================== ====================================
event       ref                        why
=========== ========================== ====================================
lesson_     the LMS Course Progress    the completion record; a lesson is
complete    row                        completed once per member
quiz_first_ the LMS Quiz               the *first* pass: a second passing
pass                                   attempt for the same quiz finds the
                                       first award and returns it
assignment_ the LMS Assignment         one award per assignment however
on_time                                often the submission is regraded
course_     the LMS Course             one award per course, even if the
complete                               certificate is re-issued
question_   (no hook yet; award()      --
accepted    takes the question ref)
=========== ========================== ====================================

quiz_first_pass reads the passing mark off the submission row (frappe
stores both percentage and passing_percentage there, reqd), falling back
to the quiz's own field only if the stored one is missing.
assignment_on_time carries no due-date check: neither LMS Assignment nor
LMS Assignment Submission has a deadline field (only the
schedule_start/schedule_end availability window), so per the task brief
the award follows the Pass alone.

The handlers never swallow: award() is idempotent and its guards are
reads, so a hook that runs twice costs a query, and a real failure should
stop the host save rather than silently drop points.
"""

import frappe
from frappe.utils import cint

RULE_DOCTYPE = "LMS Point Rule"
EVENT_DOCTYPE = "LMS Point Event"

# event -> the field on the rule single that prices it
RULE_FIELDS = {
	"lesson_complete": "points_lesson_complete",
	"quiz_first_pass": "points_quiz_first_pass",
	"assignment_on_time": "points_assignment_on_time",
	"course_complete": "points_course_complete",
	"question_accepted": "points_question_accepted",
}


def should_award(existing_rows, member, event, ref_name) -> bool:
	"""The idempotency decision, pure: True when no row in ``existing_rows``
	is the same (member, event, ref_name) award.

	``existing_rows`` is any iterable of dict-like rows carrying those three
	keys -- the shape ``frappe.get_all`` returns. Kept frappe-free and
	side-effect-free so it is testable standalone (lms/lms/test_points_rules.py).
	"""
	for row in existing_rows or []:
		if row.get("member") == member and row.get("event") == event and row.get("ref_name") == ref_name:
			return False
	return True


def get_rule_points() -> dict[str, int] | None:
	"""The configured points per event, or None while the feature is off.

	Dormancy is "has the single ever been saved": frappe.db.get_singles_dict
	reads tabSingles directly, and only an operator's first save of LMS Point
	Rule writes rows there -- until then award() must create nothing at all.
	The values come off those same rows, cast to Int. A saved 0 is a price
	(zero-point rows are recorded), not dormancy, and an all-None sentinel
	cannot express this: on frappe v16 get_single_value casts a missing row
	through the fieldtype, cint(None) == 0, so "never saved" and "saved with
	zeros" read identically through it. No caching is involved either way:
	a save of the single is visible to the very next award.
	"""
	if not frappe.db.exists("DocType", RULE_DOCTYPE):
		return None
	saved = frappe.db.get_singles_dict(RULE_DOCTYPE, cast=True)
	if not saved:
		return None
	return {event: saved.get(field) for event, field in RULE_FIELDS.items()}


def award(member: str, event: str, ref_doctype: str, ref_name: str) -> str | None:
	"""Idempotently append one ledger row and return its name.

	Returns the name unchanged when the award already exists (no second row,
	no second point), and None -- creating nothing -- when the rule single
	is unconfigured or does not price this event. Inserts run with
	ignore_permissions: the doc-event hooks fire as the learner, who has no
	create permission on the ledger and should not need one.
	"""
	points = (get_rule_points() or {}).get(event)
	if points is None:
		return None

	existing = frappe.get_all(
		EVENT_DOCTYPE,
		filters={"member": member, "event": event},
		fields=["name", "member", "event", "ref_name"],
	)
	if not should_award(existing, member, event, ref_name):
		return next(
			row.name for row in existing if (row.member, row.event, row.ref_name) == (member, event, ref_name)
		)

	return (
		frappe.get_doc(
			{
				"doctype": EVENT_DOCTYPE,
				"member": member,
				"event": event,
				"points": points,
				"ref_doctype": ref_doctype,
				"ref_name": ref_name,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


# Doc-event handlers (lms/hooks.py doc_events). Each guards its own
# condition and delegates to award(); award()'s idempotency absorbs any
# repeated firing of the same event.


def on_course_progress_insert(doc, method=None):
	"""LMS Course Progress after_insert -> lesson_complete.

	Only a row inserted as Complete is a completion. The SCORM path that
	marks completion by updating an existing row writes it with
	frappe.db.set_value, which fires no doc events at all -- an after_insert
	wiring cannot see it (a known limit of this wiring, not of the ledger).
	"""
	if doc.status != "Complete":
		return
	award(doc.member, "lesson_complete", "LMS Course Progress", doc.name)


def on_quiz_submission_insert(doc, method=None):
	"""LMS Quiz Submission after_insert -> quiz_first_pass.

	Passed means the submission's percentage has reached the passing mark,
	the same comparison the quiz controller makes. Ref is the quiz, so the
	first pass is also the last one to score.
	"""
	passing_percentage = doc.passing_percentage
	if passing_percentage in (None, ""):
		passing_percentage = frappe.db.get_value("LMS Quiz", doc.quiz, "passing_percentage")
	if cint(doc.percentage) < cint(passing_percentage):
		return
	award(doc.member, "quiz_first_pass", "LMS Quiz", doc.quiz)


def on_assignment_submission_update(doc, method=None):
	"""LMS Assignment Submission on_update -> assignment_on_time.

	Regrading flips status more than once and on_update also fires on the
	insert itself; award()'s (member, event, assignment) check answers all
	of those with the one row. No due-date test: no deadline field exists
	on the assignment or its submission (see the module docstring).
	"""
	if doc.status != "Pass":
		return
	award(doc.member, "assignment_on_time", "LMS Assignment", doc.assignment)


def on_certificate_insert(doc, method=None):
	"""LMS Certificate after_insert -> course_complete.

	A batch certificate carries no course and awards nothing; a course
	certificate is ref'd to the course, so a re-issued certificate does not
	score twice.
	"""
	if not doc.course:
		return
	award(doc.member, "course_complete", "LMS Course", doc.course)
