"""ConcreteInfo branding for the mail the LMS sends.

The masthead, the footer and the reply-to live here, so that no message leaves
the site unbranded and the brand is changed in one place rather than in every
send site. `send_branded_mail` is the entry point the app's send sites use;
`branded_body` is the same branding for the places that build a `Communication`
and so cannot pick a wrapper of their own.
"""

import html
import os

import frappe
from frappe import _
from frappe.utils import get_url
from frappe.utils.html_utils import sanitize_html as _framework_sanitize_html

BRAND_NAME = "ConcreteInfo"
BRAND_COLOUR = "#e5461f"
# The standing rule: every copy of email this system sends out also lands in
# the owner's inbox, deduplicated against the recipients so a mail to the
# owner never arrives twice.
BCC_COPY_TO = "amit@concreteinfo.in"
# The envelope identity the SMTP relay owns (Hostinger mailbox, ci-app-mail):
# a From of the support email is refused as "not owned by user", so the
# mailbox is the default sender and the support email stays the reply-to.
MAIL_FROM = "noreply@concreteinfo.co.in"
BRAND_GREY = "#6b7280"

DEFAULT_SUPPORT_EMAIL = "amit@concreteinfo.in"
DEFAULT_PHONE = "+91 99309 54848"

# The wrapper every mail the app sends goes through.
WRAPPER = "templates/emails/ci_branded.html"

# The wrapper for a body that is already a complete branded document: it goes
# out as it is, with no second masthead and no second footer around it.
PREBUILT_WRAPPER = "templates/emails/ci_prebuilt.html"

# The wordmark is published into the site's public files under a fixed name, so
# that the mail templates and the `default_mail_footer` hook can both point at
# one path. Frappe turns `<img embed="PATH">` into a `cid:` reference and
# attaches the file itself, and PATH has to be one the framework can read off
# disk: `files/...`, `private/files/...` or `assets/...`.
WORDMARK_FILE = "concreteinfo-wordmark.png"
WORDMARK_PATH = f"files/{WORDMARK_FILE}"

# The wordmark the app ships, used when the site has no banner image of its own.
APP_WORDMARK = ("public", "homepage", "assets", "logo.png")

FONT_STACK = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"


def branding() -> dict:
	"""The brand facts every mail needs.

	`site_url` is absolute, so a link built from it works in a mail client,
	where a relative path does not.
	"""
	return {
		"app_name": app_name(),
		"brand_colour": BRAND_COLOUR,
		"brand_name": BRAND_NAME,
		"logo_path": WORDMARK_PATH,
		"phone": DEFAULT_PHONE,
		"site_url": get_url().rstrip("/"),
		"support_email": support_email(),
		"tagline": tagline(),
	}


def app_name() -> str:
	"""The site's own name. `Website Settings` is where Frappe keeps it."""
	return frappe.db.get_single_value("Website Settings", "app_name") or f"{BRAND_NAME} LMS"


def support_email() -> str:
	"""Where a learner should reply: the site's own contact address if it has one."""
	return frappe.db.get_single_value("LMS Settings", "contact_us_email") or DEFAULT_SUPPORT_EMAIL


def tagline() -> str:
	return _("ConcreteInfo — technical training in concrete technology, QA/QC and site practice")


def publish_wordmark() -> str:
	"""Publish the wordmark into the site's public files and return its path.

	The site's banner image is the wordmark; when the site has none, the copy
	the app ships is used. Publishing it under a fixed name means the mail
	templates and the `default_mail_footer` hook can point at one path, and
	that `embed=` can find it on disk.
	"""
	target = os.path.join(frappe.get_site_path("public", "files"), WORDMARK_FILE)
	if os.path.exists(target):
		return WORDMARK_PATH

	content = wordmark_bytes()
	if not content:
		return WORDMARK_PATH

	temporary = None
	try:
		os.makedirs(os.path.dirname(target), exist_ok=True)
		# Write beside the target and rename it into place: a mail that is being
		# sent at this very moment must not be able to read a half-written image.
		temporary = f"{target}.{os.getpid()}.tmp"
		with open(temporary, "wb") as handle:
			handle.write(content)
		os.replace(temporary, target)
	except OSError:
		frappe.log_error(title="Could not publish the ConcreteInfo wordmark for email")
		if temporary:
			try:
				os.remove(temporary)
			except OSError:
				pass
	return WORDMARK_PATH


def wordmark_bytes() -> bytes | None:
	"""The wordmark's bytes: the site's banner image, else the copy the app ships."""
	published = os.path.join(frappe.get_site_path("public", "files"), WORDMARK_FILE)
	if os.path.exists(published):
		return _read(published)

	banner = frappe.db.get_single_value("Website Settings", "banner_image")
	if banner:
		content = _file_content(banner)
		if content:
			return content

	app_copy = frappe.get_app_path("lms", *APP_WORDMARK)
	if os.path.exists(app_copy):
		return _read(app_copy)

	return None


def _read(path: str) -> bytes | None:
	try:
		with open(path, "rb") as handle:
			return handle.read()
	except OSError:
		return None


def _file_content(file_url: str) -> bytes | None:
	"""The bytes behind a `File`'s url, when the site has that file."""
	row = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not row:
		return None
	try:
		return frappe.get_doc("File", row).get_content()
	except (frappe.DoesNotExistError, OSError):
		# A banner image that cannot be read is not a reason to stop a mail:
		# the copy the app ships is the fallback.
		return None


def wordmark_html(height: int = 26) -> str:
	"""The wordmark as an inline image the mail client can show without a download."""
	return (
		f'<div style="margin: 0 0 10px 0;">'
		f'<img embed="{WORDMARK_PATH}" alt="{BRAND_NAME}" height="{height}" '
		f'style="display: block; border: 0; height: {height}px; width: auto;" /></div>'
	)


def divider_html() -> str:
	return (
		'<div style="border-top: 1px solid #e5e7eb; margin: 12px 0; '
		'font-size: 0; line-height: 0;">&nbsp;</div>'
	)


def branded_footer_lines() -> list[str]:
	"""The footer every ConcreteInfo mail carries.

	The same lines as the `default_mail_footer` hook in `lms/hooks.py`, plus
	the site's own link, which a static hook value cannot know.
	"""
	brand = branding()
	return [
		wordmark_html(),
		divider_html(),
		f'<div style="color: {BRAND_GREY};">{brand["tagline"]}</div>',
		f'<div style="color: {BRAND_GREY};">'
		f'<a href="mailto:{brand["support_email"]}" style="color: {BRAND_COLOUR};">'
		f"{brand['support_email']}</a> &nbsp;&middot;&nbsp; {brand['phone']}</div>",
		f'<div style="margin: 4px 0;"><a href="{brand["site_url"]}" '
		f'style="color: {BRAND_COLOUR}; text-decoration: none;">{brand["site_url"]}</a></div>',
	]


def branded_body(content: str, *, is_html: bool = False) -> str:
	"""A complete branded mail, for the places that cannot choose a wrapper.

	`Communication`'s own mailer always uses Frappe's standard wrapper, so the
	masthead and the footer have to be part of the message itself.

	`content` is untrusted - it is written by a learner, an instructor or an
	applicant - so it is escaped by default. A caller that means rich text says
	so with `is_html=True`, and the markup is then reduced to an allowlist
	before it is embedded: a mail body must not be able to carry script, an
	iframe, or a link that pretends to be ours.
	"""
	brand = branding()
	publish_wordmark()
	footer = "".join(branded_footer_lines())
	body = _framework_sanitize_html(content) if is_html else html.escape(content)
	title = html.escape(brand["app_name"])
	site_url = html.escape(brand["site_url"], quote=True)

	return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width" />
<title>{title}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f5f5f5;">
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="100%" style="background-color: #f5f5f5;">
<tr>
<td align="center" style="padding: 24px 12px;">
<table role="presentation" cellpadding="0" cellspacing="0" border="0" width="600" style="width: 600px; max-width: 600px; background-color: #ffffff;">
<tr>
<td style="padding: 20px 28px; border-bottom: 3px solid {BRAND_COLOUR};">
<a href="{site_url}" style="text-decoration: none;">
<img embed="{WORDMARK_PATH}" alt="{BRAND_NAME}" height="30" style="display: block; border: 0; height: 30px; width: auto;" />
</a>
</td>
</tr>
<tr>
<td style="padding: 24px 28px; font-family: {FONT_STACK}; font-size: 15px; line-height: 1.6; color: #1f2937;">
{body}
</td>
</tr>
<tr>
<td style="padding: 20px 28px 28px 28px; border-top: 1px solid #e5e7eb; font-family: {FONT_STACK}; font-size: 12px; line-height: 1.5; color: {BRAND_GREY};">
{footer}
</td>
</tr>
</table>
</td>
</tr>
</table>
</body>
</html>"""


def sanitize_html(value: str) -> str:
	"""Reduce untrusted markup to an allowlist.

	Used before a rich-text field is put into a mail body, and registered as the
	`sanitize_html` Jinja filter (see the `jinja` hook in `lms/hooks.py`), so a
	Notification template can do the same. Frappe takes the filter's *name* from
	the function it points at, so the two have to agree.
	"""
	return _framework_sanitize_html(value) if isinstance(value, str) else value


def send_branded_mail(
	recipients=None,
	sender="",
	subject="",
	message=None,
	content=None,
	template=None,
	email_template=None,
	args=None,
	reply_to=None,
	wrapper=WRAPPER,
	*,
	copy_owner: bool = True,
	**kwargs,
):
	"""Send one email with the ConcreteInfo masthead, the branded footer and a
	sensible reply-to.

	Everything the app sends goes through here. `template` names a Jinja
	template from `templates/emails`, rendered with the brand in scope;
	`email_template` names an `Email Template` document, whose body is the
	message. `content` that is already a complete branded document (see
	`branded_body`) goes out through `PREBUILT_WRAPPER`, so it is not wrapped
	a second time. Every other argument is `frappe.sendmail`'s and is passed on
	unchanged.

	`copy_owner=False` drops the owner's standing copy (see `BCC_COPY_TO`):
	mails that carry a password-setup or sign-in link pass it, because the
	owner's copy would hold a live credential.
	"""
	brand = branding()
	publish_wordmark()
	context = {**(args or {}), **brand}

	if email_template:
		from frappe.email.doctype.email_template.email_template import get_email_template

		rendered = get_email_template(email_template, context)
		subject = rendered.get("subject") or subject
		content = rendered.get("message") or content
	elif template:
		content = frappe.render_template(f"templates/emails/{template}.html", context)

	# The green title bar is Frappe's, not ours, and a caller cannot ask for
	# one: every mail carries the ConcreteInfo masthead instead.
	kwargs.pop("header", None)

	# The standing BCC rule (see BCC_COPY_TO): the owner rides along as one
	# more queue recipient. Frappe builds every queue recipient their own
	# personalized copy addressed only to themselves, so the owner's copy
	# never exposes them to the other recipients - a true bcc without the
	# dead Bcc header. A caller sending a live credential link switches the
	# copy off with copy_owner=False. An empty BCC_COPY_TO sends no owner copy
	# at all: that is how a test, or a site, opts out of the standing copy.
	recipients = recipients or []
	if isinstance(recipients, str):
		recipients = [recipients]
	if copy_owner and BCC_COPY_TO and BCC_COPY_TO.lower() not in {r.lower() for r in recipients}:
		recipients = [*recipients, BCC_COPY_TO]

	return frappe.sendmail(
		recipients=recipients,
		sender=sender or MAIL_FROM,
		subject=subject,
		message=message,
		content=content,
		# The args the template was rendered with, passed on so that a caller
		# (or a test) can still see them on the call.
		args=args,
		reply_to=reply_to or brand["support_email"],
		wrapper=wrapper,
		header=None,
		**kwargs,
	)
