# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""Certificates for an organisation, in one go, and its training-record export.

An organisation Admin certifies every member who finished the organisation's
course without walking the roster one click at a time; a reader hands the
organisation its certificates as an Excel or CSV file. The per-student issue
is the course dashboard's own, so the bulk run certifies by exactly the rule
a single click does -- finished the course, certification on, not already
certified -- and one refused member never stops the run.
"""

import frappe
from frappe import _
from frappe.utils import add_days, cint, formatdate, get_url, getdate

from lms.lms.dashboard.course import issue_course_certificate
from lms.lms.downloads import send_grid
from lms.lms.permissions import (
	_members_of,
	can_manage_course_dashboard,
	user_organisations,
)
from lms.lms.utils import has_moderator_role

CERTIFICATE_HEADER = (
	"Member",
	"Course",
	"Issued on",
	"Expires on",
	"Status",
	"Verification link",
	"Verification code",
	"Published",
)


@frappe.whitelist(methods=["POST"])
def issue_organisation_certificates(organisation: str, course: str) -> dict:
	"""Certify every member of the organisation who has finished the course.

	The course's dashboard gate speaks first: only the course's instructors and
	Moderators run this. Then the course must be the organisation's own. Each
	member is certified inside a savepoint, so a member the rule refuses leaves
	nothing behind and counts as skipped, and one that fails for no reason the
	dashboard can name is logged and skipped the same way.
	"""
	if not can_manage_course_dashboard(course):
		frappe.throw(
			_("Only this course's instructors and Moderators can issue certificates."),
			frappe.PermissionError,
			title=_("Not permitted"),
		)
	if frappe.db.get_value("LMS Course", course, "organisation") != organisation:
		frappe.throw(_("This course does not belong to {0}.").format(organisation), frappe.ValidationError)

	members = _members_of([organisation])
	enrollments, certified = [], set()
	if members:
		enrollments = frappe.get_all(
			"LMS Enrollment",
			filters={"course": course, "member": ("in", members)},
			fields=["name", "member"],
			order_by="member asc",
		)
		certified = set(
			frappe.get_all(
				"LMS Certificate", filters={"course": course, "member": ("in", members)}, pluck="member"
			)
		)

	issued = skipped = 0
	for enrollment in enrollments:
		if enrollment.member in certified:
			skipped += 1
			continue
		try:
			frappe.db.savepoint("issue")
			issue_course_certificate(course, enrollment.name)
		except (frappe.ValidationError, frappe.PermissionError):
			# The dashboard refused this one: not finished, certification off, not
			# a learner the caller may certify. A refusal of one is not a failure
			# of the run.
			frappe.db.rollback(save_point="issue")
			skipped += 1
		except Exception:
			frappe.db.rollback(save_point="issue")
			frappe.log_error(title="organisation-certificate-issue")
			skipped += 1
		else:
			frappe.db.release_savepoint("issue")
			issued += 1

	_log_the_run(issued, organisation, course)
	return {"issued": issued, "skipped": skipped}


def _log_the_run(issued: int, organisation: str, course: str) -> None:
	"""One Activity Log row for the run, so the organisation's Admin leaves a
	trail of what was issued, the way a sign-in link handed out leaves one."""
	course_title = frappe.db.get_value("LMS Course", course, "title")
	organisation_name = frappe.db.get_value("LMS Organisation", organisation, "organisation_name")
	frappe.get_doc(
		{
			"doctype": "Activity Log",
			"user": frappe.session.user,
			"status": "Success",
			"subject": _("Issued {0} certificates for {1} ({2})").format(
				issued, course_title, organisation_name
			),
		}
	).insert(
		ignore_permissions=True
	)  # nosemgrep: lms-unjustified-ignore-permissions - the endpoint authorised the caller above; the run is recorded for the organisation's Admin


@frappe.whitelist(methods=["GET"])
def export_organisation_records(organisation: str, file_format: str = "xlsx") -> None:
	"""The organisation's certificates as an Excel or CSV download.

	The readers are the organisation's own people and the site's Moderators, as
	for the member list. One row per certificate, a member's oldest first.
	"""
	if not (has_moderator_role() or organisation in user_organisations()):
		frappe.throw(_("You do not have an organisation role."), frappe.PermissionError)

	organisation_name = frappe.db.get_value("LMS Organisation", organisation, "organisation_name")
	if not organisation_name:
		frappe.throw(
			_("No organisation found with the name {0}.").format(organisation), frappe.ValidationError
		)
	send_grid(
		filename_stem=f"{organisation_name} certificates",
		header=[_(column) for column in CERTIFICATE_HEADER],
		rows=_certificate_rows(organisation),
		file_format=file_format,
		sheet_name=_("Certificates"),
	)


def _certificate_rows(organisation: str) -> list[list]:
	"""One row per certificate of the organisation, by member name then issue
	date, with the dates as DD/MM/YYYY whatever the site's own format is.

	The verification link is the public verify page. The code itself is typed
	there and posted in the request body -- it never travels in a URL, so the
	link carries no code; the code stands in a column of its own, as it does on
	the certificate, so a sponsor can check a filed record line by line.
	"""
	today = getdate()
	verify_link = f"{get_url().rstrip('/')}/lms/certificates/verify"
	certificates = frappe.get_all(
		"LMS Certificate",
		filters={"organisation": organisation},
		fields=[
			"member_name",
			"course_title",
			"issue_date",
			"expiry_date",
			"published",
			"verification_code",
		],
		order_by="member_name asc, issue_date asc",
	)
	return [
		[
			certificate.member_name,
			certificate.course_title,
			formatdate(certificate.issue_date, "dd/MM/yyyy"),
			formatdate(certificate.expiry_date, "dd/MM/yyyy"),
			_expiry_status(certificate.expiry_date, today),
			verify_link,
			certificate.verification_code,
			_("Yes") if cint(certificate.published) else _("No"),
		]
		for certificate in certificates
	]


def _expiry_status(expiry_date, today) -> str:
	if not expiry_date:
		return _("No expiry")
	expiry = getdate(expiry_date)
	if expiry < today:
		return _("Expired")
	if expiry <= add_days(today, 90):
		return _("Expiring within 90 days")
	return _("Valid")
