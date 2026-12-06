# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class LMSPointEvent(Document):
	"""One row of the append-only points ledger.

	Rows are written by lms.lms.points.award alone, which reads the values
	from the LMS Point Rule single and inserts with ignore_permissions
	(because the hooks run as the learner who earned the points, not as a
	role that may create ledger rows). This controller holds the two
	invariants the ledger is built on:

	- append-only: a row that is already in the database can never be
	  saved again, whatever the path -- validate/before_save/on_update
	  catch ordinary saves, and the db_update override catches the ones
	  that skip hooks (update_after_submit, db_update_all, a stray direct
	  call). Deletion stays a System Manager permission decision, like
	  every other doctype.
	- one award per (member, event, ref_name): a second row for the same
	  triple is refused here, so a hook firing twice (or two concurrent
	  requests racing past award()'s pre-read) cannot double-count.

	Both refuse with frappe.ValidationError rather than correcting the row
	silently: a caller trying to rewrite history is a bug to surface, not
	a condition to absorb.
	"""

	def validate(self):
		self.refuse_update_of_existing_row()
		self.refuse_duplicate()

	def before_insert(self):
		# The insert marks itself: by the time on_update runs, frappe has
		# already cleared __islocal (db_insert does it), so is_new() no
		# longer tells an insert from a save of a stored row.
		self.flags.inserted_now = True

	def before_save(self):
		self.refuse_update_of_existing_row()

	def on_update(self):
		# on_update runs on the insert path as well, after the row is in the
		# database, so the gate cannot be is_new() there -- an insert that
		# refused itself would mean no award could ever be written.
		if self.flags.inserted_now:
			return
		self.refuse_update_of_existing_row()

	def db_update(self):
		# The framework's own db_update routes a nameless local doc to
		# db_insert; that fallback is kept, everything else is an update
		# attempt and refused.
		self.refuse_update_of_existing_row()
		super().db_update()

	def refuse_update_of_existing_row(self):
		"""Inserts pass (is_new() holds until db_insert clears __islocal); a
		loaded row being saved again does not."""
		if self.is_new():
			return
		frappe.throw(
			_("LMS Point Event rows are append-only; {0} cannot be saved again.").format(self.name),
			frappe.ValidationError,
		)

	def refuse_duplicate(self):
		"""A second row for the same (member, event, ref_name) is refused.

		Only reachable on inserts: updates are refused first in validate.
		The fresh hash name cannot collide with the stored row, so no
		self-exclusion filter is needed.
		"""
		duplicate = frappe.db.exists(
			self.doctype,
			{"member": self.member, "event": self.event, "ref_name": self.ref_name},
		)
		if duplicate:
			frappe.throw(
				_("{0} already has a {1} award for {2}.").format(self.member, self.event, self.ref_name),
				frappe.ValidationError,
			)
