# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt

import frappe
from frappe.model.document import Document


class LMSCourseSession(Document):
	def validate(self):
		"""Give the row a stable id the first time it is saved.

		Attendance points at a session by this id, because a child row's own
		`name` changes with the parent and the row has no other stable key. An
		existing id is never replaced: moving a session's date must not orphan
		the attendance already marked against it.
		"""
		if not self.session_id:
			self.session_id = frappe.generate_hash(length=12)
