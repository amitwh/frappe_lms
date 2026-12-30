# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""Organisation membership management for the SPA's Organisation settings.

An org Admin sees the people of the organisations they administer, adds an
existing user or a brand-new person (account, membership and welcome mail in
one step), switches a membership's active flag, keeps each member's phone
number, and hands a member who never signed in a password-setup link, a fresh
invitation mail, or that link over WhatsApp. A Supervisor sees the same rows
read-only; ConcreteInfo's Moderators see every organisation. Admin
memberships themselves stay a desk matter: an Admin row decides tenancy, so
these endpoints refuse to assign it.
"""

import re
from datetime import timedelta
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import (
	cint,
	escape_html,
	formatdate,
	get_url,
	now_datetime,
	random_string,
	sbool,
	validate_email_address,
)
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

# What a hand-typed number carries around its digits: spaces, dots, dashes and
# brackets, none of which a wa.me link can carry.
PHONE_NOISE = re.compile(r"[\s.()\[\]-]")


def normalise_phone(value: str | None) -> str | None:
	"""The digits of a hand-typed phone number, or None when it is not one.

	Spaces, dots, dashes, brackets and one leading "+" are stripped; what is
	left must be 6 to 15 digits. Anything else — letters, a "+" inside, a
	blank — comes back as None.
	"""
	if not value:
		return None
	digits = PHONE_NOISE.sub("", value.strip()).removeprefix("+")
	if digits.isdigit() and 6 <= len(digits) <= 15:
		return digits
	return None


@frappe.whitelist()
def get_organisation_members() -> dict:
	"""The membership rows the caller may see, inactive ones included.

	A Moderator reads every organisation. An org Admin reads the organisations
	they administer; a Supervisor reads theirs too, but the response is marked
	readonly. Each row carries the member's email and enabled flag, so the UI
	knows when an account itself is switched off, and the member's last sign-in,
	so the UI can spot the people who never got in. The member's phone number
	rides along normalised, so the UI knows who can be handed a link over
	WhatsApp, and their `whatsapp_opt_out` flag tells the UI whether they have
	paused WhatsApp messages. A caller with no organisation role at all is
	refused.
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
		fields=["organisation", "member", "member_name", "role", "active", "from_date", "to_date", "manager"],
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
			fields=["name", "email", "enabled", "last_login", "mobile_no", "whatsapp_opt_out"],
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
				"manager": row.manager,
				"active": bool(row.active),
				"from_date": row.from_date,
				"to_date": row.to_date,
				"last_login": member.last_login if member else None,
				"user_enabled": bool(member.enabled) if member else False,
				"last_nudge": last_nudges.get((row.organisation, row.member)),
				"mobile_no": normalise_phone(member.mobile_no) if member else None,
				"whatsapp_opt_out": bool(member.whatsapp_opt_out) if member else False,
			}
		)
	return {"readonly": readonly, "is_moderator": has_moderator_role(), "members": members}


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
	phone: str | None = None,
) -> dict:
	"""Add a person to an organisation, as a Learner or a Supervisor.

	The caller must be the organisation's Admin, or a Moderator. With `member`
	an existing, enabled User joins; with `email` alone a brand-new Website User
	is created and mailed a welcome. Either way the membership row goes in
	through the doctype, so the member's name and their tenant link stay in
	step; a second active row for the same person is refused there. A `phone`
	that normalises is written to the new person's account, and to an existing
	one only when they have no number yet — an account's number is its owner's
	to change, so it is never overwritten here.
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

	# A bad number is refused before any account is created or mailed.
	mobile_no = _checked_phone(phone)
	_require_free_number(mobile_no, member=member)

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
			user = _create_member_user(email, full_name, mobile_no)
			created_user = True
			send_password_setup_mail(
				user_name=email,
				subject=_("Welcome to {0}").format(organisation_row.organisation_name),
				intro=_new_member_intro(user.first_name, organisation_row.organisation_name),
				copy_owner=False,
			)

	_require_unclaimed_user(organisation, user.name)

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

	if mobile_no and not frappe.db.get_value("User", user.name, "mobile_no"):
		frappe.db.set_value("User", user.name, "mobile_no", mobile_no)
		frappe.clear_document_cache("User", user.name)

	return {
		"member": user.name,
		"role": role,
		"created_user": created_user,
		"organisation": organisation,
		"mobile_no": frappe.db.get_value("User", user.name, "mobile_no"),
	}


def _require_unclaimed_user(organisation: str, member: str) -> None:
	"""Refuse an existing person who is an active member of another organisation.

	A membership row decides the person's tenant, and `User.lms_organisation`
	follows the newest active row, so letting an organisation's Admin add a
	learner who belongs somewhere else would quietly move them between clients.
	Site staff (a Moderator) may still do it; an organisation's own Admin may
	not claim another organisation's person.
	"""
	if has_moderator_role():
		return
	claimed_by = frappe.get_all(
		"LMS Organisation Member",
		filters={"member": member, "active": 1, "organisation": ("!=", organisation)},
		pluck="organisation",
		limit=1,
	)
	if claimed_by:
		frappe.throw(
			_("{0} is already a member of {1}. Ask a site administrator to move them.").format(
				member, claimed_by[0]
			),
			frappe.PermissionError,
		)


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
def set_organisation_member_phone(organisation: str, member: str, phone: str | None = None) -> dict:
	"""Keep the member's phone number, so their sign-in link can go over WhatsApp.

	The caller must be the organisation's Admin, or a Moderator, and the person
	must be one of its members on an enabled account. An empty or missing
	`phone` clears the number; anything else must normalise to 6 to 15 digits.
	The change lands in the Activity Log the way a sign-in link issue does, so
	an Admin editing numbers leaves a trail.
	"""
	_may_manage(organisation)
	_require_member(organisation, member)

	mobile_no = _checked_phone(phone)
	_require_free_number(mobile_no, member=member)
	frappe.db.set_value("User", member, "mobile_no", mobile_no)
	frappe.clear_document_cache("User", member)
	frappe.get_doc(
		{
			"doctype": "Activity Log",
			"user": frappe.session.user,
			"status": "Success",
			"subject": _("Phone number set for {0} ({1})").format(member, organisation),
		}
	).insert(
		ignore_permissions=True
	)  # nosemgrep: lms-unjustified-ignore-permissions - the endpoint authorised the caller as the organisation's Admin; organisation roles have no desk and no DocPerm
	return {"member": member, "mobile_no": mobile_no}


@frappe.whitelist(methods=["POST"])
def set_organisation_member_whatsapp_opt_out(organisation: str, member: str, opt_out: bool) -> dict:
	"""Pause or resume WhatsApp messages for a member.

	The caller must be the organisation's Admin, or a Moderator, and the person
	must be one of its members on an enabled account. The flag is the User's
	`whatsapp_opt_out`, which the recipient rule reads, so a paused member is
	skipped by notices, reminders and sign-in links until an Admin resumes them.
	The change lands in the Activity Log, as phone edits do.
	"""
	_may_manage(organisation)
	_require_member(organisation, member)

	opt_out = bool(sbool(opt_out))
	frappe.db.set_value("User", member, "whatsapp_opt_out", 1 if opt_out else 0)
	frappe.clear_document_cache("User", member)
	frappe.get_doc(
		{
			"doctype": "Activity Log",
			"user": frappe.session.user,
			"status": "Success",
			"subject": (
				_("WhatsApp messages paused for {0} ({1})").format(member, organisation)
				if opt_out
				else _("WhatsApp messages resumed for {0} ({1})").format(member, organisation)
			),
		}
	).insert(
		ignore_permissions=True
	)  # nosemgrep: lms-unjustified-ignore-permissions - the endpoint authorised the caller as the organisation's Admin; organisation roles have no desk and no DocPerm
	return {"member": member, "whatsapp_opt_out": opt_out}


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
def get_member_whatsapp_link(organisation: str, member: str) -> dict:
	"""The wa.me URL that opens WhatsApp with the member's sign-in link typed in.

	Where mail does not arrive — a client's gateway holds it — the Admin copies
	the link over by hand. This prepares that copy: the Admin's browser opens
	WhatsApp with the message already filled in and presses send. Nothing is
	sent from here. The member needs a phone number on their account first
	(`set_organisation_member_phone`). Calling this issues a fresh link, so any
	earlier one stops working, and the issue lands in the Activity Log as any
	sign-in link's does.
	"""
	_require_member(organisation, member)

	mobile_no = normalise_phone(frappe.db.get_value("User", member, "mobile_no"))
	if not mobile_no:
		frappe.throw(_("This member has no phone number yet."), frappe.ValidationError)

	link = get_member_sign_in_link(organisation=organisation, member=member)["link"]
	message = " ".join(
		[
			# Plain text for a chat, not a page: it is URL-encoded below, never HTML.
			_("Hello {0}, your sign-in link for {1} is: {2}").format(
				_member_first_name(member), app_name(), link
			),
			_link_lifetime_sentence(),
			_(
				"Open the link to set your password — you are signed in as soon as it is set. Next"
				" time, sign in at {0}/lms with this email and that password."
			).format(get_url().rstrip("/")),
		]
	)
	return {
		"member": member,
		"phone": mobile_no,
		"link": link,
		"url": f"https://wa.me/{mobile_no}?text=" + quote(message, safe=""),
		"message": message,
	}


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


def _new_member_intro(first_name: str | None, organisation_name: str) -> str:
	"""The welcome paragraph above the setup button; already HTML for the caller.

	The first name went through escape_html when the account was created, so it
	passes through as it stands — escaping it a second time would show the
	entities to the reader. The organisation's name arrives raw and is escaped
	here, the only part anyone controls. An account without a first name is
	welcomed without the greeting, not with a "Hello ," and an empty name.
	"""
	if first_name:
		return _(
			"Hello {0}, {1} has added you to {2}. Create the password you will"
			" sign in with: the button takes you to it, and you are signed in as"
			" soon as it is set. {3} Next time, sign in at {4}/lms with this email"
			' and that password. If the link stops working, use "Forgot Password"'
			" on the sign-in page."
		).format(
			first_name,  # escaped on the account when it was created
			escape_html(organisation_name),
			app_name(),
			_link_lifetime_sentence(),
			get_url().rstrip("/"),
		)
	return _(
		"{0} has added you to {1}. Create the password you will sign in with:"
		" the button takes you to it, and you are signed in as soon as it is"
		" set. {2} Next time, sign in at {3}/lms with this email and that"
		' password. If the link stops working, use "Forgot Password" on the'
		" sign-in page."
	).format(
		escape_html(organisation_name),
		app_name(),
		_link_lifetime_sentence(),
		get_url().rstrip("/"),
	)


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
			"You are a member of {0}, and your account at {1} is waiting for its"
			" password. Create it with the button below — you are signed in as"
			" soon as it is set. {2} Next time, sign in at {3}/lms with this"
			" email and that password."
		).format(
			escape_html(organisation),
			app_name(),
			_link_lifetime_sentence(),
			get_url().rstrip("/"),
		),
	)


def _require_free_number(mobile_no: str | None, member: str | None = None) -> None:
	"""Refuse a number another account already holds.

	User.mobile_no is unique, and `db.set_value` bypasses the controller that
	turns a duplicate into a readable error, so the check is made here before
	the write. The person keeping their own number is not a clash.
	"""
	if not mobile_no:
		return
	filters = {"mobile_no": mobile_no}
	if member:
		filters["name"] = ("!=", member)
	if frappe.db.exists("User", filters):
		frappe.throw(
			_("The number {0} is already on another account.").format(mobile_no),
			frappe.ValidationError,
		)


def _checked_phone(phone: str | None) -> str | None:
	"""The normalised number behind a `phone` argument from a caller.

	A blank or missing value clears the number and returns None; anything else
	that does not normalise is refused.
	"""
	mobile_no = normalise_phone(phone)
	if mobile_no is None and phone and phone.strip():
		frappe.throw(_("Enter a phone number of 6 to 15 digits."), frappe.ValidationError)
	return mobile_no


def _member_first_name(member: str) -> str:
	"""The name the member is greeted by: their first name, else their full name."""
	first_name, full_name = frappe.db.get_value("User", member, ["first_name", "full_name"])
	return first_name or full_name or member


def _link_lifetime_sentence() -> str:
	"""The sentence that says how long the fresh link lives, in the site's own terms."""
	expiry = cint(frappe.db.get_single_value("System Settings", "reset_password_link_expiry_duration"))
	if not expiry:
		return _("It does not expire.")
	return _("It works till {0}.").format(
		formatdate(
			now_datetime() + timedelta(seconds=expiry), "dd/mm/yyyy"
		)  # the framework's tokens: a capital DD is the day of the year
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


def _create_member_user(email: str, full_name: str | None, mobile_no: str | None = None) -> frappe._dict:
	"""A brand-new Website User for the organisation's person, the User doc.

	The account mirrors create_participant's, and carries the same
	user-creation-throttle bypass; the flag is scoped to this one insert.
	"""
	values = {
		"doctype": "User",
		"email": email,
		"first_name": escape_html(full_name or email.split("@", 1)[0]),
		"enabled": 1,
		"new_password": random_string(10),
		"user_type": "Website User",
	}
	if mobile_no:
		values["mobile_no"] = mobile_no
	user = frappe.get_doc(values)
	user.flags.ignore_permissions = True
	user.flags.ignore_password_policy = True
	was_in_import = frappe.flags.in_import
	frappe.flags.in_import = True
	try:
		user.insert()
	finally:
		frappe.flags.in_import = was_in_import
	return user
