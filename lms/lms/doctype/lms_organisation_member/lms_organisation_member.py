# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from lms.lms.permissions import ORGANISATION_ADMIN, organisation_memberships


class LMSOrganisationMember(Document):
	"""One person's membership of one organisation, and the role they hold there.

	The membership table is the truth about who belongs where. The single
	`lms_organisation` link on User is kept in step with it: the organisation of
	an Admin row wins, otherwise the most recently created active membership,
	otherwise nothing.
	"""

	def validate(self):
		self.member_name = self._member_name()
		self._validate_no_duplicate()

	def _member_name(self):
		"""The person's name, for the list to show.

		The row is named by a hash, so the name is what the desk's list has to
		read: without it every row is a blank line."""
		if not self.member:
			return None
		return frappe.db.get_value("User", self.member, "full_name") or self.member

	def on_update(self):
		previous = self.get_doc_before_save()
		if previous and previous.member and previous.member != self.member:
			# The row was moved to another person, so the one it left has to have
			# their own organisation recomputed as well.
			self.sync_user_organisation(previous.member)
		self.sync_user_organisation(self.member)

	def after_delete(self):
		self.sync_user_organisation(self.member)

	def sync_user_organisation(self, member=None):
		"""Keep a member's single organisation link in step with the table.

		The link is the tenant key the audit trail chains on, so it names one
		organisation: the one of the member's Admin row if they have one, else the
		organisation of their most recently created active membership, else nothing.
		"""
		member = member or self.member
		if not member:
			return

		organisation = self._organisation_for(member)
		frappe.db.set_value("User", member, "lms_organisation", organisation)
		frappe.clear_document_cache("User", member)

	@staticmethod
	def _organisation_for(member: str) -> str | None:
		"""The organisation the membership table gives this member.

		An Admin row wins over a Supervisor row, and among rows of the same kind the
		most recently created one wins.
		"""
		memberships = organisation_memberships(member)
		if not memberships:
			return None
		for row in memberships:
			if row.role == ORGANISATION_ADMIN:
				return row.organisation
		return memberships[0].organisation

	def _validate_no_duplicate(self):
		"""One active membership row per member per organisation: a second one would
		make "which organisation is this person in?" answerable two ways."""
		if not self.organisation or not self.member:
			return

		filters = {"organisation": self.organisation, "member": self.member, "active": 1}
		if self.name:
			filters["name"] = ["!=", self.name]

		if frappe.db.exists("LMS Organisation Member", filters):
			frappe.throw(
				_("{0} is already a member of {1}.").format(self.member, self.organisation),
				frappe.ValidationError,
			)
