# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from lms.install import load_install_data


def execute():
	"""Add `whatsapp_opt_out` to User.

	Fresh installs get it from lms/install_data/custom_field.json; existing
	sites need this patch. permlevel 0 on purpose: the members screen shows the
	toggle, and the narrow roles that may read a User profile already gate who
	sees it.
	"""
	fields = {
		"User": [
			field
			for field in load_install_data("custom_field.json")["User"]
			if field["fieldname"] == "whatsapp_opt_out"
		]
	}
	create_custom_fields(fields, update=True)
