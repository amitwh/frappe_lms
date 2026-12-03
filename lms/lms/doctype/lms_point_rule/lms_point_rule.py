# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class LMSPointRule(Document):
	"""How many points each event is worth. A single, no behaviour of its own.

	The defaults are the spec's (10/25/40/100/15) but they only reach the
	ledger once an operator opens this doctype and saves it: until then
	tabSingles holds no row and lms.lms.points treats the whole feature as
	off (see lms.lms.points.get_rule_points). Values are read per award
	with cache=False, so an edit takes effect on the very next event
	without a deploy or a cache flush.
	"""
