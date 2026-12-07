"""What a learner is told and sent when a password sign-in fails."""

from datetime import timedelta

import frappe
from frappe import _
from frappe.auth import LoginManager
from frappe.utils import cint, escape_html, get_url, now_datetime

from lms.lms.branded_mail import app_name
from lms.lms.participant_import import send_password_setup_mail

HELP_COOLDOWN_SECONDS = 900
SIGN_IN_HELP_MESSAGE = _(
	"Incorrect email or password. Not set a password yet, or forgotten it? Use the sign-in link we sent"
	' you, or "Forgot password?" below to get a new one. If no mail arrives, ask your training'
	" coordinator for a sign-in link."
)


def _cache_key(user_name: str) -> str:
	return f"lms.sign_in_help:{user_name}"


def _account(login: str) -> str | None:
	"""The canonical name of the enabled User matching `login`, else None.

	The name match leans on the database collation the way the framework's own
	`User.find_by_credentials` does: on the site's MariaDB `=` ignores case, so
	an email typed in any case lands on the one account.
	"""
	return frappe.db.get_value("User", {"name": login, "enabled": 1})


def _holds_live_key(user_name: str) -> bool:
	"""Whether the account still holds a reset link that has not expired.

	frappe keeps ONE reset key per account, and generating a new one overwrites
	it — a setup link the learner already holds (one sent on WhatsApp, where
	mail does not arrive) would silently die. The same rule frappe's own
	update-password check applies: with no expiry setting a link stays live,
	otherwise it lives for the configured seconds past its generation.
	"""
	key, generated_on = frappe.db.get_value(
		"User", user_name, ["reset_password_key", "last_reset_password_key_generated_on"]
	)
	if not key:
		return False
	expiry = cint(frappe.db.get_single_value("System Settings", "reset_password_link_expiry_duration"))
	if not expiry:
		return True
	return bool(generated_on) and now_datetime() <= generated_on + timedelta(seconds=expiry)


def offer_password_setup(user_name: str) -> str:
	"""Mail `user_name` a one-click set-password link.

	Returns "sent", "recent" (a mail already went out within the cooldown),
	"held" (the account still holds an unexpired link, which must not be
	overwritten) or "failed". The cache key is written before the send, so a
	slow or broken queue cannot turn one failed sign-in into a burst of mails;
	a failed send releases the key again so the next attempt can retry.
	"""
	if _holds_live_key(user_name):
		return "held"
	key = _cache_key(user_name)
	if frappe.cache.get_value(key):
		return "recent"
	frappe.cache.set_value(key, 1, expires_in_sec=HELP_COOLDOWN_SECONDS)
	try:
		send_password_setup_mail(
			user_name=user_name,
			subject=_("Set a new password to sign in to {0}").format(app_name()),
			intro=_intro(user_name),
			copy_owner=False,
		)
	except Exception:
		frappe.log_error(title="sign-in-help-mail", message=frappe.get_traceback())
		frappe.cache.delete_key(key)
		return "failed"
	return "sent"


def _intro(user_name: str) -> str:
	"""The paragraph above the setup button; already HTML for the caller.

	The learner's own email is the only part anyone controls, so that is the
	only part escaped.
	"""
	return _(
		"We noticed a failed sign-in for your account. Set a new password with the button below,"
		" then sign in at {0}/lms with this email: {1}. If it was not you, you can ignore this"
		" mail — the link stops working once it has been used, or after a while."
	).format(get_url().rstrip("/"), escape_html(user_name))


class _ArmedLoginManager(LoginManager):
	"""The request's LoginManager with `fail` taught to help the learner.

	frappe's LoginManager declares `__slots__`, so the classic per-instance
	wrap — overwriting `login_manager.fail` — is refused outright. Swapping
	this one instance's class to a one-method subclass is the same wrap through
	the only per-instance seam the framework leaves open: it touches nothing
	beyond this request's manager, and if a later frappe stops calling
	`self.fail`, the swap never fires and the framework's own message simply
	stays.
	"""

	__slots__ = ()

	def fail(self, message, user=None):
		try:
			super().fail(message, user=user)
		except frappe.AuthenticationError:
			login = (frappe.form_dict.get("usr") or "").strip()
			account = _account(login) if login else None
			if account:
				offer_password_setup(account)
			# An account that is switched off is told so by the framework, and that
			# is the useful word: the guided text is for a password that did not match.
			if account or not (login and frappe.db.exists("User", {"name": login})):
				_show_help_message()
			# The setup link and the queued mail were written after `fail`'s own
			# commit, and frappe rolls this request back on the way out; commit
			# here so they survive it.
			frappe.db.commit()
			raise


def before_login(login_manager=None) -> None:
	"""Arm this request's LoginManager so a refused password attempt helps.

	frappe fires no hook when a password sign-in fails and its `login` command
	cannot be overridden, so the narrowest seam is this request's own manager,
	swapped to the subclass in `_ArmedLoginManager`. An attempt without both an
	email and a password is left alone — "Incomplete login details" needs no
	explanation — and an already-armed manager is not armed twice.
	"""
	if login_manager is None:
		return
	if isinstance(login_manager, _ArmedLoginManager):
		return
	usr = frappe.form_dict.get("usr")
	pwd = frappe.form_dict.get("pwd")
	if not usr or not pwd:
		return
	login_manager.__class__ = _ArmedLoginManager


def _show_help_message() -> None:
	"""Put the guided message where the learner looks: the response field and
	the message-log entry the sign-in page parses.

	The entry copies the shape `frappe.throw`'s `msgprint` writes, so the page
	handles it like any framework message. One word of its own: the page prints
	the entry in its banner, and frappe's request layer then shows every server
	message a second time — as a blocking dialog unless the message says
	otherwise. `toast` says otherwise: a refused sign-in must not cost the
	learner an extra click before they can try the link.
	"""
	frappe.local.response["message"] = SIGN_IN_HELP_MESSAGE
	entry = frappe._dict(
		message=SIGN_IN_HELP_MESSAGE,
		title=_("Sign-in"),
		indicator="red",
		toast=1,
		raise_exception=1,
		__frappe_exc_id=frappe.generate_hash(),
	)
	if frappe.message_log:
		frappe.message_log[-1] = entry
	else:
		frappe.message_log.append(entry)


def after_login_locked(email: str, retry_after: int | None = None) -> None:
	"""The vendored audit trail refused a sign-in for too many failures; a real
	account gets the same setup mail a failed password sign-in sends.

	`retry_after` is the lock's own countdown; the learner-facing cooldown stays
	the mail's own, so the two are kept independent.
	"""
	account = _account(email)
	if account:
		offer_password_setup(account)
		frappe.db.commit()
