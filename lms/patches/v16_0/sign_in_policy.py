# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""The sign-in policy settled after the 07-12 lockout, on every site of this fork.

A mailed password-setup link is useless when it dies in frappe's stock twenty
minutes: the learner who opens it the next morning lands on a form asking for a
current password they never set, retries, and locks themselves out. Three days,
then. Frappe's own failure tracker keeps its one-minute window but allows twenty
attempts instead of ten: it counts per address, so one office network sharing a
sign-in is enough for the stock limit to lock colleagues out. The lock that
guards an account, the audit trail's five failures in fifteen minutes, is not
touched here.

An operator's own choice stands: each value moves only off the stock default,
so a second run changes nothing.
"""

import frappe
from frappe.utils import cint

STOCK_LINK_EXPIRY = 1200  # seconds, frappe's default
LINK_EXPIRY = 3 * 24 * 60 * 60
STOCK_ATTEMPTS = 10
ATTEMPTS = 20

POLICY = (
	("reset_password_link_expiry_duration", STOCK_LINK_EXPIRY, LINK_EXPIRY),
	("allow_consecutive_login_attempts", STOCK_ATTEMPTS, ATTEMPTS),
)


def execute():
	for field, stock, chosen in POLICY:
		if cint(frappe.db.get_single_value("System Settings", field)) == stock:
			frappe.db.set_single_value("System Settings", field, chosen)
