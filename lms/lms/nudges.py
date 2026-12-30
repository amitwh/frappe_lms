# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""Scheduled nudges and the weekly digest for an organisation.

Both jobs are opt-in per organisation: nothing is mailed until an Admin turns
the switch on. Every send is recorded as an `LMS Nudge` row, and the row plus
the organisation's interval keep a repeat run from mailing the same person
about the same thing twice.

The jobs run on the scheduler as Administrator with no request, so nothing
about a session may reach a mail: the course reminder is handed the
organisation's name as its sender, and every recipient comes from the
membership tables.
"""

import frappe
from frappe import _
from frappe.utils import (
	add_days,
	cint,
	date_diff,
	escape_html,
	formatdate,
	get_url,
	getdate,
	now_datetime,
)
from pypika import functions as fn

from lms.lms.branded_mail import app_name, send_branded_mail
from lms.lms.dashboard.common import INACTIVE_AFTER_DAYS, _send_reminder
from lms.lms.dashboard.course import (
	_course_lesson_names,
	_course_outline,
	_last_activity_by_member,
	_lessons_completed_query,
)
from lms.lms.organisation_members import _invitation_mail_text, _may_manage
from lms.lms.participant_import import send_password_setup_mail
from lms.lms.permissions import ORGANISATION_ADMIN, ORGANISATION_LEARNER
from lms.lms.sign_in import _cache_key, _holds_live_key
from lms.lms.utils import get_lms_path

KIND_NEVER_SIGNED_IN = "Never signed in"
KIND_STALLED = "Stalled"
KIND_EXPIRING = "Certificate expiring"

# Days before expiry at which a learner hears about it, soonest last.
EXPIRY_STAGES = (30, 7)
# A certificate that lapsed longer ago than this is old news, not a reminder.
EXPIRED_WITHIN_DAYS = 30

# The bounds `set_organisation_nudges` holds the two day counts to.
AFTER_DAYS_BOUNDS = (0, 30)
INTERVAL_DAYS_BOUNDS = (1, 90)


def send_nudges() -> dict:
	"""Daily cron, 10:00: the organisation's opt-in nudges.

	Safe to call twice: a person the first run nudged has an `LMS Nudge` row,
	and the interval keeps the second run away from them.
	"""
	sent = {"never_signed_in": 0, "stalled": 0, "expiring": 0}
	for organisation in _active_organisations():
		settings = frappe.db.get_value(
			"LMS Organisation",
			organisation,
			[
				"organisation_name",
				"contact_email",
				"nudge_never_signed_in",
				"nudge_after_days",
				"nudge_stalled",
				"nudge_interval_days",
				"nudge_expiring_certificates",
			],
			as_dict=True,
		)
		if cint(settings.nudge_never_signed_in):
			sent["never_signed_in"] += _nudge_never_signed_in(organisation, settings)
		if cint(settings.nudge_stalled):
			sent["stalled"] += _nudge_stalled(organisation, settings)
		if cint(settings.nudge_expiring_certificates):
			sent["expiring"] += _remind_expiring(organisation, settings)
	return sent


def send_weekly_digest() -> dict:
	"""Monday cron, 09:30: one digest mail to each organisation's active Admins.

	An organisation with no Admin on an enabled account is skipped, since the
	mail would have nowhere to go.
	"""
	sent = 0
	for organisation in _active_organisations():
		row = frappe.db.get_value(
			"LMS Organisation", organisation, ["organisation_name", "weekly_digest"], as_dict=True
		)
		if not cint(row.weekly_digest):
			continue
		recipients = _organisation_admins(organisation)
		if not recipients:
			continue
		send_branded_mail(
			recipients=recipients,
			subject=_("Your week on {0}: {1}").format(app_name(), row.organisation_name),
			template="organisation_digest",
			args={
				"organisation_name": row.organisation_name,
				"app_name": app_name(),
				"site_url": get_url().rstrip("/"),
				"numbers": _digest_numbers(organisation),
			},
			copy_owner=False,
		)
		sent += 1
	return {"sent": sent}


def _digest_numbers(organisation: str) -> dict:
	"""The organisation's dashboard numbers, read at send time.

	The dashboard module is imported here rather than at the top of this file:
	this job must load before it does.
	"""
	from lms.lms.dashboard.organisation import get_organisation_dashboard

	return get_organisation_dashboard(organisation)


@frappe.whitelist(methods=["POST"])
def set_organisation_nudges(
	organisation: str,
	nudge_never_signed_in: int,
	nudge_after_days: int,
	nudge_stalled: int,
	nudge_interval_days: int,
	weekly_digest: int,
	nudge_expiring_certificates: int | None = None,
) -> dict:
	"""The organisation's four nudge switches and two day counts, in one save.

	The caller must administer the organisation or moderate the site. The two
	day counts are whole numbers: after_days from 0 to 30, interval_days from 1
	to 90. Returns the five values as stored, all ints.
	"""
	_may_manage(organisation)
	values = {
		"nudge_never_signed_in": cint(nudge_never_signed_in),
		"nudge_after_days": _validated_days(nudge_after_days, _("First nudge after"), AFTER_DAYS_BOUNDS),
		"nudge_stalled": cint(nudge_stalled),
		"nudge_interval_days": _validated_days(
			nudge_interval_days, _("Days between nudges"), INTERVAL_DAYS_BOUNDS
		),
		"weekly_digest": cint(weekly_digest),
	}
	# A caller that does not know about this switch leaves it as it was.
	if nudge_expiring_certificates is not None:
		values["nudge_expiring_certificates"] = cint(nudge_expiring_certificates)
	if not frappe.db.exists("LMS Organisation", organisation):
		frappe.throw(
			_("No organisation found with the name {0}.").format(organisation), frappe.ValidationError
		)
	# db.set_value mutates the dict it is handed (it stamps modified and
	# modified_by), so it gets a copy and the caller gets the clean values.
	frappe.db.set_value("LMS Organisation", organisation, {**values})
	# db.set_value clears this document's cache itself; the explicit call keeps
	# the intent legible even if that ever changes.
	frappe.clear_document_cache("LMS Organisation", organisation)
	return values


def _validated_days(value, label: str, bounds: tuple[int, int]) -> int:
	"""The day count as a whole number inside `bounds`, or a ValidationError.

	A request delivers every value as text, and a direct call as a number: both
	are taken. A blank, a fraction, a boolean or a word is refused, as is a
	count outside the bounds.
	"""
	if isinstance(value, bool):
		days = None
	elif isinstance(value, int):
		days = value
	elif isinstance(value, str) and value.strip().isdigit():
		days = int(value.strip())
	else:
		days = None
	low, high = bounds
	if days is None or not low <= days <= high:
		frappe.throw(
			_("{0} must be a whole number from {1} to {2}.").format(label, low, high), frappe.ValidationError
		)
	return days


def _active_organisations() -> list[str]:
	return frappe.get_all("LMS Organisation", filters={"active": 1}, pluck="name")


def _nudge_never_signed_in(organisation: str, settings: frappe._dict) -> int:
	"""The setup mail, or a link-free reminder, for learners who never signed in."""
	sent = 0
	recent = {
		row.member
		for row in _nudges_since(organisation, KIND_NEVER_SIGNED_IN, cint(settings.nudge_interval_days))
	}
	for row in _never_signed_in_rows(organisation, cint(settings.nudge_after_days)):
		if row.member in recent:
			continue
		# A sign-in-help mail already in flight (the cooldown `sign_in.py` uses)
		# means one is on its way; a second would only crowd the inbox.
		if frappe.cache.get_value(_cache_key(row.member)):
			continue
		if _nudge_never_signed_in_one(organisation, row, settings):
			sent += 1
	return sent


def _nudge_never_signed_in_one(organisation: str, row: frappe._dict, settings: frappe._dict) -> bool:
	savepoint = _savepoint("nudge_never_signed_in")
	frappe.db.savepoint(savepoint)
	try:
		if _holds_live_key(row.member):
			# The account holds a setup link that has not expired, and a new one
			# would silently kill it: remind without a link instead.
			send_branded_mail(
				recipients=row.member,
				subject=_("A reminder from {0}: your sign-in is waiting").format(settings.organisation_name),
				template="sign_in_reminder",
				args={
					"first_name": row.first_name,
					"organisation_name": settings.organisation_name,
					"app_name": app_name(),
					"site_url": get_url().rstrip("/"),
					"support_email": settings.contact_email,
				},
			)
			note = _("without a link: one sent earlier still works")
		else:
			subject, intro = _invitation_mail_text(organisation)
			send_password_setup_mail(user_name=row.member, subject=subject, intro=intro, copy_owner=False)
			note = _("with a link")
		_insert_nudge(
			organisation=organisation,
			member=row.member,
			member_name=row.full_name,
			kind=KIND_NEVER_SIGNED_IN,
			note=note,
		)
		return True
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		frappe.log_error(title="nudge-never-signed-in", message=frappe.get_traceback())
		return False


def _nudge_stalled(organisation: str, settings: frappe._dict) -> int:
	"""The course reminder for enrollments idle beyond INACTIVE_AFTER_DAYS."""
	sent = 0
	recent = {
		(row.member, row.course)
		for row in _nudges_since(organisation, KIND_STALLED, cint(settings.nudge_interval_days))
	}
	idle_since = add_days(now_datetime(), -INACTIVE_AFTER_DAYS)
	for course in frappe.get_all("LMS Course", filters={"organisation": organisation}, pluck="name"):
		lessons = _course_lesson_names(course)
		# A course with no lessons has nothing to be stalled in.
		if not lessons:
			continue
		course_title = frappe.db.get_value("LMS Course", course, "title")
		for row in _stalled_rows(organisation, course, lessons, idle_since):
			if (row.member, course) in recent:
				continue
			up_next = next(
				(
					lesson["title"]
					for chapter in _course_outline(course, row.member)
					for lesson in chapter["lessons"]
					if not lesson["completed"]
				),
				None,
			)
			if _nudge_stalled_one(
				organisation, row, course, course_title, up_next, settings.organisation_name
			):
				sent += 1
	return sent


def _nudge_stalled_one(
	organisation: str, row: frappe._dict, course: str, course_title: str, up_next: str | None, sender: str
) -> bool:
	savepoint = _savepoint("nudge_stalled")
	frappe.db.savepoint(savepoint)
	try:
		_send_reminder(
			"LMS Enrollment",
			row.enrollment,
			row.member,
			course_title,
			f"courses/{course}",
			up_next,
			sender_name=sender,
		)
		_insert_nudge(
			organisation=organisation,
			member=row.member,
			member_name=row.full_name,
			kind=KIND_STALLED,
			course=course,
			note=up_next,
		)
		return True
	except frappe.ValidationError:
		# The reminder's own one-day cooldown: someone reminded this student today.
		frappe.db.rollback(save_point=savepoint)
		return False
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		frappe.log_error(title="nudge-stalled", message=frappe.get_traceback())
		return False


def expiry_stage(expiry, today) -> str | None:
	"""Which reminder a certificate is due: "30", "7", "expired" or none."""
	days_left = date_diff(expiry, today)
	if days_left < 0:
		return "expired" if -days_left <= EXPIRED_WITHIN_DAYS else None
	due = [stage for stage in EXPIRY_STAGES if days_left <= stage]
	return str(min(due)) if due else None


def _remind_expiring(organisation: str, settings: frappe._dict) -> int:
	"""Tell each learner about a certificate that is about to lapse, once per stage."""
	today = getdate()
	told = set(
		frappe.get_all(
			"LMS Nudge",
			filters={"organisation": organisation, "kind": KIND_EXPIRING},
			pluck="note",
		)
	)
	sent = 0
	for row in _lapsing_certificates(organisation, today):
		stage = expiry_stage(row.expiry_date, today)
		note = f"{row.name}:{stage}"
		if not stage or note in told or _renewed(row):
			continue
		savepoint = _savepoint("nudge_expiry")
		frappe.db.savepoint(savepoint)
		try:
			_send_expiry_mail(row, stage, settings.organisation_name)
			_insert_nudge(
				organisation=organisation,
				member=row.member,
				member_name=row.full_name,
				kind=KIND_EXPIRING,
				course=row.course,
				note=note,
			)
			sent += 1
		except Exception:
			frappe.db.rollback(save_point=savepoint)
			frappe.log_error(title="nudge-expiry", message=frappe.get_traceback())
	return sent


def _lapsing_certificates(organisation: str, today) -> list[frappe._dict]:
	Certificate = frappe.qb.DocType("LMS Certificate")
	Member = frappe.qb.DocType("LMS Organisation Member")
	User = frappe.qb.DocType("User")
	return (
		frappe.qb.from_(Certificate)
		.join(Member)
		.on(
			(Member.organisation == organisation)
			& (Member.member == Certificate.member)
			& (Member.active == 1)
		)
		.join(User)
		.on((User.name == Certificate.member) & (User.enabled == 1))
		.select(
			Certificate.name,
			Certificate.member,
			Certificate.course,
			Certificate.course_title,
			Certificate.batch_title,
			Certificate.expiry_date,
			User.full_name,
		)
		.where(
			(Certificate.published == 1)
			& (Certificate.expiry_date >= add_days(today, -EXPIRED_WITHIN_DAYS))
			& (Certificate.expiry_date <= add_days(today, max(EXPIRY_STAGES)))
		)
		.run(as_dict=True)
	)


def _renewed(row: frappe._dict) -> bool:
	"""A later certificate for the same course, or one that never lapses."""
	if not row.course:
		return False
	Certificate = frappe.qb.DocType("LMS Certificate")
	return bool(
		frappe.qb.from_(Certificate)
		.select(Certificate.name)
		.where(
			(Certificate.member == row.member)
			& (Certificate.course == row.course)
			& (Certificate.name != row.name)
			& (Certificate.published == 1)
			& (Certificate.expiry_date.isnull() | (Certificate.expiry_date > row.expiry_date))
		)
		.limit(1)
		.run()
	)


def _send_expiry_mail(row: frappe._dict, stage: str, organisation_name: str) -> None:
	title = row.course_title or row.batch_title or _("your training")
	when = formatdate(row.expiry_date, "dd/MM/yyyy")
	if stage == "expired":
		subject = _("Your certificate for {0} has expired").format(title)
		line = _("Your certificate for {0} expired on {1}.")
	else:
		subject = _("Your certificate for {0} expires on {1}").format(title, when)
		line = _("Your certificate for {0} expires on {1}.")
	link = get_url(f"/{get_lms_path()}/courses/{row.course}" if row.course else f"/{get_lms_path()}")
	message = '<p>{}</p><p>{}</p><p><a href="{}">{}</a></p>'.format(
		escape_html(_("Hello {0},").format(row.full_name)),
		escape_html(line.format(title, when)),
		escape_html(link),
		escape_html(_("Renew it on {0}").format(organisation_name)),
	)
	send_branded_mail(recipients=[row.member], subject=subject, message=message, copy_owner=False)


def _never_signed_in_rows(organisation: str, after_days: int) -> list[frappe._dict]:
	"""The organisation's active Learners on enabled accounts with no sign-in,
	whose membership is `after_days` or more days old."""
	Member = frappe.qb.DocType("LMS Organisation Member")
	User = frappe.qb.DocType("User")
	return (
		frappe.qb.from_(Member)
		.join(User)
		.on(User.name == Member.member)
		.select(Member.member, User.first_name, User.full_name)
		.where(
			(Member.organisation == organisation)
			& (Member.role == ORGANISATION_LEARNER)
			& (Member.active == 1)
			& (User.enabled == 1)
			& (User.last_login.isnull() | (User.last_login == ""))
			& (Member.creation <= add_days(now_datetime(), -after_days))
		)
		.run(as_dict=True)
	)


def _stalled_rows(organisation: str, course: str, lessons: list[str], idle_since) -> list[frappe._dict]:
	"""The organisation's Learners who have signed in at least once, whose
	enrollment in `course` is unfinished, and whose last activity there (their
	enrollment, when they have none) is older than `idle_since`.

	Someone who never signed in is not told to pick up where they left off: they
	have nowhere to pick up from, and the never-signed-in nudge is their way in.
	"""
	Enrollment = frappe.qb.DocType("LMS Enrollment")
	Member = frappe.qb.DocType("LMS Organisation Member")
	User = frappe.qb.DocType("User")
	progress = _lessons_completed_query(course, lessons).as_("nudge_progress")
	activity = _last_activity_by_member(course).as_("nudge_activity")
	last_active = fn.Coalesce(activity.last_active, Enrollment.creation)
	return (
		frappe.qb.from_(Enrollment)
		.join(Member)
		.on(
			(Member.organisation == organisation)
			& (Member.member == Enrollment.member)
			& (Member.role == ORGANISATION_LEARNER)
			& (Member.active == 1)
		)
		.join(User)
		.on((User.name == Enrollment.member) & (User.enabled == 1))
		.left_join(progress)
		.on(progress.member == Enrollment.member)
		.left_join(activity)
		.on(activity.member == Enrollment.member)
		.select(
			Enrollment.name.as_("enrollment"),
			Enrollment.member,
			User.full_name,
			fn.Coalesce(progress.lessons_completed, 0).as_("lessons_completed"),
			last_active.as_("last_active"),
		)
		.where(
			(Enrollment.course == course)
			& User.last_login.isnotnull()
			& (User.last_login != "")
			& (fn.Coalesce(progress.lessons_completed, 0) < len(lessons))
			& (last_active < idle_since)
		)
		.run(as_dict=True)
	)


def _nudges_since(organisation: str, kind: str, within_days: int) -> list[frappe._dict]:
	"""The `kind` nudges of this organisation of the last `within_days` days,
	each with its member and course."""
	return frappe.get_all(
		"LMS Nudge",
		filters={
			"organisation": organisation,
			"kind": kind,
			"sent_on": (">=", add_days(now_datetime(), -within_days)),
		},
		fields=["member", "course"],
	)


def _organisation_admins(organisation: str) -> list[str]:
	"""The organisation's active Admin members on enabled accounts."""
	Member = frappe.qb.DocType("LMS Organisation Member")
	User = frappe.qb.DocType("User")
	return (
		frappe.qb.from_(Member)
		.join(User)
		.on(User.name == Member.member)
		.select(Member.member)
		.where(
			(Member.organisation == organisation)
			& (Member.role == ORGANISATION_ADMIN)
			& (Member.active == 1)
			& (User.enabled == 1)
		)
		.run(pluck=True)
	)


def _insert_nudge(organisation, member, member_name, kind, course=None, note=None) -> None:
	frappe.get_doc(
		{
			"doctype": "LMS Nudge",
			"organisation": organisation,
			"member": member,
			"member_name": member_name,
			"kind": kind,
			"course": course,
			"sent_on": now_datetime(),
			"note": note,
		}
	).insert(
		ignore_permissions=True
	)  # nosemgrep: lms-unjustified-ignore-permissions - the scheduled job runs as Administrator with no session; LMS Nudge has no DocPerm row that would let anyone create it


def _savepoint(prefix: str) -> str:
	"""A savepoint name unique within this run, so one person's rollback cannot
	reach another's send."""
	return f"{prefix}_{frappe.generate_hash(length=8)}"
