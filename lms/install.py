import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import add_permission, update_permission_property
from frappe.search.sqlite_search import build_index_in_background

from lms.lms.api import give_discussions_permission
from lms.lms.enrollment_constraints import ensure_enrollment_unique_constraints
from lms.lms.superadmin import seed_superadmin_account

LEGACY_USER_FIELDS = ["profile_complete"]


def after_install():
	create_default_records()
	create_user_custom_fields()
	create_batch_source()
	give_discussions_permission()
	give_user_list_permission()
	give_event_permission()
	ensure_batch_enrollment_index()
	ensure_enrollment_unique_constraints()
	ensure_course_progress_unique_constraint()
	build_search_index()
	# The LMS roles come before the seed: it creates a User, and the User
	# before_insert hook appends the LMS Student role - a Role that only after_sync
	# creates, and after_sync runs after this.
	create_lms_roles()
	seed_superadmin_account()


def build_search_index():
	"""Queue the first search index build. Frappe builds it on migrate and every three hours,
	and an install is neither, so a new site would wait up to three hours for search."""
	build_index_in_background()


def ensure_batch_enrollment_index():
	"""Add the composite (batch, member) index on fresh installs, which skip the patch that adds it; idempotent."""
	if not frappe.db.table_exists("LMS Batch Enrollment"):
		return
	frappe.db.add_index("LMS Batch Enrollment", ["batch", "member"])


def ensure_course_progress_unique_constraint():
	"""Fresh installs skip delete_duplicate_course_progress, the patch that adds this; idempotent."""
	if not frappe.db.table_exists("LMS Course Progress"):
		return
	frappe.db.add_unique("LMS Course Progress", ["member", "lesson"])


def after_sync():
	create_lms_roles()
	set_default_certificate_print_format()
	give_lms_roles_to_admin()


def before_uninstall():
	delete_custom_fields()
	delete_lms_roles()


def create_lms_roles():
	create_course_creator_role()
	create_moderator_role()
	create_evaluator_role()
	create_lms_student_role()
	create_organisation_admin_role()
	create_organisation_supervisor_role()


def create_course_creator_role():
	if frappe.db.exists("Role", "Course Creator"):
		frappe.db.set_value("Role", "Course Creator", "desk_access", 0)
	else:
		role = frappe.get_doc(
			{
				"doctype": "Role",
				"role_name": "Course Creator",
				"home_page": "",
				"desk_access": 0,
			}
		)
		role.save()


def create_moderator_role():
	if frappe.db.exists("Role", "Moderator"):
		frappe.db.set_value("Role", "Moderator", "desk_access", 0)
	else:
		role = frappe.get_doc(
			{
				"doctype": "Role",
				"role_name": "Moderator",
				"home_page": "",
				"desk_access": 0,
			}
		)
		role.save()


def create_evaluator_role():
	if frappe.db.exists("Role", "Batch Evaluator"):
		frappe.db.set_value("Role", "Batch Evaluator", "desk_access", 0)
	else:
		role = frappe.new_doc("Role")
		role.update(
			{
				"role_name": "Batch Evaluator",
				"home_page": "",
				"desk_access": 0,
			}
		)
		role.save()


def create_lms_student_role():
	if frappe.db.exists("Role", "LMS Student"):
		frappe.db.set_value("Role", "LMS Student", "desk_access", 0)
	else:
		role = frappe.new_doc("Role")
		role.update(
			{
				"role_name": "LMS Student",
				"home_page": "",
				"desk_access": 0,
			}
		)
		role.save()


def create_organisation_admin_role():
	# The names match lms.lms.permissions.ORGANISATION_ADMIN_ROLE and
	# ORGANISATION_SUPERVISOR_ROLE, which carry the access primitives.
	if frappe.db.exists("Role", "LMS Organisation Admin"):
		frappe.db.set_value("Role", "LMS Organisation Admin", "desk_access", 0)
	else:
		role = frappe.get_doc(
			{
				"doctype": "Role",
				"role_name": "LMS Organisation Admin",
				"home_page": "",
				"desk_access": 0,
			}
		)
		role.save()


def create_organisation_supervisor_role():
	if frappe.db.exists("Role", "LMS Organisation Supervisor"):
		frappe.db.set_value("Role", "LMS Organisation Supervisor", "desk_access", 0)
	else:
		role = frappe.get_doc(
			{
				"doctype": "Role",
				"role_name": "LMS Organisation Supervisor",
				"home_page": "",
				"desk_access": 0,
			}
		)
		role.save()


def set_default_certificate_print_format():
	filters = {
		"doc_type": "LMS Certificate",
		"property": "default_print_format",
	}
	if not frappe.db.exists("Property Setter", filters):
		filters.update(
			{
				"doctype_or_field": "DocType",
				"property_type": "Data",
				"value": "Certificate",
			}
		)

		doc = frappe.new_doc("Property Setter")
		doc.update(filters)
		doc.save()


def load_install_data(filename):
	return frappe.get_file_json(frappe.get_app_path("lms", "install_data", filename))


def create_default_records():
	for filename in ("lms_category.json", "function.json", "industry.json"):
		for record in load_install_data(filename):
			frappe.get_doc(record).insert(ignore_if_duplicate=True)


def create_user_custom_fields():
	create_custom_fields(load_install_data("custom_field.json"), update=False)


def delete_custom_fields():
	for dt, fields in load_install_data("custom_field.json").items():
		fieldnames = [field["fieldname"] for field in fields]
		frappe.db.delete("Custom Field", {"dt": dt, "fieldname": ["in", fieldnames]})
	frappe.db.delete("Custom Field", {"dt": "User", "fieldname": ["in", LEGACY_USER_FIELDS]})


def create_batch_source():
	sources = [
		"Newsletter",
		"LinkedIn",
		"Twitter",
		"Website",
		"Friend/Colleague/Connection",
		"Google Search",
	]

	for source in sources:
		if not frappe.db.exists("LMS Source", source):
			doc = frappe.new_doc("LMS Source")
			doc.source = source
			doc.save()


def give_lms_roles_to_admin():
	roles = ["Course Creator", "Moderator", "Batch Evaluator"]
	for role in roles:
		if not frappe.db.exists("Has Role", {"parent": "Administrator", "role": role}):
			doc = frappe.new_doc("Has Role")
			doc.parent = "Administrator"
			doc.parenttype = "User"
			doc.parentfield = "roles"
			doc.role = role
			doc.save()


def give_user_list_permission():
	doctype = "User"
	create_role(doctype, "Moderator", 0)
	# Select resolves User links and pickers without opening anyone's profile.
	for role in ["Course Creator", "Batch Evaluator"]:
		create_role(doctype, role, 0, read=0)
	create_role(doctype, "System Manager", 1, write=1)


def give_event_permission():
	doctype = "Event"
	roles = ["Moderator", "Batch Evaluator"]
	for role in roles:
		permlevel = 0
		create_role(doctype, role, permlevel, 1, 1)
	create_role(doctype, "System Manager", 0, 1, 1)


def create_role(doctype, role, permlevel, write=0, create=0, read=1):
	if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": permlevel}):
		return

	add_permission(doctype, role, permlevel)
	update_permission_property(doctype, role, permlevel, "select", 1)
	if read == 0:
		update_permission_property(doctype, role, permlevel, "read", 0)

	# Only what the caller asks for: write or create on User would let a role
	# change any account, System Managers' included.
	if write == 1:
		update_permission_property(doctype, role, permlevel, "write", 1)
	if create == 1:
		update_permission_property(doctype, role, permlevel, "create", 1)


def delete_lms_roles():
	roles = [
		"Course Creator",
		"Moderator",
		"Batch Evaluator",
		"LMS Student",
		"LMS Organisation Admin",
		"LMS Organisation Supervisor",
	]
	for role in roles:
		if frappe.db.exists("Role", role):
			frappe.db.delete("Has Role", {"role": role})
			frappe.db.delete("Custom DocPerm", {"role": role})
			frappe.db.delete("Role", role)


def create_content_bot(email: str = "content@concreteinfo.co.in") -> dict:
	"""Create or refresh the content bot, the Moderator service account the
	authoring channel authenticates as.

	Not whitelisted: operators run it with `bench execute lms.install.create_content_bot`,
	and `frappe.only_for("System Manager")` keeps any other session from minting
	a Moderator's credentials.

	Idempotent: a missing bot is created the way add_member makes members — a
	Website User with no welcome email, LMS Student arriving through the User
	before_insert hook — and then granted Moderator; an existing bot keeps its
	account as found.

	Rotates: api_key and api_secret are generated fresh on every call, so the
	previous pair stops working the moment this returns. The secret is readable
	only because it was just set — frappe never returns it again — so the caller
	must keep the return value out of logs (the distribution repo's
	scripts/create-content-bot.sh writes it straight to a root-only file).

	Returns {"email", "api_key", "api_secret"}.
	"""
	frappe.only_for("System Manager")
	# Lowercased as User names are, so the duplicate check matches them; the
	# comma guard plus equality check rejects anything validate_email_address
	# would have "fixed", exactly as add_member does.
	email = (email or "").strip().lower()
	if "," in email or frappe.utils.validate_email_address(email) != email:
		frappe.throw(_("Enter a valid email address."))

	if frappe.db.exists("User", email):
		user = frappe.get_doc("User", email)
	else:
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": "Content Bot",
				"user_type": "Website User",
				"send_welcome_email": 0,
			}
		)
		# nosemgrep: lms-unjustified-ignore-permissions - operator provisioning already guarded by only_for above; granting Moderator is the point of the call
		user.insert(ignore_permissions=True)

	if "Moderator" not in frappe.get_roles(user.name):
		user.add_roles("Moderator")

	# A reload carries the doctype default (1), and the bot must never email.
	user.send_welcome_email = 0
	# Captured into locals before the save, as frappe's generate_keys does:
	# api_secret is a write-only Password field (the value lives in __Auth), so
	# what the doc attribute holds after save is a framework implementation
	# detail — the return value must be the hash that was just generated.
	api_key = frappe.generate_hash(length=20)
	api_secret = frappe.generate_hash(length=20)
	user.api_key = api_key
	user.api_secret = api_secret
	# nosemgrep: lms-unjustified-ignore-permissions - persisting the freshly generated pair, as frappe's own generate_keys does
	user.save(ignore_permissions=True)
	return {"email": user.name, "api_key": api_key, "api_secret": api_secret}
