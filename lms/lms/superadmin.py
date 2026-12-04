"""Superadmin seeding and allowlist elevation for the ConcreteInfo LMS (ci-superadmin-seed).

The owner account is provisioned the same way in every ConcreteInfo app: the first deploy
claims the address - creating the account if it is missing, or taking over one somebody
else registered before it - and every later deploy leaves that account alone, re-checking
only its roles. A login from an allowlisted address is elevated on the spot.

Frappe v16 has no is_admin / is_superadmin / is_active / email_verified column on
tabUser, so the policy reads differently here:
  - "active"     -> User.enabled
  - "superadmin" -> the System Manager role, plus the LMS staff roles the SPA reads for
                    its admin view (Moderator, Course Creator). A System Manager on its
                    own lands on the student view of the dashboard.
  - "verified"   -> the User doc's own email field, matched against the allowlist.

The password is never printed, logged or returned.
"""

import os

import frappe

DEFAULT_SUPERADMIN_EMAIL = "amit@concreteinfo.in"
DEFAULT_SUPERADMIN_PASSWORD = "ConcreteInfo!321@"
DEFAULT_SUPERADMIN_EMAILS = "amit@concreteinfo.in,amit.wh@gmail.com"

# The desk superadmin role first, then the two LMS staff roles the frontend treats as an
# admin (is_moderator / is_instructor in frontend/src/pages/Home/Home.vue).
SUPERADMIN_ROLES = ("System Manager", "Moderator", "Course Creator")

SUPERADMIN_FIRST_NAME = "Amit"
SUPERADMIN_LAST_NAME = "Haridas"

# SUPERADMIN_RESET_PASSWORD is a one-deploy flag; these values read as "off".
RESET_PASSWORD_OFF = frozenset({"", "0", "false", "no"})


def superadmin_emails() -> set[str]:
	"""The addresses that may be elevated to superadmin, lowercased.

	SUPERADMIN_EMAILS overrides the list; an unset or empty value keeps the standard
	pair. The list is never widened from request data.
	"""
	raw = (os.environ.get("SUPERADMIN_EMAILS") or "").strip() or DEFAULT_SUPERADMIN_EMAILS
	return {part.strip().lower() for part in raw.split(",") if part.strip()}


def is_superadmin_email(email: str | None) -> bool:
	"""Whether the address is on the allowlist: lowercased and exact."""
	if not email:
		return False
	return email.strip().lower() in superadmin_emails()


def superadmin_email() -> str:
	"""The address of the seeded account."""
	return (os.environ.get("SUPERADMIN_EMAIL") or "").strip().lower() or DEFAULT_SUPERADMIN_EMAIL


def superadmin_seed_password() -> str:
	"""The password the seeded account is created with."""
	return (os.environ.get("SUPERADMIN_SEED_PASSWORD") or "").strip() or DEFAULT_SUPERADMIN_PASSWORD


def using_default_seed_password() -> bool:
	"""Whether the seed password is the estate default rather than an operator's own.

	The default is a known credential, so its use is reported - never its value.
	"""
	return not (os.environ.get("SUPERADMIN_SEED_PASSWORD") or "").strip()


def reset_password_requested() -> bool:
	"""Whether this deploy should also reset an existing account's password.

	One deploy only: the flag is taken off afterwards, so a seeder that reset on every
	deploy would silently undo a password change.
	"""
	value = (os.environ.get("SUPERADMIN_RESET_PASSWORD") or "").strip().lower()
	return value not in RESET_PASSWORD_OFF


def ensure_superadmin_roles(user) -> bool:
	"""Give an allowlisted account the superadmin roles; True when something changed.

	The guard is the account's own email field, so only an allowlisted address is ever
	elevated - never the session name, never anything the request carried.

	This path is safe on the strength of when it runs, not on the email field alone: it
	is reached only after a successful login, and the password of an allowlisted address
	only ever reaches that address's own mailbox (the sign-up mail). Somebody who
	registered an allowlisted address without owning it cannot sign in with it, so they
	cannot reach this. The deploy-time path has no such guarantee, which is why
	seed_superadmin_account claims the address instead of trusting it.
	"""
	if not user or not is_superadmin_email(user.get("email")):
		return False
	return bool(_add_missing_roles(user, SUPERADMIN_ROLES))


def seed_superadmin_account() -> dict:
	"""Claim the superadmin account at the seeded address and keep its roles in place.

	The first deploy claims the address: it creates the account when it is missing, and
	takes over one that somebody else registered before it - the seed password replaces
	whatever password that account had, so the squatter is locked out. The password is
	set before the roles go on, so there is never a moment when a foreign account holds
	System Manager while still holding its own password.

	Every later deploy leaves the account alone: an account a previous deploy seeded is
	a System User holding the superadmin roles, and its password survives - including a
	password the owner changed after handover. Only SUPERADMIN_RESET_PASSWORD forces a
	reset. Nothing about the password is returned, printed or logged.

	Returns the facts a caller may report: the address, whether the account was
	created, whether a pre-existing account was claimed, whether the password was
	reset, and the roles it holds.
	"""
	email = superadmin_email()
	created = False
	claimed = False
	password_reset = False

	if using_default_seed_password():
		# The estate default is a known credential, so its use is loud. The value
		# itself is never written anywhere.
		frappe.logger("lms", allow_site=True).warning(
			"Superadmin seed: the estate default password is in use (SUPERADMIN_SEED_PASSWORD is "
			"not set). Set it for a non-default password, and rotate the account's password after handover."
		)

	if frappe.db.exists("User", email):
		user = frappe.get_doc("User", email)
		if not _is_seeded_account(user):
			# Somebody registered this address before the first deploy. Take it over:
			# the seed password replaces theirs, so they cannot sign in with it.
			_reset_superadmin_password(user)
			claimed = True
		# The roles come after the password, and they are what moves the account onto
		# the desk: frappe derives the user type from the desk access of the roles.
		_add_missing_roles(user, SUPERADMIN_ROLES)
		_enable_superadmin_account(user)
		if reset_password_requested():
			_reset_superadmin_password(user)
			password_reset = True
	else:
		user = _create_superadmin_account(email)
		created = True

	return {
		"email": email,
		"created": created,
		"claimed": claimed,
		"password_reset": password_reset,
		"roles": [role for role in SUPERADMIN_ROLES if role in frappe.get_roles(user.name)],
	}


def _create_superadmin_account(email: str):
	"""Create the account with the seed password and the superadmin roles."""
	user = frappe.new_doc("User")
	user.update(
		{
			"email": email,
			"first_name": SUPERADMIN_FIRST_NAME,
			"last_name": SUPERADMIN_LAST_NAME,
			"full_name": f"{SUPERADMIN_FIRST_NAME} {SUPERADMIN_LAST_NAME}",
			"enabled": 1,
			"send_welcome_email": 0,
			"user_type": "System User",
			"new_password": superadmin_seed_password(),
		}
	)
	# System Manager carries desk access, which is what makes the account a System
	# User; the roles go in before the insert so frappe's own user_type check sees them.
	user.append_roles(*SUPERADMIN_ROLES)
	user.flags.ignore_permissions = True
	user.flags.ignore_password_policy = True
	user.insert(ignore_permissions=True)
	return user


def _is_seeded_account(user) -> bool:
	"""Whether the account is already the one a previous deploy seeded.

	That shape - a System User holding the superadmin roles - is what
	_create_superadmin_account produces, so an account in it is the owner's, and its
	password is left alone. Anything else at the seeded address is an account somebody
	else registered, and the deploy claims it.
	"""
	if user.user_type != "System User":
		return False
	held = set(frappe.get_roles(user.name))
	return all(role in held for role in SUPERADMIN_ROLES)


def _enable_superadmin_account(user) -> bool:
	"""Make an existing account usable as the superadmin: enabled, and a System User."""
	changed = False
	if not user.enabled:
		user.enabled = 1
		changed = True
	if user.user_type != "System User":
		user.user_type = "System User"
		changed = True
	if changed:
		user.flags.ignore_permissions = True
		user.save(ignore_permissions=True)
	return changed


def _reset_superadmin_password(user) -> None:
	"""Set the seed password on an account that already has one.

	The password goes through the User doc, so frappe hashes it and notifies the
	account; it is never written to a log or returned.
	"""
	user.new_password = superadmin_seed_password()
	user.flags.ignore_permissions = True
	user.flags.ignore_password_policy = True
	user.save(ignore_permissions=True)


def _add_missing_roles(user, roles) -> list[str]:
	"""Add the roles the account does not hold yet; returns the roles added."""
	held = set(frappe.get_roles(user.name))
	missing = [role for role in roles if role not in held]
	if missing:
		# The allowlist is the authorisation here, not the session's permissions: a
		# Website User has no write permission on their own User doc.
		user.flags.ignore_permissions = True
		user.add_roles(*missing)
	return missing
