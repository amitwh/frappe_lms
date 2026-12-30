import frappe

from . import __version__ as app_version

app_name = "frappe_lms"
app_title = "ConcreteInfo LMS"
app_publisher = "ConcreteInfo"
app_description = "ConcreteInfo's learning management system for technical training"
app_icon_url = "/assets/lms/homepage/assets/round-icon-192.png"
app_icon_title = "ConcreteInfo LMS"
app_icon_route = "/lms"
app_color = "grey"
app_email = "amit@concreteinfo.in"
app_license = "AGPL"
required_apps = ["frappe/payments"]

# Frappe gives new users a random ID. The tests still use a user's email as their ID, so new
# test users keep it; see frappe/frappe#47933.
email_as_user_id_in_tests = True


def get_lms_path():
	"""Bench-wide: read once at import. Set lms_path in common_site_config.json."""
	path = "lms"
	if frappe.conf and frappe.conf.get("lms_path"):
		path = frappe.conf.get("lms_path")
	return path.strip("/")


# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/lms/css/lms.css"
# app_include_js = "/assets/lms/js/lms.js"

# include js, css files in header of web template
# web_include_css = "/assets/lms/css/lms.css"
web_include_js = []

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "lms/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# Where the site root sends a visitor.
#
# The site root is the marketing page: a static page rendered by the server at
# /landing (lms/www/landing.html), outside the SPA's base path. A visitor who
# is not signed in gets it. A signed-in user wants their dashboard instead,
# and the site root is the one address they are likely to bookmark.
#
# frappe hands this the session user, so the two cases can be told apart. The
# plain website_user_home_page hook cannot do the job: frappe applies it to
# every visitor, a guest included (frappe/website/utils.py get_home_page
# reads it before Website Settings.home_page, and skips it only for a signed-in
# user who already has a home page from a role or from Portal Settings). A
# hook there would send the guest to the SPA as well, and the marketing page
# would never reach the front door.
#
# Returning None for a guest falls through to Website Settings.home_page,
# which the deploy points at the marketing page.
#
# The hook value is the path of the function, not the function itself: frappe
# reads the hooks module's namespace, so a name defined here IS the hook's
# value, and frappe resolves it with frappe.get_attr.
get_website_user_home_page = "lms.hooks.site_root_for_user"


def site_root_for_user(user):
	"""The site root for a signed-in user: their dashboard, under the SPA's path."""
	if user == "Guest":
		return None
	return f"/{get_lms_path()}/home"


# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Installation
# ------------

# before_install = "lms.install.before_install"
after_install = [
	"lms.install.after_install",
	"lms.lms.gateway.ensure_gateway_client_if_enabled",
]
after_sync = "lms.install.after_sync"
before_uninstall = "lms.install.before_uninstall"
# On Frappe Cloud, the owner's first login finishes the desk wizard from the region saved at
# sign-up, so they land in Learning's own setup page instead.
setup_wizard_auto_complete = True
# Runs after every setup, including one finished at login on Frappe Cloud, without forcing
# the desk wizard the way setup_wizard_complete would.
setup_wizard_success = "lms.demo.demo_data.create_demo_data"

# Who may invite through the framework's User Invitation, and the roles they can give.
_invitable_roles = [
	"Moderator",
	"Course Creator",
	"Batch Evaluator",
	"LMS Student",
	"LMS Organisation Admin",
	"LMS Organisation Supervisor",
]
user_invitation = {
	"allowed_roles": {"System Manager": _invitable_roles, "Moderator": _invitable_roles},
}
after_migrate = [
	"lms.lms.doctype.lms_payment.lms_payment.add_unique_payment_id_constraint",
	"lms.lms.ai.setup.ensure_learner_access",
	# Agent prompts and tool lists live in code; a deploy must roll them out without an admin action.
	"lms.lms.ai.setup.refresh_agents",
	# Also on migrate, not only after_sync. Both seeders are create-if-absent, and
	# running the sidebar one on fresh installs alone means a fourteenth built-in
	# added to `standard_sidebar_items` later never reaches a site that has
	# already run the v2_0 patch -- which is what its own docstring promises.
	"lms.lms.sidebar.seed_sidebar_items",
	"lms.lms.docperm_shadow.warn_about_shadowed_permlevels",
	# The app's roles have no desk access, and Frappe creates a Role named in a
	# DocType's permissions with desk access on. `after_sync` - the only place
	# the roles used to be put right - runs on install, not on migrate, so a site
	# that took a new doctype through a migrate kept the desk access on.
	"lms.install.create_lms_roles",
	# The mail templates and the `default_mail_footer` hook both point at the wordmark
	# in the site's public files. Publishing it here means it is there before the
	# first mail goes out - the framework's own mails carry the footer too, and
	# they do not go through the app's send sites.
	"lms.lms.branded_mail.publish_wordmark",
	# Also on migrate, and only where the site has opted in by setting `mcp_gateway_url`:
	# a site that already has Learning gets the client from an update there, and a changed
	# `mcp_gateway_url` is picked up. It returns early when the client is current.
	"lms.lms.gateway.ensure_gateway_client_if_enabled",
]

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "lms.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

permission_query_conditions = {
	"LMS Course": "lms.lms.permissions.course_query_conditions",
	"Course Chapter": "lms.lms.permissions.chapter_query_conditions",
	"LMS Course Progress": "lms.lms.permissions.course_record_query_conditions",
	"LMS Video Watch Duration": "lms.lms.permissions.course_record_query_conditions",
	"LMS Course Review": "lms.lms.permissions.course_record_query_conditions",
	"LMS Enrollment": "lms.lms.permissions.enrollment_query_conditions",
	"LMS Lesson Note": "lms.lms.permissions.lesson_note_query_conditions",
	"LMS Coupon": "lms.lms.permissions.coupon_query_conditions",
	"LMS Certificate": "lms.lms.doctype.lms_certificate.lms_certificate.get_permission_query_conditions",
	"LMS Live Class": "lms.lms.doctype.lms_live_class.lms_live_class.get_permission_query_conditions",
	"LMS Live Class Participant": "lms.lms.doctype.lms_live_class_participant.lms_live_class_participant.get_permission_query_conditions",
	"LMS Batch": "lms.lms.doctype.lms_batch.lms_batch.get_permission_query_conditions",
	"LMS Program": "lms.lms.doctype.lms_program.lms_program.get_permission_query_conditions",
	"Course Lesson": "lms.lms.doctype.course_lesson.course_lesson.get_permission_query_conditions",
	"LMS Certificate Evaluation": "lms.lms.doctype.lms_certificate_evaluation.lms_certificate_evaluation.get_permission_query_conditions",
	"LMS Batch Enrollment": "lms.lms.doctype.lms_batch_enrollment.lms_batch_enrollment.get_permission_query_conditions",
	"LMS Batch Feedback": "lms.lms.doctype.lms_batch_feedback.lms_batch_feedback.get_permission_query_conditions",
	"LMS Quiz": "lms.lms.permissions.quiz_query_conditions",
	"LMS Assignment": "lms.lms.permissions.assignment_query_conditions",
	"LMS Programming Exercise": "lms.lms.permissions.programming_exercise_query_conditions",
	"LMS Quiz Submission": "lms.lms.permissions.quiz_submission_query_conditions",
	"LMS Assignment Submission": "lms.lms.permissions.assignment_submission_query_conditions",
	"LMS Programming Exercise Submission": "lms.lms.permissions.programming_exercise_submission_query_conditions",
	"LMS Lesson Question": "lms.lms.permissions.lesson_question_query_conditions",
	"LMS Lesson Answer": "lms.lms.permissions.lesson_answer_query_conditions",
	"LMS Media Asset": "lms.lms.permissions.asset_query_conditions",
	"LMS Document Asset": "lms.lms.permissions.asset_query_conditions",
	"LMS Organisation": "lms.lms.permissions.organisation_query_conditions",
	"LMS Organisation Member": "lms.lms.permissions.organisation_member_query_conditions",
	"LMS Nudge": "lms.lms.permissions.nudge_query_conditions",
	"LMS WhatsApp Message": "lms.lms.permissions.whatsapp_message_query_conditions",
}

has_permission = {
	"LMS Course": "lms.lms.permissions.course_has_permission",
	"Course Chapter": "lms.lms.permissions.chapter_has_permission",
	"LMS Course Progress": "lms.lms.permissions.course_record_has_permission",
	"LMS Video Watch Duration": "lms.lms.permissions.course_record_has_permission",
	"LMS Course Review": "lms.lms.permissions.course_record_has_permission",
	"LMS Enrollment": "lms.lms.permissions.enrollment_has_permission",
	"LMS Lesson Note": "lms.lms.permissions.lesson_note_has_permission",
	"LMS Coupon": "lms.lms.permissions.coupon_has_permission",
	"LMS Live Class": "lms.lms.doctype.lms_live_class.lms_live_class.has_permission",
	"LMS Live Class Participant": "lms.lms.doctype.lms_live_class_participant.lms_live_class_participant.has_permission",
	"LMS Batch": "lms.lms.doctype.lms_batch.lms_batch.has_permission",
	"LMS Program": "lms.lms.doctype.lms_program.lms_program.has_permission",
	"LMS Certificate": "lms.lms.doctype.lms_certificate.lms_certificate.has_permission",
	"Course Lesson": "lms.lms.doctype.course_lesson.course_lesson.has_permission",
	"LMS Certificate Evaluation": "lms.lms.doctype.lms_certificate_evaluation.lms_certificate_evaluation.has_permission",
	"LMS Batch Enrollment": "lms.lms.doctype.lms_batch_enrollment.lms_batch_enrollment.has_permission",
	"LMS Batch Feedback": "lms.lms.doctype.lms_batch_feedback.lms_batch_feedback.has_permission",
	"File": "lms.lms.permissions.file_has_permission",
	"LMS Quiz": "lms.lms.permissions.assessment_has_permission",
	"LMS Assignment": "lms.lms.permissions.assessment_has_permission",
	"LMS Programming Exercise": "lms.lms.permissions.assessment_has_permission",
	"LMS Question": "lms.lms.permissions.has_authored_content_permission",
	"LMS Quiz Submission": "lms.lms.permissions.assessment_submission_has_permission",
	"LMS Assignment Submission": "lms.lms.permissions.assessment_submission_has_permission",
	"LMS Programming Exercise Submission": "lms.lms.permissions.assessment_submission_has_permission",
	"LMS Lesson Question": "lms.lms.permissions.lesson_qa_has_permission",
	"LMS Lesson Answer": "lms.lms.permissions.lesson_qa_has_permission",
	"LMS Media Asset": "lms.lms.permissions.asset_has_permission",
	"LMS Document Asset": "lms.lms.permissions.asset_has_permission",
	"LMS Organisation": "lms.lms.permissions.organisation_has_permission",
	"LMS Organisation Member": "lms.lms.permissions.organisation_member_has_permission",
	"LMS Nudge": "lms.lms.permissions.nudge_has_permission",
	"LMS WhatsApp Message": "lms.lms.permissions.whatsapp_message_has_permission",
}

# DocType Class
# ---------------
# Override standard doctype classes

override_doctype_class = {
	"Web Template": "lms.overrides.web_template.CustomWebTemplate",
}

# Document Events
# ---------------
# Hook on document methods and events

CHILD_ROW_MOVE_GATE = "lms.lms.permissions.refuse_moving_child_rows_out_of_content_the_user_cannot_write"

doc_events = {
	"*": {
		"on_change": [
			"lms.lms.doctype.lms_badge.lms_badge.process_badges",
			"lms.lms.flow.publish_flow_change",
		],
		"on_trash": "lms.lms.flow.publish_flow_change",
	},
	"Discussion Reply": {
		"after_insert": "lms.lms.utils.handle_notifications",
		"validate": "lms.lms.utils.validate_discussion_reply",
	},
	"Discussion Topic": {"validate": "lms.lms.utils.validate_discussion_topic"},
	"Notification Log": {
		"on_change": "lms.lms.utils.publish_notifications",
		"after_insert": "lms.lms.push.on_notification",
	},
	# One rule, two entry points: a child row whose stored parent is not the one it is
	# being saved under answers to the parent it is leaving.
	#
	# On the child, because has_child_permission is only ever shown the parent named on
	# the row being saved, so a row moved out of somebody else's quiz is checked against
	# the destination alone. A has_permission entry for a child would never be called --
	# frappe.has_permission returns has_child_permission for an istable doctype before
	# any controller hook for the child is reached.
	#
	# On the parent, because doc_events on a child do NOT fire when its parent saves its
	# own children, and Document.update_child_table db_updates every submitted row by
	# name with no ownership check. A save of the thief's own quiz naming a foreign row
	# is checked for `write` on the destination only, and reaches the child gate never.
	"LMS Quiz": {"validate": CHILD_ROW_MOVE_GATE, "after_insert": "lms.lms.telemetry.quiz_created"},
	"LMS Programming Exercise": {"validate": CHILD_ROW_MOVE_GATE},
	"LMS Assignment": {
		"validate": CHILD_ROW_MOVE_GATE,
		"after_insert": "lms.lms.telemetry.assignment_created",
	},
	"LMS Question": {"validate": CHILD_ROW_MOVE_GATE},
	"LMS Quiz Question": {"validate": CHILD_ROW_MOVE_GATE},
	"LMS Test Case": {"validate": CHILD_ROW_MOVE_GATE},
	"LMS Content Author": {"validate": CHILD_ROW_MOVE_GATE},
	# LMS Program carries `authors` too -- composed into its own has_permission hook
	# rather than registered on the shared gate -- so the same two doors reach its
	# child tables.
	"LMS Program": {"validate": CHILD_ROW_MOVE_GATE},
	"LMS Program Course": {"validate": CHILD_ROW_MOVE_GATE},
	"LMS Program Member": {"validate": CHILD_ROW_MOVE_GATE},
	"User": {
		"validate": "lms.lms.user.validate_username_duplicates",
		"before_insert": "lms.lms.user.add_lms_student_role",
		"on_update": "lms.lms.user.update_copied_names",
	},
	# Product events for Pulse: one per step a site takes (see lms.lms.telemetry).
	"LMS Course": {"on_update": "lms.lms.telemetry.course_saved"},
	"Course Chapter": {"after_insert": "lms.lms.telemetry.chapter_created"},
	# A course built with AI from another course reads each lesson edit, so Lumi never teaches a stale copy.
	"Course Lesson": {
		"after_insert": "lms.lms.telemetry.lesson_created",
		"on_update": "lms.lms.ai.course_material.lesson_changed",
		"on_trash": "lms.lms.ai.course_material.lesson_changed",
	},
	"LMS Batch": {"on_update": "lms.lms.telemetry.batch_saved"},
	"LMS Live Class": {"after_insert": "lms.lms.telemetry.live_class_created"},
	# An AI course's score and pass date follow the learner's progress and quiz results.
	"LMS Enrollment": {
		"after_insert": "lms.lms.telemetry.enrolled_in_course",
		"on_update": "lms.lms.ai.course_learning.learner_activity",
	},
	"LMS Quiz Submission": {
		"after_insert": [
			"lms.lms.ai.course_learning.learner_activity",
			"lms.lms.points.on_quiz_submission_insert",
		]
	},
	"LMS Batch Enrollment": {"after_insert": "lms.lms.telemetry.enrolled_in_batch"},
	"LMS Certificate": {
		"after_insert": [
			"lms.lms.telemetry.certificate_issued",
			"lms.lms.points.on_certificate_insert",
		]
	},
	"LMS Settings": {"on_update": "lms.lms.telemetry.payment_gateway_saved"},
	# Points ledger (lms.lms.points): one entry per event that can earn.
	# award() no-ops until an operator saves the LMS Point Rule single, so
	# this wiring is inert on sites that never configure points.
	"LMS Course Progress": {"after_insert": "lms.lms.points.on_course_progress_insert"},
	"LMS Assignment Submission": {"on_update": "lms.lms.points.on_assignment_submission_update"},
}

# Doctypes whose rows must never block the delete of a document they reference.
# The points ledger (LMS Point Event) is append-only: an award for a quiz first
# pass, an assignment or a course completion PERSISTS after that quiz,
# assignment or course is deleted, instead of raising LinkExistsError against
# it. This is frappe's hook form of the controllers' owned-doctypes pattern
# (COURSE_OWNED_DOCTYPES in lms_course.py): the framework reads this list in
# get_linked_docs (frappe/model/delete_doc.py) for both Link and Dynamic Link
# fields, which a controller attribute cannot reach.
ignore_links_on_delete = [
	"LMS Point Event",
	# Records of what someone was trained on and signed for outlive the course,
	# and neither they nor a queue or a survey answer may block its deletion.
	"LMS Course Version",
	"LMS Skill Signoff",
	"LMS Survey Response",
	"LMS Batch Waitlist",
]

# Scheduled Tasks
# ---------------
scheduler_events = {
	"all": [
		"lms.lms.doctype.lms_live_class.lms_live_class.retry_pending_invites",
	],
	"hourly": [
		"lms.lms.doctype.lms_certificate_request.lms_certificate_request.schedule_evals",
		"lms.lms.doctype.lms_course.lms_course.update_course_statistics",
		"lms.lms.doctype.lms_certificate_request.lms_certificate_request.mark_eval_as_completed",
		"lms.lms.doctype.lms_live_class.lms_live_class.update_attendance",
		"lms.lms.day1_email.send_day1_email",
		"lms.lms.waitlist.offer_free_seats",
	],
	"daily": [
		"lms.lms.ai.about_learner.forget_expired",
		"lms.job.doctype.job_opportunity.job_opportunity.update_job_openings",
		"lms.lms.doctype.lms_payment.lms_payment.send_payment_reminder",
		"lms.lms.doctype.lms_batch.lms_batch.send_batch_start_reminder",
		"lms.lms.doctype.lms_live_class.lms_live_class.send_live_class_reminder",
		"lms.lms.doctype.lms_course.lms_course.send_notification_for_published_courses",
		"lms.lms.doctype.course_lesson.course_lesson.rename_settled_untitled_lessons",
		"lms.lms.doctype.course_evaluator.course_evaluator.clear_expired_time_off",
		"lms.lms.api_documents.documents_cache_sweep",
	],
	# The scheduler follows the system clock, which on this estate is
	# Asia/Kolkata, so both entries below are IST.
	"cron": {
		"0 10 * * *": [
			"lms.lms.nudges.send_nudges",
		],
		"30 9 * * 1": [
			"lms.lms.nudges.send_weekly_digest",
		],
		# Session reminders are due at each course's own two times, so the
		# dispatcher checks every minute; the flush sends what is queued.
		"* * * * *": [
			"lms.lms.whatsapp.queue_session_reminders",
			"lms.lms.whatsapp.flush_outbox",
		],
	},
}

# Testing
# -------

# before_tests = "lms.install.before_tests"

# Overriding Methods
# ------------------------------
#
override_whitelisted_methods = {
	# Finishes Google Calendar sign-in started from an evaluator's Slots tab.
	"frappe.integrations.doctype.google_calendar.google_calendar.google_callback": "lms.lms.api.google_calendar_callback",
	# The framework's setup password step saves through this, which also asks on Frappe Cloud v2
	# and sites with email login links; drop it once the framework's own check does.
	"frappe.core.doctype.user.user.set_first_password": "lms.lms.onboarding.set_first_password",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "lms.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Add all simple route rules here
website_route_rules = [
	{"from_route": f"/{get_lms_path()}/<path:app_path>", "to_route": "_lms"},
	{"from_route": f"/{get_lms_path()}", "to_route": "_lms"},
	{
		"from_route": "/courses/<course_name>/<certificate_id>",
		"to_route": "certificate",
	},
]

website_redirects = [
	{"source": "/update-profile", "target": "/edit-profile"},
	{"source": "/courses", "target": f"/{get_lms_path()}/courses"},
	{
		"source": r"^/courses/.*$",
		"target": f"/{get_lms_path()}/courses",
	},
	{"source": "/batches", "target": f"/{get_lms_path()}/batches"},
	{
		"source": r"/batches/(.*)",
		"target": f"/{get_lms_path()}/batches",
		"match_with_query_string": True,
	},
	{"source": "/job-openings", "target": f"/{get_lms_path()}/job-openings"},
	{
		"source": r"/job-openings/(.*)",
		"target": f"/{get_lms_path()}/job-openings",
		"match_with_query_string": True,
	},
	{"source": "/statistics", "target": f"/{get_lms_path()}/statistics"},
	{"source": "_lms", "target": f"/{get_lms_path()}"},
]

update_website_context = [
	"lms.widgets.update_website_context",
]

jinja = {
	"methods": [
		"lms.lms.utils.get_lesson_count",
		"lms.lms.utils.get_instructors",
		"lms.lms.utils.get_lesson_index",
		"lms.lms.utils.get_lesson_url",
		"lms.lms.utils.get_lms_route",
		"lms.lms.utils.is_instructor",
		"lms.lms.utils.get_palette",
	],
	# A Notification template puts a document's fields into a mail body, and Frappe's
	# Jinja does not escape them. The `sanitize_html` filter is for the rich-text
	# field: it reduces the markup to an allowlist. Plain-text fields use Jinja's
	# own `| e`.
	"filters": ["lms.lms.branded_mail.sanitize_html"],
}

extend_bootinfo = [
	"lms.lms.utils.extend_bootinfo",
]
## Specify the additional tabs to be included in the user profile page.
## Each entry must be a subclass of lms.lms.plugins.ProfileTab
# profile_tabs = []

## Specify the extension to be used to control what scripts and stylesheets
## to be included in lesson pages. The specified value must be be a
## subclass of lms.plugins.PageExtension
# lms_lesson_page_extension = None

has_website_permission = {
	"LMS Certificate Evaluation": "lms.lms.doctype.lms_certificate_evaluation.lms_certificate_evaluation.has_website_permission",
	"LMS Certificate": "lms.lms.doctype.lms_certificate.lms_certificate.has_website_permission",
}

## Markdown Macros for Lessons
lms_markdown_macro_renderers = {
	"YouTubeVideo": "lms.plugins.youtube_video_renderer",
	"Video": "lms.plugins.video_renderer",
	"Embed": "lms.plugins.embed_renderer",
	"Audio": "lms.plugins.audio_renderer",
	"PDF": "lms.plugins.pdf_renderer",
}

page_renderer = [
	"lms.page_renderers.SCORMRenderer",
	"lms.page_renderers.ServiceWorkerRenderer",
]

# set this to "/" to have profiles on the top-level
profile_url_prefix = "/users/"

signup_form_template = "lms.plugins.show_custom_signup"

on_login = "lms.lms.user.on_login"

# A failed password sign-in arms a guided message and a one-time setup mail:
# before_login wraps the request's own LoginManager.fail for that purpose.
before_login = "lms.lms.sign_in.before_login"
# Called by the vendored audit trail when it refuses a sign-in for too many failures.
after_login_locked = ["lms.lms.sign_in.after_login_locked"]

get_site_info = "lms.activation.get_site_info"

add_to_apps_screen = [
	{
		"name": "lms",
		"logo": "/assets/lms/frontend/learning.svg",
		"title": "Learning",
		"route": f"/{get_lms_path()}",
		"has_permission": "lms.lms.api.check_app_permission",
	}
]

sqlite_search = ["lms.sqlite.LearningSearch"]
auth_hooks = ["lms.auth.authenticate"]
require_type_annotated_api_methods = True

# === Raven membership provider ===
# Hook contract + admin setup: ../raven-membership-provider.md
# TODO: that page is an interim capture. Publish it at docs.frappe.io/learning
# (specs/extensibility.md: "A hook isn't shipped until the docs exist") and delete it.
# LMS contributes its rule types + evaluator to the standalone `raven_integration`
# app via the `raven_membership_providers` hook. See lms/raven_provider.py.
raven_membership_providers = ["lms.raven_provider.get_provider"]

# Settings > Integrations > Raven sits inside the Settings modal, which is open to
# any Moderator, so the endpoints behind it have to be too. raven_integration gates
# on System Manager plus whatever this hook names, and grants the named roles the
# permissions its own doctypes need on install/migrate.
raven_integration_manager_roles = ["Moderator"]

# The branded footer for every mail the framework sends on the site's behalf: the
# Notification doctypes, and anything else Frappe mails for the site. It has to be
# a literal list of HTML strings, because `frappe.get_hooks` hands the value to the
# footer template as it is. The site's own link is added by `lms.lms.branded_mail`,
# which knows the site's domain; a static value cannot.
default_mail_footer = [
	'<div style="margin: 0 0 10px 0;"><img embed="files/concreteinfo-wordmark.png" alt="ConcreteInfo" height="26" style="display: block; border: 0; height: 26px; width: auto;" /></div>',
	'<div style="border-top: 1px solid #e5e7eb; margin: 12px 0; font-size: 0; line-height: 0;">&nbsp;</div>',
	'<div style="color: #6b7280;">ConcreteInfo — technical training in concrete technology, QA/QC and site practice</div>',
	'<div style="color: #6b7280;"><a href="mailto:amit@concreteinfo.in" style="color: #e5461f;">amit@concreteinfo.in</a> &nbsp;&middot;&nbsp; +91 99309 54848</div>',
]

# The sidebar's built-in rows, and their default order — which reproduces what
# getSidebarItems() renders today, exactly. An app that wants a fourteenth adds
# it here; the row says where it sits and whether it shows, and the JavaScript
# entry of the same name1 says what it is.
standard_sidebar_items = [
	{"name1": "home", "is_standard": 1, "item_type": "Built-in"},
	# The fork's public landing page, offered to a guest only - the entry
	# itself hides for signed-in users.
	{"name1": "landing", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "search", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "notifications", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "courses", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "programs", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "batches", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "certifications", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "jobs", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "statistics", "is_standard": 1, "item_type": "Built-in"},
	# The fork's engagement board and staff overview: rows in the model so
	# Settings > Sidebar can hide or reorder them like any built-in.
	{"name1": "leaderboard", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "analytics", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "audit", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "contact_us", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "quizzes", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "assignments", "is_standard": 1, "item_type": "Built-in"},
	{"name1": "programming_exercises", "is_standard": 1, "item_type": "Built-in"},
]

# Kept when the site cache is cleared, as renaming a course does: a learner's place in a lesson
# or role-play, material being read, what Flow drafted or found, and where a renamed course went.
persistent_cache_keys = [
	"lms:*",
	"lms_reading_*",
	"lms_course_reading:*",
	"lms_course_outcome:*",
	"lms_check_rewritten:*",
	"lms_course_found_material:*",
]
