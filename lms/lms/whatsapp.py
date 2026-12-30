# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt
"""Course notices, sign-in links and session reminders over WhatsApp.

The rules live here, and the sending itself is in `whatsapp_gateway.py`. A
notice and a session reminder are written to the `LMS WhatsApp Message`
outbox and sent by `flush_outbox` at the decided pace: ten seconds apart,
07:00–20:00 IST, 200 a day, three attempts ten minutes apart. A sign-in link is
a live credential, so it is sent inside the request that asks for it and its
row carries no body: nothing that can set a password is ever written down.

Email reminders go out at the same two times, through the branded mailer, and
are recorded in the same outbox with `channel = Email` so a second run cannot
mail the same person twice.
"""

import hashlib
import time
from datetime import time as day_time
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import (
	add_days,
	add_to_date,
	format_date,
	format_time,
	get_datetime,
	get_url,
	now_datetime,
)

from lms.lms.branded_mail import app_name, send_branded_mail
from lms.lms.organisation_members import (
	_require_member,
	get_member_whatsapp_link,
	normalise_phone,
)
from lms.lms.permissions import can_author_course
from lms.lms.utils import has_moderator_role
from lms.lms.whatsapp_gateway import WhatsAppError, channel_enabled, send_text

KIND_NOTICE = "Notice"
KIND_SIGN_IN = "Sign-in link"
KIND_SESSION = "Session reminder"
KIND_TEST = "Test"

WINDOW_START_HOUR = 7
WINDOW_END_HOUR = 20
SPACING_SECONDS = 10
DAILY_LIMIT = 200
MAX_PER_RUN = 6
MAX_ATTEMPTS = 3
RETRY_MINUTES = 10
NOTICE_MAX_CHARS = 1000
REMINDER_MATCH_MINUTES = 2


@frappe.whitelist(methods=["POST"])
def send_notice(course: str, body: str, include_link: int = 1) -> dict:
	"""Queue one WhatsApp notice for every learner enrolled in `course`.

	Returns how many were queued and, for the rest, a count per reason they
	were not. The caller must be able to modify the course.
	"""
	if not can_author_course(course):
		frappe.throw(
			_("Only this course's instructors and Moderators can message its learners."),
			frappe.PermissionError,
		)
	body = (body or "").strip()
	if not body:
		frappe.throw(_("Write the message first."), frappe.ValidationError)
	if len(body) > NOTICE_MAX_CHARS:
		frappe.throw(
			_("Keep the message to {0} characters or fewer.").format(NOTICE_MAX_CHARS),
			frappe.ValidationError,
		)

	course_title = frappe.db.get_value("LMS Course", course, "title") or course
	text = body
	if include_link:
		text = f"{text}\n{_course_link(course)}"
	text = _with_footer(text, course_title)

	result = {"queued": 0, "skipped": {}}
	for row in frappe.get_all(
		"LMS Enrollment", filters={"course": course}, fields=["member", "organisation"]
	):
		phone, reason = whatsapp_recipient(row.member, course=course)
		if phone:
			queued = _queue(
				member=row.member,
				phone=phone,
				kind=KIND_NOTICE,
				course=course,
				organisation=row.organisation,
				body=text,
			)
			if queued:
				result["queued"] += 1
			else:
				reason = _("the WhatsApp channel is off")
				result["skipped"][reason] = result["skipped"].get(reason, 0) + 1
			continue
		_refuse(
			member=row.member,
			kind=KIND_NOTICE,
			course=course,
			organisation=row.organisation,
			reason=reason,
		)
		result["skipped"][reason] = result["skipped"].get(reason, 0) + 1

	frappe.get_doc(
		{
			"doctype": "Activity Log",
			"user": frappe.session.user,
			"status": "Success",
			"subject": _("WhatsApp notice for {0}: {1} queued").format(course_title, result["queued"]),
		}
	).insert(ignore_permissions=True)

	return result


@frappe.whitelist(methods=["POST"])
def preview_notice(course: str) -> dict:
	"""Who a notice would reach, and why the rest would be skipped.

	Reads only; the sender sees the counts before writing a message.
	"""
	if not can_author_course(course):
		frappe.throw(
			_("Only this course's instructors and Moderators can message its learners."),
			frappe.PermissionError,
		)

	course_title = frappe.db.get_value("LMS Course", course, "title") or course
	result = {
		"recipients": 0,
		"skipped": {},
		"course_title": course_title,
		"course_link": _course_link(course),
		"footer": _footer(course_title),
		"max_chars": NOTICE_MAX_CHARS,
	}
	for row in frappe.get_all("LMS Enrollment", filters={"course": course}, pluck="member"):
		phone, reason = whatsapp_recipient(row, course=course)
		if phone:
			result["recipients"] += 1
		else:
			result["skipped"][reason] = result["skipped"].get(reason, 0) + 1
	result["channel_enabled"] = channel_enabled()
	return result


@frappe.whitelist(methods=["POST"])
def get_course_messages(course: str, limit: int = 20) -> dict:
	"""The outbox rows and delivery counts for one course's messages.

	Reads only, and only for those who may message the course's learners. The
	rows carry a slim summary: a sign-in link is a live credential, so no body
	is returned here.
	"""
	if not can_author_course(course):
		frappe.throw(
			_("Only this course's instructors and Moderators can message its learners."),
			frappe.PermissionError,
		)

	try:
		limit = int(limit)
	except (TypeError, ValueError):
		limit = 20
	limit = max(1, min(50, limit))

	summary = {"queued": 0, "sent": 0, "failed": 0, "not_sent": 0}
	status_keys = {"Queued": "queued", "Sent": "sent", "Failed": "failed", "Not sent": "not_sent"}
	for row in frappe.get_all(
		"LMS WhatsApp Message",
		filters={"course": course},
		fields=["status", {"COUNT": "*", "as": "total"}],
		group_by="status",
	):
		key = status_keys.get(row.status)
		if key:
			summary[key] = int(row.total or 0)

	messages = frappe.get_all(
		"LMS WhatsApp Message",
		filters={"course": course},
		fields=[
			"name",
			"member",
			"member_name",
			"kind",
			"channel",
			"status",
			"attempts",
			"error",
			"creation as created",
			"sent_on",
			"session_date",
		],
		order_by="creation desc",
		limit=limit,
	)
	return {"summary": summary, "messages": messages, "channel_enabled": channel_enabled()}


@frappe.whitelist(methods=["POST"])
def retry_message(name: str) -> dict:
	"""Reset a failed WhatsApp row to Queued so the flush job tries it again.

	Only failed WhatsApp rows may be retried. A course row needs the caller to
	be able to modify that course; any other row is staff-only. The flush job
	rechecks the recipient rule and session before sending, so no new sending
	path is opened here.
	"""
	row = frappe.db.get_value(
		"LMS WhatsApp Message",
		name,
		["name", "course", "channel", "status", "kind", "member"],
		as_dict=True,
	)
	if not row:
		frappe.throw(_("No WhatsApp message found with the name {0}.").format(name), frappe.ValidationError)

	if row.course:
		if not can_author_course(row.course):
			frappe.throw(
				_("Only this course's instructors and Moderators can message its learners."),
				frappe.PermissionError,
			)
	elif not has_moderator_role():
		frappe.throw(
			_("Only site staff may retry this message."),
			frappe.PermissionError,
		)

	if row.channel != "WhatsApp" or row.status != "Failed":
		frappe.throw(
			_("Only failed WhatsApp messages can be retried."),
			frappe.ValidationError,
		)

	frappe.db.set_value(
		"LMS WhatsApp Message",
		name,
		{
			"status": "Queued",
			"attempts": 0,
			"error": "",
			"next_attempt_at": None,
		},
	)
	subject = (
		_("WhatsApp message retried for {0} ({1})").format(row.member, row.course)
		if row.course
		else _("WhatsApp message retried for {0}").format(row.member)
	)
	frappe.get_doc(
		{
			"doctype": "Activity Log",
			"user": frappe.session.user,
			"status": "Success",
			"subject": subject,
		}
	).insert(ignore_permissions=True)
	return {"name": name, "status": "Queued"}


@frappe.whitelist(methods=["POST"])
def send_sign_in_link(organisation: str, member: str) -> dict:
	"""Issue a fresh sign-in link and send it over WhatsApp now.

	The link is a credential: the outbox row this writes carries no body, and
	the Activity Log says a link was sent, not what it was. The member must
	belong to the organisation and have a number, exactly as the copy-link
	hand-off requires.
	"""
	_require_member(organisation, member)
	if not channel_enabled():
		frappe.throw(
			_("The WhatsApp channel is off. Copy the link and send it by hand instead."),
			frappe.ValidationError,
		)
	prepared = get_member_whatsapp_link(organisation=organisation, member=member)

	_wait_for_spacing()
	try:
		gateway_id = send_text(prepared["phone"], prepared["message"])
	except WhatsAppError as error:
		_record(
			member=member,
			phone=prepared["phone"],
			kind=KIND_SIGN_IN,
			organisation=organisation,
			status="Failed",
			error=str(error)[:500],
			attempts=1,
		)
		raise frappe.ValidationError(str(error)) from error

	_set_last_send()
	_record(
		member=member,
		phone=prepared["phone"],
		kind=KIND_SIGN_IN,
		organisation=organisation,
		status="Sent",
		sent_on=now_datetime(),
		gateway_id=gateway_id,
		attempts=1,
	)
	return {"member": member, "phone": prepared["phone"], "sent": True}


@frappe.whitelist(methods=["POST"])
def send_test_message(member: str) -> dict:
	"""Send one test message to `member`; staff only, so the channel can be proved."""
	if not has_moderator_role():
		frappe.throw(_("Only site staff may send a test message."), frappe.PermissionError)
	phone, reason = whatsapp_recipient(member)
	if not phone:
		frappe.throw(
			_("This person cannot receive WhatsApp messages: {0}.").format(reason), frappe.ValidationError
		)

	text = _("This is a test message from {0}. The channel works.").format(app_name())
	_wait_for_spacing()
	try:
		gateway_id = send_text(phone, text)
	except WhatsAppError as error:
		_record(
			member=member,
			phone=phone,
			kind=KIND_TEST,
			status="Failed",
			error=str(error)[:500],
			attempts=1,
		)
		raise frappe.ValidationError(str(error)) from error
	_set_last_send()
	_record(
		member=member,
		phone=phone,
		kind=KIND_TEST,
		status="Sent",
		sent_on=now_datetime(),
		gateway_id=gateway_id,
		attempts=1,
	)
	return {"member": member, "phone": phone, "sent": True}


def whatsapp_recipient(member: str, course: str | None = None, organisation: str | None = None):
	"""The number to send to, or `(None, reason)`.

	One function for every kind, so no caller can widen the rule: an enabled
	account, a usable number, no opt-out, enrolled in the course when one is
	given, and an active member of the organisation when one is given.
	"""
	user = frappe.db.get_value("User", member, ["enabled", "mobile_no", "whatsapp_opt_out"], as_dict=True)
	if not user or not user.enabled:
		return None, _("the account is off")
	if user.whatsapp_opt_out:
		return None, _("they opted out")
	phone = normalise_phone(user.mobile_no)
	if not phone:
		return None, _("there is no phone number")
	if course and not frappe.db.exists("LMS Enrollment", {"member": member, "course": course}):
		return None, _("they are not enrolled in this course")
	if organisation and not frappe.db.exists(
		"LMS Organisation Member", {"member": member, "organisation": organisation, "active": 1}
	):
		return None, _("they are not a member of this organisation")
	return phone, None


def queue_session_reminders(now=None) -> dict:
	"""The per-minute dispatcher for the two reminder times on each course.

	A course's evening time queues tomorrow's sessions and its morning time
	queues today's. The job looks at a two-minute window so a scheduler tick
	that lands a little late still sends; the dedupe key keeps the second tick
	from writing the same row twice.
	"""
	now = now or now_datetime()
	today = now.date()
	minute_of_day = now.hour * 60 + now.minute
	result = {"sessions": 0, "queued": 0, "emailed": 0}

	for course in frappe.get_all(
		"LMS Course",
		filters={"published": 1},
		fields=[
			"name",
			"title",
			"session_reminder_evening",
			"session_reminder_morning",
		],
	):
		doc = frappe.get_doc("LMS Course", course.name)
		if not doc.sessions:
			continue
		for reminder, session_day in (
			(doc.session_reminder_evening, add_days(today, 1)),
			(doc.session_reminder_morning, today),
		):
			if not reminder or not _just_reached(reminder, minute_of_day):
				continue
			for session in [row for row in doc.sessions if str(row.session_date) == str(session_day)]:
				result["sessions"] += 1
				sent = _queue_one_session(course.name, doc.title, session, now)
				result["queued"] += sent["queued"]
				result["emailed"] += sent["emailed"]
	return result


def flush_outbox() -> dict:
	"""Send the oldest queued WhatsApp rows, no faster than the decided pace."""
	if not channel_enabled():
		return {"sent": 0, "stopped": "channel off"}
	now = now_datetime()
	if not WINDOW_START_HOUR <= now.hour < WINDOW_END_HOUR:
		return {"sent": 0, "stopped": "outside the sending window"}

	lock = frappe.cache.lock(
		"lms:whatsapp-flush",
		timeout=300,
		blocking_timeout=0,
		raise_on_release_error=False,
	)
	if not lock.acquire():
		return {"sent": 0, "stopped": "another run holds the lock"}
	try:
		sent = 0
		for row in _pending_rows(now):
			if sent >= MAX_PER_RUN or _sent_today() >= DAILY_LIMIT:
				break
			if _expired(row, now):
				_end(row, "Not sent", _("it waited more than a day"))
				continue
			phone, reason = whatsapp_recipient(row.member, course=row.course)
			if not phone:
				_end(row, "Not sent", reason)
				continue
			if row.kind == KIND_SESSION and not _session_still_ahead(row, now):
				_end(row, "Not sent", _("the session has passed or was removed"))
				continue

			_wait_for_spacing()
			try:
				gateway_id = send_text(phone, row.body or "")
			except WhatsAppError as error:
				_fail(row, error, now)
				continue
			_set_last_send()
			frappe.db.set_value(
				"LMS WhatsApp Message",
				row.name,
				{
					"status": "Sent",
					"phone": phone,
					"sent_on": now_datetime(),
					"gateway_id": gateway_id,
					"attempts": (row.attempts or 0) + 1,
					"error": "",
				},
			)
			sent += 1
		return {"sent": sent}
	finally:
		lock.release()


def _queue_one_session(course: str, course_title: str, session, now) -> dict:
	"""Queue and mail one session's reminders to every eligible learner."""
	link = _session_link(course, session)
	date_text = format_date(session.session_date, "dd/MM/yyyy")
	time_text = _time_text(session.start_time)
	result = {"queued": 0, "emailed": 0}

	for enrollment in frappe.get_all(
		"LMS Enrollment", filters={"course": course}, fields=["member", "organisation"]
	):
		member = enrollment.member
		if not frappe.db.get_value("User", member, "enabled"):
			continue
		first_name = frappe.db.get_value("User", member, "first_name") or member
		wa_key = _dedupe_key(course, session, member, channel="WhatsApp")
		email_key = _dedupe_key(course, session, member, channel="Email")

		text = " ".join(
			[
				_("Hello {0}, a reminder: {1} — {2} on {3} at {4} IST.").format(
					first_name, course_title, session.title, date_text, time_text
				),
				_session_where(session),
				link,
				_footer(course_title),
			]
		)

		if not _already_sent(wa_key, "WhatsApp"):
			phone, reason = whatsapp_recipient(member, course=course)
			if phone:
				if _queue(
					member=member,
					phone=phone,
					kind=KIND_SESSION,
					course=course,
					organisation=enrollment.organisation,
					session_date=session.session_date,
					session_id=session.session_id,
					body=text,
					dedupe_key=wa_key,
				):
					result["queued"] += 1
			else:
				_refuse(
					member=member,
					kind=KIND_SESSION,
					course=course,
					organisation=enrollment.organisation,
					session_date=session.session_date,
					session_id=session.session_id,
					reason=reason,
					dedupe_key=wa_key,
				)

		if not _already_sent(email_key, "Email"):
			try:
				send_branded_mail(
					recipients=[member],
					subject=_("Reminder: {0} on {1}").format(session.title, date_text),
					template="session_reminder",
					args={
						"first_name": first_name,
						"course_title": course_title,
						"session_title": session.title,
						"session_date": date_text,
						"session_time": time_text,
						"mode": session.mode,
						"venue": session.venue,
						"link": link,
						"app_name": app_name(),
					},
					copy_owner=False,
				)
				_record(
					member=member,
					phone=normalise_phone(frappe.db.get_value("User", member, "mobile_no")),
					kind=KIND_SESSION,
					course=course,
					organisation=enrollment.organisation,
					session_date=session.session_date,
					channel="Email",
					status="Sent",
					sent_on=now,
					dedupe_key=email_key,
				)
				result["emailed"] += 1
			except Exception as error:
				frappe.log_error(title="session-reminder-email", message=frappe.get_traceback())
				_record(
					member=member,
					kind=KIND_SESSION,
					course=course,
					organisation=enrollment.organisation,
					session_date=session.session_date,
					channel="Email",
					status="Failed",
					error=str(error)[:500],
					dedupe_key=email_key,
				)

	return result


def _session_link(course: str, session) -> str:
	# The course page, always: a lesson's address on the learner side is its
	# position (chapterNumber-lessonNumber), not its docname, so building a
	# lesson URL from the Link would hand out a 404.
	return _course_link(course)


def _course_link(course: str) -> str:
	"""The public course page, shared by notices, reminders and the preview."""
	return f"{get_url().rstrip('/')}/lms/courses/{course}"


def _session_where(session) -> str:
	parts = [session.mode or "Online"]
	if session.venue:
		parts.append(session.venue)
	return " · ".join(part for part in parts if part)


def _time_text(value) -> str:
	if not value:
		return ""
	if isinstance(value, timedelta):
		minutes = value.seconds // 60
		return f"{minutes // 60:02d}:{minutes % 60:02d}"
	if isinstance(value, day_time):
		return f"{value.hour:02d}:{value.minute:02d}"
	return format_time(value, "HH:mm")


def _queue(**values) -> bool:
	"""Write a Queued row, or a Not sent one when the channel is off; True when queued."""
	if not channel_enabled():
		_record(status="Not sent", error=_("the WhatsApp channel is off"), **values)
		return False
	_record(status="Queued", **values)
	return True


def _refuse(reason: str, **values) -> None:
	_record(status="Not sent", error=reason, **values)


def _record(status: str, **values) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "LMS WhatsApp Message",
			"member_name": frappe.db.get_value("User", values.get("member"), "full_name"),
			"channel": "WhatsApp",
			"status": status,
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _already_sent(key: str, channel: str) -> bool:
	# A Failed row does not count: the next reminder run may try it again.
	return frappe.db.exists(
		"LMS WhatsApp Message",
		{"dedupe_key": _channel_key(key, channel), "channel": channel, "status": ("!=", "Failed")},
	)


def _dedupe_key(course: str, session, member: str, channel: str = "WhatsApp") -> str:
	raw = "|".join(
		str(part)
		for part in (
			course,
			session.session_date,
			session.start_time,
			session.title,
			member,
		)
	)
	digest = hashlib.sha256(raw.encode()).hexdigest()[:32]
	return _channel_key(digest, channel)


def _channel_key(key: str, channel: str) -> str:
	return f"{channel}:{key}" if not key.startswith(f"{channel}:") else key


def _just_reached(reminder: str, minute_of_day: int) -> bool:
	reminder_minute = _minutes(reminder)
	return reminder_minute <= minute_of_day < reminder_minute + REMINDER_MATCH_MINUTES


def _minutes(value) -> int:
	"""(Hour * 60 + minute) for a Time field, which reads back as a timedelta."""
	if isinstance(value, timedelta):
		return value.seconds // 60
	if isinstance(value, day_time):
		return value.hour * 60 + value.minute
	parts = str(value).split(":")
	return int(parts[0]) * 60 + int(parts[1])


def _pending_rows(now):
	rows = frappe.get_all(
		"LMS WhatsApp Message",
		filters={"status": "Queued", "channel": "WhatsApp"},
		fields=[
			"name",
			"member",
			"course",
			"kind",
			"session_date",
			"body",
			"attempts",
			"next_attempt_at",
			"creation",
		],
		order_by="creation asc",
		limit=200,
	)
	return [row for row in rows if not row.next_attempt_at or str(row.next_attempt_at) <= str(now)]


def _expired(row, now) -> bool:
	return row.creation and str(row.creation) < str(add_days(now, -1))


def _session_still_ahead(row, now) -> bool:
	if not row.course or not row.session_date:
		return False
	doc = frappe.get_doc("LMS Course", row.course)
	for session in doc.sessions:
		if row.session_id:
			if session.session_id != row.session_id:
				continue
		elif str(session.session_date) != str(row.session_date):
			continue
		if not session.start_time:
			return True
		return _session_start(row.session_date, session.start_time) > now
	return False


def _session_start(date_value, start_time):
	"""The session's start as a datetime.

	A MariaDB Time reads back as a timedelta, whose `str()` is "9:30:00" — one
	digit hour, which would make a string comparison put 09:30 after 10:00. The
	clock is rebuilt zero-padded and parsed as a datetime.
	"""
	if isinstance(start_time, timedelta):
		total = int(start_time.total_seconds())
		clock = f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"
	elif isinstance(start_time, day_time):
		clock = f"{start_time.hour:02d}:{start_time.minute:02d}:{start_time.second:02d}"
	else:
		parts = str(start_time).split(":")
		clock = ":".join(part.zfill(2) for part in parts[:3])
	return get_datetime(f"{date_value} {clock}")


def _fail(row, error: Exception, now) -> None:
	attempts = (row.attempts or 0) + 1
	status = "Failed" if attempts >= MAX_ATTEMPTS else "Queued"
	frappe.db.set_value(
		"LMS WhatsApp Message",
		row.name,
		{
			"status": status,
			"attempts": attempts,
			"error": str(error)[:500],
			"next_attempt_at": add_to_date(now, minutes=RETRY_MINUTES) if status == "Queued" else None,
		},
	)


def _end(row, status: str, reason: str) -> None:
	frappe.db.set_value(
		"LMS WhatsApp Message",
		row.name,
		{"status": status, "error": reason, "next_attempt_at": None},
	)


def _sent_today() -> int:
	start = now_datetime().replace(hour=0, minute=0, second=0, microsecond=0)
	return frappe.db.count(
		"LMS WhatsApp Message",
		{"channel": "WhatsApp", "status": "Sent", "sent_on": (">=", start)},
	)


def _wait_for_spacing() -> None:
	last = frappe.cache.get_value("lms:whatsapp:last-send")
	if not last:
		return
	remaining = SPACING_SECONDS - (time.time() - float(last))
	if remaining > 0:
		time.sleep(remaining)


def _set_last_send() -> None:
	frappe.cache.set_value("lms:whatsapp:last-send", time.time())


def _footer(course_title: str) -> str:
	return _("Sent by {0} for {1}. Reply STOP to stop these messages.").format(app_name(), course_title)


def _with_footer(body: str, course_title: str) -> str:
	return f"{body}\n\n{_footer(course_title)}"
