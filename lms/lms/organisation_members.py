# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""Organisation membership management for the SPA's Organisation settings.

An org Admin sees the people of the organisations they administer, adds an
existing user or a brand-new person (account, membership and welcome mail in
one step), switches a membership's active flag, and hands a member who never
signed in a password-setup link or a fresh invitation mail. A Supervisor sees
the same rows read-only; ConcreteInfo's Moderators see every organisation.
Admin memberships themselves stay a desk matter: an Admin row decides tenancy,
so these endpoints refuse to assign it.
"""

import frappe
from frappe import _
from frappe.utils import cint, escape_html, get_url, random_string, validate_email_address
from pypika import functions as fn

from lms.lms.branded_mail import app_name
from lms.lms.bulk_enrollment import require_user
from lms.lms.participant_import import password_setup_link, send_password_setup_mail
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
	knows when an account itself is switched off, and the member's last sign-in,
	so the UI can spot the people who never got in. A caller with no
	organisation role at all is refused.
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
			fields=["name", "email", "enabled", "last_login"],
		)
	}
	last_nudges = _last_nudges_by_member(rows)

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
				"last_login": member.last_login if member else None,
				"user_enabled": bool(member.enabled) if member else False,
				"last_nudge": last_nudges.get((row.organisation, row.member)),
			}
		)
	return {"readonly": readonly, "members": members}


def _last_nudges_by_member(rows) -> dict:
	"""The newest `LMS Nudge.sent_on` per (organisation, member): one query for
	every row, not one per member. A member never nudged reads as None."""
	if not rows:
		return {}
	Nudge = frappe.qb.DocType("LMS Nudge")
	query = (
		frappe.qb.from_(Nudge)
		.select(Nudge.organisation, Nudge.member, fn.Max(Nudge.sent_on).as_("last_nudge"))
		.groupby(Nudge.organisation, Nudge.member)
	)
	organisations = sorted({row.organisation for row in rows})
	if organisations:
		query = query.where(Nudge.organisation.isin(organisations))
	return {(row.organisation, row.member): row.last_nudge for row in query.run(as_dict=True)}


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
			send_password_setup_mail(
				user_name=email,
				subject=_("Welcome to {0}").format(organisation_row.organisation_name),
				intro=_(
					"Your {0} account has been created. Set your password once with the button"
					" below, then sign in at {1}/lms with this email."
				).format(escape_html(organisation_row.organisation_name), get_url().rstrip("/"))
				+ " "
				+ _('If the link stops working, use "Forgot Password" on the sign-in page.'),
				copy_owner=False,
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


@frappe.whitelist(methods=["POST"])
def get_member_sign_in_link(organisation: str, member: str) -> dict:
	"""A one-click password-setup link for a member, to hand over directly.

	The link lets whoever holds it set this member's password, so it is for the
	organisation's own people only; anybody else who could ask for it is
	refused. Each call issues a new link and replaces any earlier one, so only
	the link handed out last works. The issue itself lands in the Activity Log,
	so an Admin handing links to people who never signed in leaves a trail.
	"""
	_require_member(organisation, member)
	frappe.get_doc(
		{
			"doctype": "Activity Log",
			"user": frappe.session.user,
			"status": "Success",
			"subject": _("Sign-in link issued for {0} ({1})").format(member, organisation),
		}
	).insert(
		ignore_permissions=True
	)  # nosemgrep: lms-unjustified-ignore-permissions - the endpoint authorised the caller as the organisation's Admin; organisation roles have no desk and no DocPerm
	return {"member": member, "link": password_setup_link(member)}


@frappe.whitelist(methods=["POST"])
def resend_member_invitation(organisation: str, member: str) -> dict:
	"""Mail the member a fresh one-click password-setup link.

	Each call mails a new link and replaces any earlier one, so only the link
	in the last mail works.
	"""
	_require_member(organisation, member)
	subject, intro = _invitation_mail_text(organisation)
	send_password_setup_mail(user_name=member, subject=subject, intro=intro)
	return {"member": member, "sent": 1}


def _invitation_mail_text(organisation: str) -> tuple[str, str]:
	"""The subject and the intro of the invitation mail a member is sent.

	Shared by this endpoint and the scheduled nudge, so a member is invited in
	the same words whichever of the two mails it is. The organisation's name is
	the only part anyone controls, so that is the only part escaped; the intro
	is HTML for the caller, as `send_password_setup_mail` expects.
	"""
	return (
		_("Set your password to sign in to {0}").format(app_name()),
		_(
			"You are a member of {0}. Set your password with the button below, then"
			" sign in at {1}/lms with this email."
		).format(escape_html(organisation), get_url().rstrip("/")),
	)


def _may_manage(organisation: str) -> None:
	"""The caller administers this organisation, or moderates the site.

	Guest is refused outright: an endpoint that changes an organisation is not
	for the unsigned.
	"""
	if frappe.session.user == "Guest" or (
		not has_moderator_role() and organisation not in administered_organisations()
	):
		frappe.throw(_("You do not administer this organisation."), frappe.PermissionError)


def _require_member(organisation: str, member: str) -> None:
	"""The caller manages this organisation and the named person is one of its
	members on an enabled account.

	`_may_manage` speaks first, so a Supervisor and another organisation's
	Admin are refused with the permission error before anything about the
	member is said. The member checks run in that order too: a caller who may
	manage the organisation is told only whether the person belongs to it and
	their account works — both already visible on the section's own list.
	"""
	_may_manage(organisation)
	if not frappe.db.exists("LMS Organisation Member", {"organisation": organisation, "member": member}):
		frappe.throw(
			_("No membership row for {0} in {1}.").format(member, organisation), frappe.ValidationError
		)
	if not frappe.db.exists("User", {"name": member, "enabled": 1}):
		frappe.throw(_("This member has no enabled account."), frappe.ValidationError)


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
