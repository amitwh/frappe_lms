# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt
"""Replace the framework's stock website branding with ConcreteInfo's.

Frappe renders "Built on Frappe" under every website page when
`Website Settings.footer_powered` is empty. A site parameter can suppress it,
but a parameter is per site and a new site would get the stock line back, so
this patch writes the ConcreteInfo footer once on every site. A footer the
site owner already set to something of their own is kept.

The app name is treated the same way: an empty name, or one that still says
Frappe, becomes "ConcreteInfo LMS"; a name an owner chose is left alone.
"""

import frappe

APP_NAME = "ConcreteInfo LMS"
FOOTER = "ConcreteInfo"


def execute():
	settings = frappe.db.get_single_value("Website Settings", "app_name")
	if not settings or "frappe" in settings.lower():
		frappe.db.set_single_value("Website Settings", "app_name", APP_NAME)

	footer = frappe.db.get_single_value("Website Settings", "footer_powered")
	if not footer or "frappe" in footer.lower():
		frappe.db.set_single_value("Website Settings", "footer_powered", FOOTER)
