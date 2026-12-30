"""The queue for a full batch. A free seat is offered, never taken for someone:
the person at the front is told, and enrolls (and pays) themselves."""

import frappe
from frappe import _
from frappe.utils import add_to_date, escape_html, get_url, getdate, now_datetime, today

from lms.lms.branded_mail import send_branded_mail
from lms.lms.locking import locked_count
from lms.lms.permissions import can_view_batch
from lms.lms.student_view import batch_learners
from lms.lms.utils import get_lms_path

# How long someone has before the seat is offered to the next in line too.
OFFER_HOURS = 24


def _batch(batch: str) -> frappe._dict:
	row = frappe.db.get_value(
		"LMS Batch", batch, ["name", "title", "seat_count", "published", "start_date"], as_dict=True
	)
	if not row or not (row.published or can_view_batch(batch)):
		frappe.throw(_("No such batch."), frappe.DoesNotExistError)
	return row


def free_seats(batch: str, seat_count: int) -> int | None:
	"""None when the batch has no limit."""
	if not seat_count:
		return None
	return max(0, seat_count - len(frappe.get_all("LMS Batch Enrollment", batch_learners(batch))))


@frappe.whitelist(methods=["POST"])
def get_waitlist_status(batch: str) -> dict:
	row = _batch(batch)
	mine = frappe.db.get_value(
		"LMS Batch Waitlist", {"batch": batch, "member": frappe.session.user}, "creation"
	)
	position = None
	if mine:
		position = frappe.db.count("LMS Batch Waitlist", {"batch": batch, "creation": ("<=", mine)})
	return {"full": free_seats(batch, row.seat_count) == 0, "position": position}


@frappe.whitelist(methods=["POST"])
def join_waitlist(batch: str) -> dict:
	row = _batch(batch)
	if frappe.session.user == "Guest":
		raise frappe.PermissionError
	# Locked so a double press adds one place, not two.
	frappe.db.get_value("LMS Batch", batch, "name", for_update=True)
	if frappe.db.exists("LMS Batch Enrollment", {"batch": batch, "member": frappe.session.user}):
		frappe.throw(_("You are already in this batch."))
	if free_seats(batch, row.seat_count) != 0:
		frappe.throw(_("This batch has a free seat. Enroll in it instead."))
	if not locked_count("LMS Batch Waitlist", {"batch": batch, "member": frappe.session.user}):
		# nosemgrep: lms-unjustified-ignore-permissions - the caller adds only themselves
		frappe.get_doc(
			{"doctype": "LMS Batch Waitlist", "batch": batch, "member": frappe.session.user}
		).insert(ignore_permissions=True)
	return get_waitlist_status(batch)


@frappe.whitelist(methods=["POST"])
def leave_waitlist(batch: str) -> dict:
	frappe.db.delete("LMS Batch Waitlist", {"batch": batch, "member": frappe.session.user})
	return get_waitlist_status(batch)


def offer_free_seats() -> int:
	"""Hourly. Tell as many waiting people as there are seats; repeat for others a day later."""
	offered = 0
	for batch in frappe.get_all("LMS Batch Waitlist", pluck="batch", distinct=True):
		row = frappe.db.get_value(
			"LMS Batch", batch, ["title", "seat_count", "published", "start_date"], as_dict=True
		)
		if not row or not row.published or (row.start_date and getdate(row.start_date) < getdate(today())):
			frappe.db.delete("LMS Batch Waitlist", {"batch": batch})
			continue
		# Anyone who has since got in is no longer waiting.
		enrolled = frappe.get_all("LMS Batch Enrollment", {"batch": batch}, pluck="member")
		if enrolled:
			frappe.db.delete("LMS Batch Waitlist", {"batch": batch, "member": ("in", enrolled)})
		free = free_seats(batch, row.seat_count)
		waiting = frappe.get_all(
			"LMS Batch Waitlist", {"batch": batch}, ["name", "member", "notified_on"], order_by="creation asc"
		)
		cutoff = add_to_date(now_datetime(), hours=-OFFER_HOURS)
		# Offers still open count against the free seats.
		open_offers = sum(1 for w in waiting if w.notified_on and w.notified_on > cutoff)
		spare = len(waiting) if free is None else max(0, free - open_offers)
		for person in [w for w in waiting if not w.notified_on][:spare]:
			link = get_url(f"/{get_lms_path()}/batches/{batch}")
			send_branded_mail(
				recipients=[person.member],
				subject=_("A seat is free in {0}").format(row.title),
				message='<p>{}</p><p><a href="{}">{}</a></p>'.format(
					escape_html(
						_("A seat has opened in {0}. It goes to whoever enrolls first.").format(row.title)
					),
					escape_html(link),
					escape_html(_("Open the batch")),
				),
				copy_owner=False,
			)
			frappe.db.set_value("LMS Batch Waitlist", person.name, "notified_on", now_datetime())
			offered += 1
	return offered
