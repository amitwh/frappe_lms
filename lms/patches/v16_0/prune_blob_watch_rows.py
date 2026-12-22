# The old frontend stored the ephemeral blob: DOM src of a protected video as
# the watch row's source, so every page load orphaned another row that no
# later session could ever match again. Watch rows are now keyed on the stable
# asset name; these legacy rows are junk and are pruned.


import frappe


def execute():
	frappe.db.delete("LMS Video Watch Duration", {"source": ["like", "blob:%"]})
