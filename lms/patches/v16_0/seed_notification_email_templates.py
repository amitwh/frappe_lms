# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Seed the notification Email Templates and point LMS Settings at them.

Each of the five Email Template slots on LMS Settings (batch confirmation,
certificate, payment reminder, and the two mentor flows) holds a record whose
body send_branded_mail wraps in the branded masthead and footer. Sites without
the records fall back to the code templates; this patch gives every site the
editable versions and fills only settings fields that are still blank, so a
site's own choices are never overwritten.
"""

import frappe

TEMPLATES = {
	"Batch Confirmation": {
		"subject": "Your seat in {{ title }} is confirmed",
		"body": """<div style="font-size: 15px; line-height: 1.6; color: #1f2937;">
	<p>Dear {{ student_name | e }},</p>
	<p>We are pleased to inform you that you have been enrolled in <b>{{ title | e }}</b>. Congratulations!</p>
	<p><b>Batch Start Date:</b> {{ frappe.utils.format_date(start_date, "medium") }}</p>
	{% if medium %}<p><b>Medium:</b> {{ medium | e }}</p>{% endif %}
	<p><b>Timings:</b> {{ frappe.utils.format_time(start_time, "hh:mm a") }}</p>
	<p style="margin: 16px 0;">
		<a href="{{ site_url }}{{ get_lms_route('batches/' ~ name) }}"
			style="background-color: #e5461f; color: #ffffff; padding: 10px 18px; border-radius: 6px; text-decoration: none; font-weight: 600;">
			View your batch
		</a>
	</p>
	<p>If you have any questions or require assistance, feel free to contact us.</p>
	<p>Team ConcreteInfo</p>
</div>""",
	},
	"Certification Email": {
		"subject": "Your {{ course_title | e }} certificate is ready",
		"body": """<div style="font-size: 15px; line-height: 1.6; color: #1f2937;">
	<p>Dear {{ member_name | e }},</p>
	<p>Congratulations — you have successfully earned your certification for the <b>{{ course_title | e }}</b> course.</p>
	<p>With this certification, you can now showcase your updated skills and share your achievement with your colleagues and on LinkedIn. To access your certificate, please click on the link below while logged in to the portal.</p>
	<p style="margin: 16px 0;">
		<a href="{{ site_url }}/api/method/frappe.utils.print_format.download_pdf?doctype=LMS+Certificate&name={{ name }}&format={{ template | urlencode }}&no_letterhead=1"
			style="background-color: #e5461f; color: #ffffff; padding: 10px 18px; border-radius: 6px; text-decoration: none; font-weight: 600;">
			Download your certificate
		</a>
	</p>
	<p>Once again, congratulations on this significant accomplishment.</p>
	<p>Team ConcreteInfo</p>
</div>""",
	},
	"Payment Reminder": {
		"subject": "Complete your {{ title | e }} enrollment",
		"body": """<div style="font-size: 15px; line-height: 1.6; color: #1f2937;">
	<p>Hi {{ billing_name | e }},</p>
	<p>We noticed that you started enrolling in the {{ type | e }} <b>{{ title | e }}</b> but didn't complete your payment.</p>
	<p>We have a limited number of seats, and they won't be available for long! Don't miss this opportunity to enhance your skills.</p>
	<p style="margin: 16px 0;">
		<a href="{{ link }}"
			style="background-color: #e5461f; color: #ffffff; padding: 10px 18px; border-radius: 6px; text-decoration: none; font-weight: 600;">
			Complete your enrollment
		</a>
	</p>
	<p>If you have any questions or need assistance, feel free to reach out to our support team at amit@concreteinfo.in.</p>
	<p>Looking forward to seeing you enrolled!</p>
	<p>Team ConcreteInfo</p>
</div>""",
	},
	"Mentor Request Creation": {
		"subject": "Your mentor request has been received",
		"body": """<div style="font-size: 15px; line-height: 1.6; color: #1f2937;">
	<p>Dear {{ member_name | e }},</p>
	<p>Your mentor request has been received and is awaiting a mentor's acceptance. You will hear from us once a mentor picks it up.</p>
	<p>Team ConcreteInfo</p>
</div>""",
	},
	"Mentor Request Status Update": {
		"subject": "Update on your mentor request",
		"body": """<div style="font-size: 15px; line-height: 1.6; color: #1f2937;">
	<p>Dear {{ member_name | e }},</p>
	<p>The status of your mentor request has been updated to <b>{{ status | e }}</b>. Open the mentoring page on the site for the details.</p>
	<p>Team ConcreteInfo</p>
</div>""",
	},
}

SETTINGS_FIELDS = {
	"batch_confirmation_template": "Batch Confirmation",
	"certification_template": "Certification Email",
	"payment_reminder_template": "Payment Reminder",
	"mentor_request_creation": "Mentor Request Creation",
	"mentor_request_status_update": "Mentor Request Status Update",
}


def execute():
	for name, spec in TEMPLATES.items():
		if frappe.db.exists("Email Template", name):
			continue
		frappe.get_doc(
			{
				"doctype": "Email Template",
				"__newname": name,
				"name": name,
				"subject": spec["subject"],
				"use_html": 1,
				"response_html": spec["body"],
			}
		).insert(ignore_permissions=True)

	settings = frappe.get_single("LMS Settings")
	changed = False
	for fieldname, template in SETTINGS_FIELDS.items():
		if not settings.get(fieldname):
			settings.set(fieldname, template)
			changed = True
	if changed:
		settings.flags.ignore_permissions = True
		settings.save()
	frappe.db.commit()
