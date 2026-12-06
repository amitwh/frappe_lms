# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class LMSOrganisation(Document):
	"""A client organisation of ConcreteInfo.

	The name is the organisation's own name (``autoname: field:organisation_name``),
	so it is also the tenant key every other table points at.
	"""

	def validate(self):
		if not self.is_new() and self.has_value_changed("organisation_name"):
			# The document name is derived from this field, so a change here would
			# leave the name and the field saying different things, and every
			# membership, course and batch pointing at the old name would dangle.
			frappe.throw(
				_("The organisation name cannot be changed once the organisation exists."),
				frappe.ValidationError,
			)
