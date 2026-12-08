from datetime import timedelta
from html import unescape

import frappe
from frappe.core.doctype.navbar_settings.navbar_settings import get_app_logo
from frappe.utils import cint, now_datetime, sha256_hash

from lms.lms.branded_mail import app_name


def _first_name(user_name: str) -> str:
	"""The name the learner is greeted by, as text.

	Accounts the app creates keep their first name HTML-escaped, and the page
	escapes whatever it prints; the stored form is unwrapped here so the name is
	escaped once, not twice ("O&#x27;Brien" must not reach the page as
	"O&amp;#x27;Brien").
	"""
	return unescape(frappe.db.get_value("User", user_name, "first_name") or "")


def get_context(context):
	"""The page a learner lands on from an invitation mail's set-password link.

	This page REPLACES the framework's own /update-password: the website router
	loads every installed app's www pages in install order and merges them, so a
	page of the same route in the LMS app wins for every mail the site sends.

	It reads only: nothing a GET does here may invalidate the link the learner
	came in with, so the User's reset-key fields are never written.
	"""
	context.no_cache = 1
	context.logo = get_app_logo()
	context.app_name = app_name()

	key = frappe.form_dict.get("key")
	if key:
		_state_for_key(key, context)
	elif frappe.session.user == "Guest":
		# The framework's old-password flow needs a signed-in user.
		frappe.flags.redirect_location = "/login"
		raise frappe.Redirect
	else:
		context.link_state = "old_password"
		context.user_email = frappe.session.user
		context.user_first_name = _first_name(frappe.session.user)
	return context


def _state_for_key(key, context):
	"""Set link_state, and the account details the page may show, for a key.

	The expiry rule is the framework's own (_get_user_for_update_password): the
	link dies `reset_password_link_expiry_duration` seconds after it was
	generated, and an empty or 0 duration means it never expires. `unknown` and
	`expired` carry only the email; `ready` alone may show the name and whether
	this is the learner's first setup.
	"""
	user = frappe.db.get_value(
		"User",
		{"reset_password_key": sha256_hash(key)},
		["name", "last_reset_password_key_generated_on", "last_login"],
	)
	if not user:
		context.link_state = "unknown"
		return

	user_name, generated_on, last_login = user
	expiry = cint(frappe.get_system_settings("reset_password_link_expiry_duration"))
	if expiry and now_datetime() > generated_on + timedelta(seconds=expiry):
		context.link_state = "expired"
		context.user_email = user_name
		return

	context.link_state = "ready"
	context.user_email = user_name
	context.user_first_name = _first_name(user_name)
	# An invited participant's account is created with a random password nobody knows, so
	# "has a password" cannot tell a first setup from a reset; a sign-in can.
	context.first_setup = not last_login
