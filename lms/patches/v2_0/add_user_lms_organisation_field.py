import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from lms.install import load_install_data


def execute():
	"""Add the `lms_organisation` link to User.

	Fresh installs get the field from lms/install_data/custom_field.json through
	create_user_custom_fields(); existing sites need this patch.

	permlevel 0, on purpose: organisation membership is not secret -- it is the
	tenant key the audit trail chains on -- and the roles that may read a User
	profile are already narrow (System Manager, Moderator and Administrator;
	Course Creator and Batch Evaluator hold select only, so they never see a
	field value).
	"""
	fields = {
		"User": [
			field
			for field in load_install_data("custom_field.json")["User"]
			if field["fieldname"] == "lms_organisation"
		]
	}
	create_custom_fields(fields, update=True)
