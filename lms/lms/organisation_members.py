# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""Organisation membership management for the SPA's Organisation settings.

An org Admin sees the people of the organisations they administer, adds an
existing user or a brand-new person (account, membership and welcome mail in
one step), and switches a membership's active flag. A Supervisor sees the same
rows read-only; ConcreteInfo's Moderators see every organisation. Admin
memberships themselves stay a desk matter: an Admin row decides tenancy, so
these endpoints refuse to assign it.
"""

import frappe
from frappe import _
from frappe.utils import cint, escape_html, random_string, validate_email_address

from lms.lms.branded_mail import send_branded_mail
from lms.lms.bulk_enrollment import require_user
from lms.lms.permissions import (
	ORGANISATION_LEARNER,
	ORGANISATION_SUPERVISOR,
	administered_organisations,
	organisation_memberships,
)
from lms.lms.utils import has_moderator_role

# The roles an org Admin may hand out here; Admin decides tenancy and stays on the desk.
ASSIGNABLE_ROLES = (ORGANISATION_LEARNER, ORGANISATION_SUPERVISOR)


@frappe.whitelist()
def get_organisation_members() -> dict:
	"""The membership rows the caller may see, inactive ones included.

	A Moderator reads every organisation. An org Admin reads the organisations
	they administer; a Supervisor reads theirs too, but the response is marked
	readonly. Each row carries the member's email and enabled flag, so the UI
	knows when an account itself is switched off. A caller with no organisation
	role at all is refused.
	"""
	user = frappe.session.user
	if user == "Guest":
		frappe.throw(_("You do not have an organisation role."), frappe.PermissionError)

	readonly = False
	if has_moderator_role():
		organisations = None
	else:
		organisations = administered_organisations(user)
		if not organisations:
			organisations = sorted(
				{
					row.organisation
					for row in organisation_memberships(user)
					if row.role == ORGANISATION_SUPERVISOR
				}
			)
			readonly = True
		if not organisations:
			frappe.throw(_("You do not have an organisation role."), frappe.PermissionError)

	rows = frappe.get_all(
		"LMS Organisation Member",
		filters={"organisation": ("in", organisations)} if organisations else {},
		fields=["organisation", "member", "member_name", "role", "active", "from_date", "to_date"],
		order_by="organisation asc, member_name asc",
	)

	organisations_named = {
		row.name: row.organisation_name
		for row in frappe.get_all(
			"LMS Organisation",
			filters={"name": ("in", sorted({row.organisation for row in rows}))},
			fields=["name", "organisation_name"],
		)
	}
	users = {
		row.name: row
		for row in frappe.get_all(
			"User",
			filters={"name": ("in", sorted({row.member for row in rows if row.member}))},
			fields=["name", "email", "enabled"],
		)
	}

	members = []
	for row in rows:
		member = users.get(row.member)
		members.append(
			{
				"organisation": row.organisation,
				"organisation_name": organisations_named.get(row.organisation),
				"member": row.member,
				"member_name": row.member_name,
				"email": member.email if member else None,
				"role": row.role,
				"active": bool(row.active),
				"from_date": row.from_date,
				"to_date": row.to_date,
				"user_enabled": bool(member.enabled) if member else False,
			}
		)
	return {"readonly": readonly, "members": members}


@frappe.whitelist(methods=["POST"])
def add_organisation_member(
	organisation: str,
	role: str,
	member: str | None = None,
	full_name: str | None = None,
	email: str | None = None,
) -> dict:
	"""Add a person to an organisation, as a Learner or a Supervisor.

	The caller must be the organisation's Admin, or a Moderator. With `member`
	an existing, enabled User joins; with `email` alone a brand-new Website User
	is created and mailed a welcome. Either way the membership row goes in
	through the doctype, so the member's name and their tenant link stay in
	step; a second active row for the same person is refused there.
	"""
	_may_manage(organisation)

	organisation_row = frappe.db.get_value(
		"LMS Organisation", organisation, ["organisation_name", "active"], as_dict=True
	)
	if not organisation_row:
		frappe.throw(
			_("No organisation found with the name {0}.").format(organisation), frappe.ValidationError
		)
	if not organisation_row.active:
		frappe.throw(_("The organisation {0} is not active.").format(organisation), frappe.ValidationError)

	if role not in ASSIGNABLE_ROLES:
		frappe.throw(
			_("Assign the Admin role from the desk; it decides tenancy."),
			frappe.ValidationError,
		)

	if bool(member) == bool(email):
		frappe.throw(_("Pass either a member or an email."), frappe.ValidationError)

	if member:
		user = require_user(member)
		created_user = False
	else:
		if not validate_email_address(email):
			frappe.throw(_("Invalid email {0}.").format(email), frappe.ValidationError)
		if frappe.db.exists("User", email):
			# The person is already on the site: adding them costs no account and no mail.
			user = require_user(email)
			created_user = False
		else:
			user = _create_member_user(email, full_name)
			created_user = True
			send_branded_mail(
				recipients=email,
				subject=_("Welcome to {0}").format(organisation_row.organisation_name),
				message=_(
					'Your {0} account has been created. Use "Forgot Password" on the login page'
					" to set your password with this email."
				).format(organisation_row.organisation_name),
			)

	frappe.get_doc(
		{
			"doctype": "LMS Organisation Member",
			"organisation": organisation,
			"member": user.name,
			"role": role,
			"active": 1,
		}
	).insert(
		ignore_permissions=True
	)  # nosemgrep: lms-unjustified-ignore-permissions - the endpoint authorised the caller as the organisation's Admin; organisation roles have no desk and no DocPerm

	return {"member": user.name, "role": role, "created_user": created_user, "organisation": organisation}


@frappe.whitelist(methods=["POST"])
def set_organisation_member_active(organisation: str, member: str, active: bool) -> dict:
	"""Switch a membership's active flag; the doctype keeps the User's tenant link in step.

	The row is saved through the doctype, so its validation and the User's
	organisation sync run exactly as they do from the desk.
	"""
	_may_manage(organisation)

	name = frappe.db.get_value("LMS Organisation Member", {"organisation": organisation, "member": member})
	if not name:
		frappe.throw(
			_("No membership row for {0} in {1}.").format(member, organisation), frappe.ValidationError
		)

	row = frappe.get_doc("LMS Organisation Member", name)
	row.active = cint(active)
	row.save(
		ignore_permissions=True
	)  # nosemgrep: lms-unjustified-ignore-permissions - the endpoint authorised the caller as the organisation's Admin; organisation roles have no desk and no DocPerm
	return {"member": member, "active": bool(active)}


def _may_manage(organisation: str) -> None:
	"""The caller administers this organisation, or moderates the site.

	Guest is refused outright: an endpoint that changes an organisation is not
	for the unsigned.
	"""
	if frappe.session.user == "Guest" or (
		not has_moderator_role() and organisation not in administered_organisations()
	):
		frappe.throw(_("You do not administer this organisation."), frappe.PermissionError)


def _create_member_user(email: str, full_name: str | None) -> frappe._dict:
	"""A brand-new Website User for the organisation's person, the User doc.

	The account mirrors create_participant's, and carries the same
	user-creation-throttle bypass; the flag is scoped to this one insert.
	"""
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": escape_html(full_name or email.split("@", 1)[0]),
			"enabled": 1,
			"new_password": random_string(10),
			"user_type": "Website User",
		}
	)
	user.flags.ignore_permissions = True
	user.flags.ignore_password_policy = True
	was_in_import = frappe.flags.in_import
	frappe.flags.in_import = True
	try:
		user.insert()
	finally:
		frappe.flags.in_import = was_in_import
	return user
