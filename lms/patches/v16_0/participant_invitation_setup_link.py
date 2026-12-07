# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Point the seeded participant invitation template at the one-click setup link.

The first body sent new participants through "Forgot Password"; with frappe's
default 20-minute reset-link expiry that left them on a form asking for a
current password they had never set. The body is authored by the app, so this
updates the seeded copy in place; a site that chose its own template keeps it,
because the settings field is only filled while blank (as in the seed patch).
"""

import frappe

from lms.patches.v16_0.seed_participant_invitation_template import BODY, SUBJECT, TEMPLATE_NAME


def execute():
	if frappe.db.exists("Email Template", TEMPLATE_NAME):
		frappe.db.set_value(
			"Email Template",
			TEMPLATE_NAME,
			{"subject": SUBJECT, "response_html": BODY},
		)
	frappe.db.commit()
