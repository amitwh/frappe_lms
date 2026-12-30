"""A line manager's own people.

A manager is named on a membership row. They see how their direct reports are
getting on, and change nothing; the organisation's Admin names them.
"""

import frappe
from frappe import _
from frappe.utils import add_days, today

from lms.lms.organisation_members import _may_manage, _require_member

EXPIRING_WITHIN_DAYS = 30


def reports_of(user: str | None = None) -> set[str]:
	"""The people whose active membership names `user`, in organisations `user`
	still belongs to. Someone who has left stops seeing their old team."""
	user = user or frappe.session.user
	if not user or user == "Guest":
		return set()
	mine = frappe.get_all(
		"LMS Organisation Member", filters={"member": user, "active": 1}, pluck="organisation"
	)
	if not mine:
		return set()
	return set(
		frappe.get_all(
			"LMS Organisation Member",
			filters={"manager": user, "active": 1, "organisation": ("in", mine)},
			pluck="member",
		)
	) - {user}


@frappe.whitelist(methods=["POST"])
def set_member_manager(organisation: str, member: str, manager: str | None = None) -> dict:
	_may_manage(organisation)
	_require_member(organisation, member)
	manager = (manager or "").strip() or None
	if manager:
		if manager == member:
			frappe.throw(_("A person cannot be their own manager."), frappe.ValidationError)
		if not frappe.db.exists(
			"LMS Organisation Member",
			{"organisation": organisation, "member": manager, "active": 1},
		):
			frappe.throw(
				_("The manager must be an active member of this organisation."), frappe.ValidationError
			)
		_refuse_loop(organisation, member, manager)
	row = frappe.db.get_value("LMS Organisation Member", {"organisation": organisation, "member": member})
	frappe.db.set_value("LMS Organisation Member", row, "manager", manager)
	return {"member": member, "manager": manager}


def _refuse_loop(organisation: str, member: str, manager: str) -> None:
	seen, current = set(), manager
	while current and current not in seen:
		if current == member:
			frappe.throw(_("That would make someone their own manager's manager."), frappe.ValidationError)
		seen.add(current)
		current = frappe.db.get_value(
			"LMS Organisation Member", {"organisation": organisation, "member": current}, "manager"
		)


@frappe.whitelist(methods=["POST"])
def get_my_team() -> list[dict]:
	members = sorted(reports_of())
	if not members:
		return []
	names = dict(frappe.get_all("User", {"name": ("in", members)}, ["name", "full_name"], as_list=True))
	soon = add_days(today(), EXPIRING_WITHIN_DAYS)
	rows = {
		member: {
			"member": member,
			"full_name": names.get(member, member),
			"courses": 0,
			"completed": 0,
			"expiring": 0,
			"expired": 0,
		}
		for member in members
	}
	for row in frappe.get_all(
		"LMS Enrollment",
		filters={"member": ("in", members), "member_type": "Student"},
		fields=["member", "progress"],
	):
		rows[row.member]["courses"] += 1
		rows[row.member]["completed"] += int((row.progress or 0) >= 100)
	for row in frappe.get_all(
		"LMS Certificate",
		filters={"member": ("in", members), "published": 1, "expiry_date": ("<=", soon)},
		fields=["member", "expiry_date"],
	):
		rows[row.member]["expired" if str(row.expiry_date) < today() else "expiring"] += 1
	return sorted(rows.values(), key=lambda r: (r["full_name"] or "").lower())
