# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt
"""Give the GST rate its 18% default on sites that already have the column.

The column arrived with `lms_settings_gst_rate`; on a single DocType a newly
added Float column reads 0 on the existing row, and the DocType default only
applies to a document created afterwards. The invoice helper falls back to 18
when the value is empty, so no tax was ever wrong, but the setting showed 0.
This sets the stored value once; a rate someone has since chosen is kept.
"""

import frappe


def execute():
	if not frappe.db.get_single_value("LMS Settings", "gst_rate"):
		frappe.db.set_single_value("LMS Settings", "gst_rate", 18)
