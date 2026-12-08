# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""Bulk course participants by CSV: parse the file, preview every row and create the new participants.

The parser turns the uploaded text into participants and per-row errors; the
preview resolves every participant against the existing users and the caller's
organisation before anything is written, so the confirm step knows which rows
would create a new account and which are refused. The mail helpers send the
created participants their invitation.
"""

import csv
import io

import frappe
from frappe import _
from frappe.utils import (
	add_to_date,
	cint,
	escape_html,
	formatdate,
	get_url,
	now_datetime,
	random_string,
	validate_email_address,
)
from frappe.utils.data import sha256_hash

from lms.lms.branded_mail import send_branded_mail
from lms.lms.bulk_enrollment import get_preview, get_target_summary
from lms.lms.permissions import (
	ORGANISATION_LEARNER,
	administered_learners,
	is_own_organisation_target,
	organisation_of,
)
from lms.lms.utils import get_lms_path

MAX_CSV_PARTICIPANTS: int = 500
MAX_CSV_BYTES: int = 1_000_000

BOM = "\ufeff"


def parse_participant_csv(csv_content: str) -> tuple[list[dict], list[dict]]:
	"""Split a CSV into participants and per-row errors.

	A participant is `{"email": str, "full_name": str | None}`, with `"phone"`
	alongside when the file carries a phone column, holding the normalised
	number or None; an error is `{"row": int, "email": str, "error": str}` with
	`row` the 1-based data-row number, header excluded. The whole file is
	refused when it is larger than MAX_CSV_BYTES or holds more than
	MAX_CSV_PARTICIPANTS unique emails.
	"""
	# At the function level: organisation_members imports this module's mail
	# helpers, so a top-level import of its normalise_phone would turn the pair
	# into a cycle.
	from lms.lms.organisation_members import normalise_phone

	if len(csv_content.encode("utf-8")) > MAX_CSV_BYTES:
		frappe.throw(
			_("The CSV is larger than {0} bytes. Split it into smaller files.").format(MAX_CSV_BYTES),
			frappe.ValidationError,
		)

	reader = csv.DictReader(io.StringIO(csv_content))
	if reader.fieldnames:
		# An Excel export starts the first header with a BOM, and real files
		# carry stray spaces and capitalisation: read them all normalized.
		reader.fieldnames = [(field or "").strip().lstrip(BOM).lower() for field in reader.fieldnames]
	if "email" not in (reader.fieldnames or []):
		frappe.throw(_("The CSV needs an email column."), frappe.ValidationError)
	name_column = (
		"full_name" if "full_name" in reader.fieldnames else ("name" if "name" in reader.fieldnames else None)
	)
	phone_column = "phone" if "phone" in reader.fieldnames else None

	participants: list[dict] = []
	row_errors: list[dict] = []
	seen: set[str] = set()
	for row_number, row in enumerate(reader, start=1):
		email = (row.get("email") or "").strip()
		full_name = (row.get(name_column) or "").strip() if name_column else ""
		if not validate_email_address(email):
			row_errors.append(
				{"row": row_number, "email": email, "error": _("Invalid email {0}.").format(email)}
			)
			continue
		phone = None
		if phone_column:
			phone_value = (row.get(phone_column) or "").strip()
			if phone_value:
				phone = normalise_phone(phone_value)
				if not phone:
					row_errors.append(
						{
							"row": row_number,
							"email": email,
							"error": _("Invalid phone {0}.").format(phone_value),
						}
					)
					continue
		if email.lower() in seen:
			continue
		seen.add(email.lower())
		participant = {"email": email, "full_name": full_name or None}
		if phone_column:
			participant["phone"] = phone
		participants.append(participant)
		if len(participants) > MAX_CSV_PARTICIPANTS:
			frappe.throw(
				_("A CSV can add at most {0} participants at a time. Split the file.").format(
					MAX_CSV_PARTICIPANTS
				),
				frappe.ValidationError,
			)
	return participants, row_errors


def create_scope(course: str) -> str | None:
	"""The organisation to create new participants into, when the caller may.

	Only the Admin of the course's own organisation creates accounts: for
	anybody else an unknown email keeps today's behavior of an error row.
	"""
	if is_own_organisation_target(course):
		return organisation_of(course)
	return None


def create_participant(email: str, full_name: str | None, organisation: str, phone: str | None = None) -> str:
	"""Create the User and their Learner membership of the organisation; the User's name.

	The new account mirrors sign_up's, and the membership row is what makes them
	the organisation's person. `phone`, already normalised by the parser, goes
	on the account so their invitation can travel over WhatsApp. Both inserts
	run inside the caller's savepoint, so a row that fails halfway leaves
	nothing behind.
	"""
	values = {
		"doctype": "User",
		"email": email,
		"first_name": escape_html(full_name or email.split("@", 1)[0]),
		"enabled": 1,
		"new_password": random_string(10),
		"user_type": "Website User",
	}
	if phone:
		values["mobile_no"] = phone
	user = frappe.get_doc(values)
	user.flags.ignore_permissions = True
	user.flags.ignore_password_policy = True
	# An authorised bulk import is Data Import's peer, so it carries the same
	# user-creation-throttle bypass; the flag is scoped to this one insert.
	was_in_import = frappe.flags.in_import
	frappe.flags.in_import = True
	try:
		user.insert()
	finally:
		frappe.flags.in_import = was_in_import

	frappe.get_doc(
		{
			"doctype": "LMS Organisation Member",
			"organisation": organisation,
			"member": user.name,
			"role": ORGANISATION_LEARNER,
			"active": 1,
		}
	).insert(
		ignore_permissions=True
	)  # nosemgrep: lms-unjustified-ignore-permissions - the endpoint authorised the caller with can_enroll_others; organisation roles have no desk and no DocPerm
	return user.name


def csv_preview(course: str, participants: list[dict], purchased_certificate: bool = False) -> dict:
	"""A preview row per participant, in the CSV's own order.

	A participant whose user exists and is the caller's own person (any existing
	user, when the caller is not an organisation Admin) comes from the regular
	bulk preview. The rest are synthesized here: an unknown email is
	`will_create` for an organisation Admin and `no_user` for anybody else, and
	an existing user outside the caller's organisations is `refused`, with no
	name resolved for them.
	"""
	if not participants:
		return {"rows": [], **get_target_summary("LMS Course", course)}

	scope = create_scope(course)
	mine = {member.lower() for member in administered_learners()} if scope else None

	User = frappe.qb.DocType("User")
	existing = {
		user.name.lower(): user
		for user in frappe.qb.from_(User)
		.select(User.name, User.enabled, User.full_name, User.user_image)
		.where(User.name.isin([participant["email"] for participant in participants]))
		.run(as_dict=True)
	}

	known = [
		participant
		for participant in participants
		if participant["email"].lower() in existing and (mine is None or participant["email"].lower() in mine)
	]
	# get_preview keeps the members' own order, so the delegated rows can be
	# stitched back into the CSV's order by position.
	known_rows = iter(
		get_preview(
			"LMS Course", course, [participant["email"] for participant in known], purchased_certificate
		)["rows"]
		if known
		else []
	)

	rows = []
	for participant in participants:
		email = participant["email"]
		user = existing.get(email.lower())
		if user and (mine is None or email.lower() in mine):
			rows.append(next(known_rows))
		elif not user:
			rows.append(
				{
					"member": email,
					"full_name": participant["full_name"] if scope else None,
					"user_image": None,
					"status": "will_create" if scope else "no_user",
					"linkable_payments": [],
				}
			)
		else:
			rows.append(
				{
					"member": email,
					"full_name": None,
					"user_image": None,
					"status": "refused",
					"linkable_payments": [],
				}
			)
	return {"rows": rows, **get_target_summary("LMS Course", course)}


def invitation_mail_args(user_name: str, course: str) -> dict:
	"""The context the participant invitation mail renders with.

	`link_valid_till` feeds the template's sentence about how long the fresh
	setup link works; where it never expires, the words say so.
	"""
	return {
		"participant_name": frappe.db.get_value("User", user_name, "full_name"),
		"email": user_name,
		"course_title": frappe.db.get_value("LMS Course", course, "title"),
		"link_valid_till": _link_valid_till(),
		"site_url": get_url().rstrip("/"),
	}


def _link_valid_till() -> str:
	"""The date the fresh setup link stops working, as DD/MM/YYYY — or the words
	for "never" when the site sets no expiry, so the sentence still reads."""
	expiry = cint(frappe.db.get_single_value("System Settings", "reset_password_link_expiry_duration"))
	if not expiry:
		return _("it does not expire")
	return formatdate(add_to_date(now_datetime(), seconds=expiry), "dd/mm/yyyy")


def password_setup_link(user_name: str, redirect_to: str | None = None) -> str:
	"""A one-click /update-password link for a participant who has never signed in.

	frappe keeps only the key's sha256 on the User row and the raw key exists
	solely inside the link, so this generates the key, stamps the generation
	time the link-expiry check compares against, and builds the URL itself.
	With `redirect_to`, frappe is told where to send the person the moment the
	password is set, in place of the site's default landing page.
	"""
	key = frappe.generate_hash(length=32)
	frappe.db.set_value(
		"User",
		user_name,
		{
			"reset_password_key": sha256_hash(key),
			"last_reset_password_key_generated_on": now_datetime(),
		},
	)
	if redirect_to:
		frappe.cache.hset("redirect_after_login", user_name, redirect_to)
	return f"{get_url().rstrip('/')}/update-password?key={key}"


def _password_setup_markup(link: str) -> str:
	"""The button paragraph and the raw-link paragraph a password-setup mail
	carries, so the markup exists once for every sender that uses it."""
	return (
		'<p style="margin: 16px 0;"><a href="{0}" '
		'style="background-color: #e5461f; color: #ffffff; padding: 10px 18px; '
		'border-radius: 6px; text-decoration: none; font-weight: 600;">{1}</a></p>'
		'<p style="word-break: break-all;">{0}</p>'
	).format(link, _("Set your password"))


def send_password_setup_mail(user_name: str, subject: str, intro: str, copy_owner: bool = False) -> None:
	"""Mail one participant a one-click password-setup link.

	`intro` is the paragraph above the button, already HTML written by the
	caller, and is not escaped here. The link is a live credential, so the
	owner's standing copy is skipped unless the caller asks for it.
	"""
	send_branded_mail(
		recipients=user_name,
		subject=subject,
		message=f"<p>{intro}</p>" + _password_setup_markup(password_setup_link(user_name)),
		copy_owner=copy_owner,
	)


def send_participant_invitations(created: list[str], course: str) -> None:
	"""Mail every participant the import created; a failed send never fails the import.

	The Email Template comes from LMS Settings; without one a plain message with
	a one-click password-setup link still goes out. The mail carries that link —
	a live credential — so the owner's standing copy stays out, as with the
	password-setup mail. The link is pointed at the course page, so the learner
	is signed in and taken to their course the moment the password is set. Each
	send stands on its own, so one bad recipient costs one line in the error log
	and the rest of the file is unaffected.
	"""
	# At the function level, as in parse_participant_csv: organisation_members
	# imports this module's mail helpers, so a top-level import would close the
	# pair into a cycle.
	from lms.lms.organisation_members import _link_lifetime_sentence

	template = frappe.db.get_single_value("LMS Settings", "participant_invitation_template")
	course_title = frappe.db.get_value("LMS Course", course, "title")
	subject = _("You have been enrolled in {0}").format(course_title)
	redirect_to = f"/{get_lms_path()}/courses/{course}"
	for email in created:
		try:
			args = invitation_mail_args(email, course)
			args["setup_link"] = password_setup_link(email, redirect_to=redirect_to)
			if template:
				send_branded_mail(
					recipients=email,
					subject=subject,
					email_template=template,
					args=args,
					copy_owner=False,
				)
			else:
				send_branded_mail(
					recipients=email,
					subject=subject,
					message=_(
						"Hello {0}, you have been enrolled in {1}. Create the password you will"
						" sign in with: the button takes you to it, and you are signed in and"
						" taken to your course as soon as it is set. {2} Next time, sign in at"
						" {3}/lms with this email and that password. If the link stops working,"
						' use "Forgot Password" on the sign-in page.'
					).format(
						args["participant_name"] or email,
						course_title,
						_link_lifetime_sentence(),
						args["site_url"],
					)
					+ _password_setup_markup(args["setup_link"]),
					args=args,
					copy_owner=False,
				)
		except Exception:
			frappe.log_error(
				title="participant-invitation-mail", message=f"{email}\n\n{frappe.get_traceback()}"
			)
