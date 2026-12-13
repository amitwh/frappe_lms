# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt
"""A learner's own data, and its erasure.

India's DPDP Act makes a data principal's request for a copy of their data and
for its erasure a duty on the site. Neither had a path before this module:
`export_learner_data` gathers everything the LMS holds about one person, and
`erase_learner_data` removes what may be removed and anonymises what the
training record has to keep.

Erasure is deliberately not "delete the account". Enrolments, course progress
and certificates are the training record a client may be audited on, and the
certificate's public verification has to keep working. The account is disabled
and stripped of every personal detail; content the learner wrote (notes, free
text answers, programming submissions, uploaded files) is deleted; the name on
records that must stay becomes "Erased learner". The email address is the
User's primary key and is retained so those records keep their link, which is
recorded in the Activity Log entry this writes.

Both endpoints are staff-only: a Moderator exports any learner and erases any
learner; the learner may export their own data but not erase it. An
organisation Admin is not staff for this purpose -- a request that reaches one
organisation's Admin may involve records another organisation holds.
"""

import json

import frappe
from frappe import _
from frappe.utils import get_url, now_datetime

from lms.lms.utils import has_moderator_role

ERASED_NAME = "Erased learner"
ERASE_CONFIRMATION = "ERASE"

# Records that belong to the learner as content, and go on erasure.
LEARNER_CONTENT = (
	("LMS Lesson Note", "member"),
	("LMS Assignment Submission", "member"),
	("LMS Programming Exercise Submission", "member"),
	("LMS Lesson Question", "owner"),
	("LMS Lesson Answer", "owner"),
	("LMS Course Review", "owner"),
	("LMS Batch Feedback", "member"),
	("LMS Video Watch Duration", "member"),
	("LMS Point Event", "member"),
	("LMS Course Interest", "user"),
)

# Records that stay as the training record. Each stores copies of the person's
# identity; erasure replaces those copies with the erased name, so the row is
# no longer about an identifiable person. The list is every member-keyed
# doctype that carries a name, username or image copy.
MEMBER_COPY_DOCTYPES = (
	"LMS Enrollment",
	"LMS Quiz Submission",
	"LMS Assignment Submission",
	"LMS Programming Exercise Submission",
	"LMS Certificate",
	"LMS Organisation Member",
	"LMS Batch Enrollment",
	"LMS Course Progress",
	"LMS Live Class Participant",
	"LMS Video Watch Duration",
	"LMS Batch Feedback",
	"LMS Certificate Request",
	"LMS Certificate Evaluation",
	"LMS Nudge",
	"LMS Session Attendance",
	"LMS Badge Assignment",
	"LMS WhatsApp Message",
)


@frappe.whitelist(methods=["POST"])
def export_learner_data(member: str) -> dict:
	"""Everything the LMS holds about `member`, as one JSON-ready dict.

	The learner may export their own data; staff (a Moderator) may export
	anyone's. Nothing is written: the response is the export.
	"""
	_require_export_access(member)
	if not frappe.db.exists("User", member):
		frappe.throw(_("No user found with the name {0}.").format(member), frappe.ValidationError)

	profile = frappe.db.get_value(
		"User",
		member,
		[
			"name",
			"full_name",
			"first_name",
			"last_name",
			"email",
			"mobile_no",
			"user_image",
			"bio",
			"location",
			"enabled",
			"creation",
			"last_login",
			"lms_organisation",
		],
		as_dict=True,
	)
	data = {
		"exported_on": now_datetime(),
		"site": get_url().rstrip("/"),
		"profile": profile,
		"organisations": frappe.get_all(
			"LMS Organisation Member",
			filters={"member": member},
			fields=["organisation", "role", "active", "from_date", "to_date", "creation"],
		),
		"enrollments": frappe.get_all(
			"LMS Enrollment",
			filters={"member": member},
			fields=["course", "current_lesson", "progress", "role", "creation"],
		),
		"course_progress": frappe.get_all(
			"LMS Course Progress",
			filters={"member": member},
			fields=["course", "chapter", "lesson", "status", "creation"],
		),
		"quiz_submissions": frappe.get_all(
			"LMS Quiz Submission",
			filters={"member": member},
			fields=[
				"quiz",
				"quiz_title",
				"course",
				"score",
				"score_out_of",
				"percentage",
				"passing_percentage",
				"creation",
			],
		),
		"assignment_submissions": frappe.get_all(
			"LMS Assignment Submission",
			filters={"member": member},
			fields=[
				"assignment",
				"assignment_title",
				"course",
				"status",
				"answer",
				"comments",
				"creation",
			],
		),
		"programming_submissions": frappe.get_all(
			"LMS Programming Exercise Submission",
			filters={"member": member},
			fields=["exercise", "exercise_title", "status", "code", "creation"],
		),
		"notes": frappe.get_all(
			"LMS Lesson Note",
			filters={"member": member},
			fields=["course", "lesson", "note", "highlighted_text", "creation"],
		),
		"lesson_questions": frappe.get_all(
			"LMS Lesson Question",
			filters={"owner": member},
			fields=["lesson", "course", "question", "creation"],
		),
		"lesson_answers": frappe.get_all(
			"LMS Lesson Answer",
			filters={"owner": member},
			fields=["question", "answer", "accepted", "creation"],
		),
		"session_attendance": frappe.get_all(
			"LMS Session Attendance",
			filters={"member": member},
			fields=["course", "session_id", "session_date", "session_title", "status", "marked_on"],
		),
		"whatsapp_messages": frappe.get_all(
			"LMS WhatsApp Message",
			filters={"member": member},
			fields=["kind", "channel", "status", "course", "session_date", "sent_on", "body"],
		),
		"certificates": frappe.get_all(
			"LMS Certificate",
			filters={"member": member},
			fields=[
				"course",
				"course_title",
				"issue_date",
				"expiry_date",
				"verification_code",
				"published",
			],
		),
		"point_events": frappe.get_all(
			"LMS Point Event",
			filters={"member": member},
			fields=["event", "points", "ref_doctype", "ref_name", "awarded_on"],
		),
		"badges": frappe.get_all(
			"LMS Badge Assignment",
			filters={"member": member},
			fields=["badge", "badge_description", "issued_on"],
		),
		"batch_enrollments": frappe.get_all(
			"LMS Batch Enrollment",
			filters={"member": member},
			fields=["batch", "source", "creation"],
		),
		"payments": frappe.get_all(
			"LMS Payment",
			filters={"member": member},
			fields=[
				"payment_for_document_type",
				"payment_for_document",
				"amount",
				"currency",
				"payment_received",
				"billing_name",
				"creation",
			],
		),
		"live_class_participants": frappe.get_all(
			"LMS Live Class Participant",
			filters={"member": member},
			fields=["live_class", "member_name", "joined_at"],
		),
		"video_watch": frappe.get_all(
			"LMS Video Watch Duration",
			filters={"member": member},
			fields=["course", "lesson", "watch_time", "creation"],
		),
		"certificate_requests": frappe.get_all(
			"LMS Certificate Request",
			filters={"member": member},
			fields=["course", "member_name", "creation"],
		),
		"certificate_evaluations": frappe.get_all(
			"LMS Certificate Evaluation",
			filters={"member": member},
			fields=["course", "member_name", "creation"],
		),
		"download_logs": frappe.get_all(
			"LMS Download Log",
			filters={"member": member},
			fields=["document_asset", "ip_address", "logged_at"],
		),
		"program_members": frappe.get_all(
			"LMS Program Member",
			filters={"member": member},
			fields=["parent", "full_name", "progress"],
		),
		"nudges": frappe.get_all(
			"LMS Nudge",
			filters={"member": member},
			fields=["kind", "course", "sent_on", "note"],
		),
		"files": frappe.get_all(
			"File",
			filters={"owner": member, "is_folder": 0},
			fields=["name", "file_name", "file_url", "is_private", "creation"],
		),
	}
	# frappe.as_json knows how to serialise datetimes; round-tripping through
	# json keeps the response a plain dict for the JSON encoder.
	return json.loads(frappe.as_json(data))


@frappe.whitelist(methods=["POST"])
def erase_learner_data(member: str, confirm: str) -> dict:
	"""Anonymise and disable `member`, and delete the content they wrote.

	`confirm` must be the literal word ERASE: an erasure cannot be undone, and
	a mis-typed call from a script should not be able to run it. Staff only.

	Returns the number of rows deleted per doctype, the files removed, and
	whether the account is now disabled.
	"""
	_require_erase_access()
	if (confirm or "").strip().upper() != ERASE_CONFIRMATION:
		frappe.throw(
			_("Type {0} to confirm the erasure.").format(ERASE_CONFIRMATION),
			frappe.ValidationError,
		)
	if not frappe.db.exists("User", member):
		frappe.throw(_("No user found with the name {0}.").format(member), frappe.ValidationError)
	if member in ("Administrator", "Guest"):
		frappe.throw(_("This account cannot be erased."), frappe.ValidationError)

	deleted = {}
	# Files first: the content rows below may only be links to them, and File's
	# own delete removes the stored blob. A file attached to authored content
	# (a course image, say) is not the learner's personal data even when they
	# uploaded it, so it stays; a profile image or a free upload goes.
	learner_doctypes = {doctype for doctype, _field in LEARNER_CONTENT}
	kept_files = 0
	files = frappe.get_all(
		"File",
		filters={"owner": member, "is_folder": 0},
		fields=["name", "attached_to_doctype"],
	)
	for file in files:
		if file.attached_to_doctype and file.attached_to_doctype not in (
			"User",
			*learner_doctypes,
		):
			kept_files += 1
			continue
		frappe.delete_doc("File", file.name, ignore_permissions=True, force=True)
	deleted["File"] = len(files) - kept_files

	for doctype, field in LEARNER_CONTENT:
		names = frappe.get_all(doctype, filters={field: member}, pluck="name")
		for name in names:
			frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)
		deleted[doctype] = len(names)

	# The learner's profile is a set of child tables under the account.
	for doctype in ("Education Detail", "Work Experience"):
		count = frappe.db.count(doctype, {"parent": member, "parenttype": "User"})
		frappe.db.delete(doctype, {"parent": member, "parenttype": "User"})
		deleted[doctype] = count

	# Proctoring events hang off the quiz submissions that stay as the record.
	submissions = frappe.get_all("LMS Quiz Submission", filters={"member": member}, pluck="name")
	violations = 0
	if submissions:
		violations = frappe.db.count("LMS Quiz Violation Log", {"quiz_submission": ("in", submissions)})
		frappe.db.delete("LMS Quiz Violation Log", {"quiz_submission": ("in", submissions)})
	deleted["LMS Quiz Violation Log"] = violations

	_anonymise_user(member)

	_scrub_member_copies(member)

	frappe.sessions.clear_sessions(user=member, force=True)
	frappe.get_doc(
		{
			"doctype": "Activity Log",
			"user": frappe.session.user,
			"status": "Success",
			"subject": _("Learner data erased for {0}; account disabled, training record anonymised").format(
				member
			),
		}
	).insert(ignore_permissions=True)

	return {"member": member, "deleted": deleted, "disabled": True, "anonymised": True}


def _scrub_member_copies(member: str) -> None:
	"""Replace every copied name, username and image the learner left behind.

	The rows themselves stay: they are the training record. The copies are what
	the members screen and the dashboards read, so leaving them would keep the
	person identifiable after the account was erased.
	"""
	for doctype in MEMBER_COPY_DOCTYPES:
		values = {}
		if frappe.db.has_column(doctype, "member_name"):
			values["member_name"] = ERASED_NAME
		if frappe.db.has_column(doctype, "member_username"):
			values["member_username"] = None
		if frappe.db.has_column(doctype, "member_image"):
			values["member_image"] = None
		if values:
			frappe.db.set_value(doctype, {"member": member}, values)

	# A programme membership copies the name as `full_name`; a payment copies it
	# as the billing name; a download log carries the address it came from.
	if frappe.db.has_column("LMS Program Member", "full_name"):
		frappe.db.set_value("LMS Program Member", {"member": member}, "full_name", ERASED_NAME)
	if frappe.db.has_column("LMS Payment", "billing_name"):
		frappe.db.set_value("LMS Payment", {"member": member}, "billing_name", ERASED_NAME)
	if frappe.db.has_column("LMS Download Log", "ip_address"):
		frappe.db.set_value("LMS Download Log", {"member": member}, "ip_address", None)

	# The outbox keeps the evidence that a message was sent, but not the number
	# it went to or the text, which greets the person by name.
	if frappe.db.has_column("LMS WhatsApp Message", "phone"):
		frappe.db.set_value(
			"LMS WhatsApp Message",
			{"member": member},
			{"member_name": ERASED_NAME, "phone": None, "body": ""},
		)


def _anonymise_user(member: str) -> None:
	"""Remove every personal detail from the account and disable sign-in."""
	frappe.db.set_value(
		"User",
		member,
		{
			"first_name": ERASED_NAME,
			"last_name": "",
			"full_name": ERASED_NAME,
			"mobile_no": None,
			"user_image": None,
			"bio": None,
			"location": None,
			"enabled": 0,
			"lms_organisation": None,
		},
	)
	frappe.clear_document_cache("User", member)


def _require_export_access(member: str) -> None:
	if has_moderator_role() or frappe.session.user == member:
		return
	frappe.throw(
		_("Only the learner or a site administrator may export this data."),
		frappe.PermissionError,
	)


def _require_erase_access() -> None:
	if not has_moderator_role():
		frappe.throw(
			_("Only a site administrator may erase learner data."),
			frappe.PermissionError,
		)
