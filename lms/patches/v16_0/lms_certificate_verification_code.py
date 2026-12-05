import frappe

from lms.lms.doctype.lms_certificate.lms_certificate import generate_verification_code


def execute():
	"""LMS Certificate gained the `verification_code` column
	(lms/lms/doctype/lms_certificate/lms_certificate.json). The column itself is
	created by `bench migrate` syncing the DocType file, so this patch only
	records the change on existing sites.

	The certificates that already exist were issued before the column did, so
	they carry no code and cannot be verified. Give each one a code of its own,
	the same way the controller gives one to every new certificate. The write is
	a raw set_value: a certificate that was issued years ago must not suddenly
	mail its holder again.
	"""
	for name in frappe.get_all(
		"LMS Certificate",
		filters={"verification_code": ["is", "not set"]},
		pluck="name",
	):
		code = generate_verification_code()
		if not code:
			frappe.throw("Could not generate a unique verification code for every certificate.")
		frappe.db.set_value("LMS Certificate", name, "verification_code", code)
