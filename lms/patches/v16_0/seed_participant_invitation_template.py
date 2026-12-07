# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Seed the participant invitation Email Template and point LMS Settings at it.

The invitation a participant created by the CSV import receives is editable,
like the other five mails: the template lives in the sixth Email Template slot
on LMS Settings. Sites without the record fall back to the plain invitation
message; this patch gives every site the editable version and fills the
settings field only while it is still blank, so a site's own choice is never
overwritten.
"""

import frappe

TEMPLATE_NAME = "LMS Participant Invitation"

SUBJECT = "You have been enrolled in {{ course_title | e }}"

BODY = """<div style="font-size: 15px; line-height: 1.6; color: #1f2937;">
<p>Dear {{ participant_name | e }},</p>
<p>Welcome! You have been enrolled in <b>{{ course_title | e }}</b>. Your account was created with this email address ({{ email | e }}), so on your first visit you can sign in and use "Forgot Password" to set your own password.</p>
<p style="margin: 16px 0;">
	<a href="{{ site_url }}/lms"
		style="background-color: #e5461f; color: #ffffff; padding: 10px 18px; border-radius: 6px; text-decoration: none; font-weight: 600;">
		Go to the learning portal
	</a>
</p>
<p>We look forward to seeing you there.</p>
<p>Team ConcreteInfo</p>
</div>"""


def execute():
	if not frappe.db.exists("Email Template", TEMPLATE_NAME):
		frappe.get_doc(
			{
				"doctype": "Email Template",
				"__newname": TEMPLATE_NAME,
				"name": TEMPLATE_NAME,
				"subject": SUBJECT,
				"use_html": 1,
				"response_html": BODY,
			}
		).insert(ignore_permissions=True)

	settings = frappe.get_single("LMS Settings")
	if not settings.get("participant_invitation_template"):
		settings.set("participant_invitation_template", TEMPLATE_NAME)
		settings.flags.ignore_permissions = True
		settings.save()
	frappe.db.commit()
