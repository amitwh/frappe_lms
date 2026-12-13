# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt
# LMS Settings gained `gst_rate`, the full GST percentage the invoice split
# uses. `bench migrate` creates the column from the DocType file; on a single
# DocType the existing row reads 0 for a new column, so the value is written
# here as well as in the backfill patch that follows it.

import frappe


def execute():
	if not frappe.db.get_single_value("LMS Settings", "gst_rate"):
		frappe.db.set_single_value("LMS Settings", "gst_rate", 18)
