# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Say in the seeded participant invitation that the learner is signed in at once.

The first mail told new participants to sign in afterwards; setting the
password signs them in and takes them straight to their course, so the body
now says so, and names the day the link stops working. The body is authored by
the app, so this updates the seeded copy in place; a site that chose its own
template keeps it, because the settings field is only filled while blank (as
in the seed patch).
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
