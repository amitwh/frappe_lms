# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class LMSSessionAttendance(Document):
	def validate(self):
		"""One row per person per session; a second row would count twice."""
		if not self.course or not self.session_id or not self.member:
			return
		filters = {
			"course": self.course,
			"session_id": self.session_id,
			"member": self.member,
		}
		if self.name:
			filters["name"] = ["!=", self.name]
		if frappe.db.exists("LMS Session Attendance", filters):
			frappe.throw(
				_("{0} already has an attendance row for this session.").format(self.member),
				frappe.ValidationError,
			)
