# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class LMSNudge(Document):
	"""One nudge mailed to a member of an organisation: which kind, for which course, when.

	Written by lms.lms.nudges alone. A row is the record of what went out, and the
	clock that keeps the next nudge of the same kind at arm's length.
	"""


def on_doctype_update():
	frappe.db.add_index("LMS Nudge", ["organisation", "member"])
