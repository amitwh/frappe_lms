# Copyright (c) 2026, Frappe and Contributors
# See license.txt

from unittest.mock import patch

import frappe
from frappe.utils import get_url, now_datetime
from frappe.utils.data import sha256_hash

from lms.lms.organisation_members import (
	add_organisation_member,
	get_member_sign_in_link,
	get_organisation_members,
	resend_member_invitation,
	set_organisation_member_active,
)
from lms.lms.test_helpers import BaseTestUtils


class TestOrganisationMembersApi(BaseTestUtils):
	"""The endpoints behind the SPA's Organisation settings: who may see an
	organisation's people, who may add or toggle them, who may hand a member a
	sign-in link or a fresh invitation, and what a duplicate or an Admin-role
	request earns."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.hash = hash

		cls.admin = cls._create_user(
			f"om-admin-{hash}@example.com", "Org", "Admin", ["LMS Organisation Admin"]
		).name
		cls.supervisor = cls._create_user(
			f"om-supervisor-{hash}@example.com", "Org", "Sup", ["LMS Organisation Supervisor"]
		).name
		cls.moderator = cls._create_user(f"om-mod-{hash}@example.com", "Org", "Mod", ["Moderator"]).name
		cls.outsider = cls._create_user(
			f"om-outsider-{hash}@example.com", "Org", "Outsider", ["LMS Student"]
		).name
		cls.existing = cls._create_user(
			f"om-existing-{hash}@example.com", "Org", "Existing", ["LMS Student"]
		).name
		cls.other_admin = cls._create_user(
			f"om-other-{hash}@example.com", "Org", "Other", ["LMS Organisation Admin"]
		).name
		cls.disabled = cls._create_user(
			f"om-disabled-{hash}@example.com", "Org", "Disabled", ["LMS Student"]
		).name
		frappe.db.set_value("User", cls.disabled, "enabled", 0)

		cls.org_a = cls._create_organisation(f"OmA-{hash}")
		cls.org_b = cls._create_organisation(f"OmB-{hash}")

		cls._add_member(cls.org_a, cls.admin, "Admin")
		cls._add_member(cls.org_a, cls.supervisor, "Supervisor")
		cls._add_member(cls.org_a, cls.existing, "Learner")
		cls._add_member(cls.org_b, cls.other_admin, "Admin")

	@classmethod
	def _create_organisation(cls, name):
		doc = frappe.get_doc(
			{
				"doctype": "LMS Organisation",
				"organisation_name": name,
				"contact_email": f"{name.lower()}@example.com",
				"active": 1,
			}
		)
		doc.insert()
		return doc.name

	@classmethod
	def _add_member(cls, organisation, member, role="Supervisor"):
		doc = frappe.get_doc(
			{
				"doctype": "LMS Organisation Member",
				"organisation": organisation,
				"member": member,
				"role": role,
			}
		)
		doc.insert()
		return doc

	def _as(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def _row(self, members, member):
		return next(row for row in members if row["member"] == member)

	# Who may see the members
	# -----------------------

	def test_admin_sees_their_org_members(self):
		self._as(self.admin)
		result = get_organisation_members()
		self.assertFalse(result["readonly"])
		row = self._row(result["members"], self.existing)
		self.assertEqual(row["organisation"], self.org_a)
		self.assertEqual(row["organisation_name"], f"OmA-{self.hash}")
		self.assertEqual(row["email"], self.existing)
		self.assertTrue(row["user_enabled"])
		self.assertEqual(row["role"], "Learner")
		self.assertTrue(row["active"])
		self.assertIn("from_date", row)
		self.assertIn("to_date", row)

	def test_rows_carry_the_members_last_login(self):
		self._as(self.admin)
		# A member who has never signed in leaves the field empty, which is the
		# state the "Never signed in" filter in the SPA reads.
		row = self._row(get_organisation_members()["members"], self.existing)
		self.assertIsNone(frappe.db.get_value("User", self.existing, "last_login"))
		self.assertIsNone(row["last_login"])

		stamp = now_datetime()
		frappe.db.set_value("User", self.existing, "last_login", stamp, update_modified=False)
		row = self._row(get_organisation_members()["members"], self.existing)
		# The list is read straight from the database, so the stamp arrives as
		# the datetime text it is stored as.
		self.assertEqual(str(row["last_login"]), str(stamp))

	def test_a_moderator_sees_every_organisation(self):
		self._as(self.moderator)
		result = get_organisation_members()
		self.assertFalse(result["readonly"])
		organisations = {row["organisation"] for row in result["members"]}
		self.assertIn(self.org_a, organisations)
		self.assertIn(self.org_b, organisations)

	def test_supervisor_view_is_readonly(self):
		self._as(self.supervisor)
		result = get_organisation_members()
		self.assertTrue(result["readonly"])
		self.assertTrue(self._row(result["members"], self.admin))

	def test_a_caller_without_an_org_role_is_refused(self):
		self._as(self.outsider)
		with self.assertRaises(frappe.PermissionError):
			get_organisation_members()

	# Adding members
	# --------------

	def test_admin_adds_an_existing_user_as_learner(self):
		self._as(self.admin)
		result = add_organisation_member(organisation=self.org_a, role="Learner", member=self.outsider)
		self.assertEqual(result["member"], self.outsider)
		self.assertEqual(result["role"], "Learner")
		self.assertFalse(result["created_user"])
		self.assertEqual(result["organisation"], self.org_a)
		member = frappe.db.get_value(
			"LMS Organisation Member",
			{"member": self.outsider, "organisation": self.org_a},
			["role", "active"],
			as_dict=True,
		)
		self.assertEqual(member.role, "Learner")
		self.assertTrue(member.active)

	def test_admin_creates_a_new_person_and_the_welcome_mail_goes_out(self):
		self._as(self.admin)
		email = f"om-new-{self.hash}@example.com"
		with patch.object(frappe.db, "get_creation_count", return_value=999):
			with patch("lms.lms.organisation_members.send_password_setup_mail") as mock_send:
				result = add_organisation_member(
					organisation=self.org_a, role="Learner", email=email, full_name="New Person"
				)
		self.assertEqual(result["member"], email)
		self.assertTrue(result["created_user"])

		user = frappe.db.get_value("User", email, ["user_type", "enabled", "first_name"], as_dict=True)
		self.assertEqual(user.user_type, "Website User")
		self.assertTrue(user.enabled)
		self.assertEqual(user.first_name, "New Person")
		self.assertTrue(
			frappe.db.exists(
				"LMS Organisation Member", {"member": email, "organisation": self.org_a, "active": 1}
			)
		)

		mock_send.assert_called_once()
		call = mock_send.call_args.kwargs
		self.assertEqual(call["user_name"], email)
		self.assertEqual(call["subject"], f"Welcome to OmA-{self.hash}")
		# The welcome carries a one-click setup link - a live credential - so the
		# owner's standing copy stays out, exactly as for the invitation mails.
		self.assertFalse(call["copy_owner"])

	def test_a_disabled_user_is_refused(self):
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			add_organisation_member(organisation=self.org_a, role="Learner", member=self.disabled)
		self.assertIn("disabled", str(context.exception))
		self.assertFalse(
			frappe.db.exists("LMS Organisation Member", {"member": self.disabled, "organisation": self.org_a})
		)

	def test_the_admin_role_is_refused_from_the_endpoint(self):
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			add_organisation_member(organisation=self.org_a, role="Admin", member=self.outsider)
		self.assertIn("desk", str(context.exception))
		self.assertFalse(
			frappe.db.exists("LMS Organisation Member", {"member": self.outsider, "organisation": self.org_a})
		)

	def test_both_member_and_email_is_refused(self):
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			add_organisation_member(
				organisation=self.org_a,
				role="Learner",
				member=self.outsider,
				email=f"om-both-{self.hash}@example.com",
			)
		self.assertIn("either a member or an email", str(context.exception))

	# Who may change the members
	# --------------------------

	def test_supervisor_cannot_add_or_toggle(self):
		self._as(self.supervisor)
		with self.assertRaises(frappe.PermissionError):
			add_organisation_member(organisation=self.org_a, role="Learner", member=self.outsider)
		with self.assertRaises(frappe.PermissionError):
			set_organisation_member_active(organisation=self.org_a, member=self.existing, active=False)
		self.assertFalse(
			frappe.db.exists("LMS Organisation Member", {"member": self.outsider, "organisation": self.org_a})
		)

	def test_an_admin_of_another_org_is_refused(self):
		self._as(self.other_admin)
		with self.assertRaises(frappe.PermissionError):
			add_organisation_member(organisation=self.org_a, role="Learner", member=self.outsider)
		with self.assertRaises(frappe.PermissionError):
			set_organisation_member_active(organisation=self.org_a, member=self.existing, active=False)

	# Toggling and duplicates
	# -----------------------

	def test_a_duplicate_active_membership_is_refused(self):
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			add_organisation_member(organisation=self.org_a, role="Learner", member=self.existing)
		self.assertIn("already a member", str(context.exception))

	def test_deactivate_then_reactivate_a_member(self):
		self._as(self.admin)
		result = set_organisation_member_active(organisation=self.org_a, member=self.existing, active=False)
		self.assertFalse(result["active"])
		self.assertEqual(
			frappe.db.get_value(
				"LMS Organisation Member", {"organisation": self.org_a, "member": self.existing}, "active"
			),
			0,
		)
		# The controller keeps the User's tenant link in step: the person's only
		# row is gone, so the link empties with it.
		self.assertIsNone(frappe.db.get_value("User", self.existing, "lms_organisation"))

		result = set_organisation_member_active(organisation=self.org_a, member=self.existing, active=True)
		self.assertTrue(result["active"])
		self.assertEqual(
			frappe.db.get_value(
				"LMS Organisation Member", {"organisation": self.org_a, "member": self.existing}, "active"
			),
			1,
		)
		self.assertEqual(frappe.db.get_value("User", self.existing, "lms_organisation"), self.org_a)

	# Handing a member a sign-in link
	# -------------------------------

	def test_admin_gets_a_one_click_sign_in_link_for_a_member(self):
		self._as(self.admin)
		result = get_member_sign_in_link(organisation=self.org_a, member=self.existing)

		self.assertEqual(result["member"], self.existing)
		link = result["link"]
		self.assertTrue(link.startswith(f"{get_url().rstrip('/')}/update-password?key="))
		# The link's key is the only copy of the credential; the User row keeps
		# its hash, which is how frappe checks the link when it is opened.
		key = link.rsplit("key=", 1)[-1]
		self.assertEqual(frappe.db.get_value("User", self.existing, "reset_password_key"), sha256_hash(key))
		self.assertIsNotNone(
			frappe.db.get_value("User", self.existing, "last_reset_password_key_generated_on")
		)
		logs = frappe.get_all(
			"Activity Log", filters={"user": self.admin, "subject": ("like", f"%{self.existing}%")}
		)
		self.assertEqual(len(logs), 1)

	def test_sign_in_link_is_refused_to_a_supervisor_and_another_admin(self):
		self._as(self.supervisor)
		with self.assertRaises(frappe.PermissionError):
			get_member_sign_in_link(organisation=self.org_a, member=self.existing)
		self._as(self.other_admin)
		with self.assertRaises(frappe.PermissionError):
			get_member_sign_in_link(organisation=self.org_a, member=self.existing)
		# Refused before anything was issued: the member holds no key.
		self.assertIsNone(frappe.db.get_value("User", self.existing, "reset_password_key"))

	def test_a_guest_cannot_get_a_sign_in_link(self):
		self._as("Guest")
		with self.assertRaises(frappe.PermissionError):
			get_member_sign_in_link(organisation=self.org_a, member=self.existing)

	def test_a_sign_in_link_for_a_person_outside_the_organisation_is_refused(self):
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			get_member_sign_in_link(organisation=self.org_a, member=self.outsider)
		self.assertIn("No membership row", str(context.exception))
		self.assertIsNone(frappe.db.get_value("User", self.outsider, "reset_password_key"))

	def test_a_sign_in_link_for_a_disabled_member_is_refused(self):
		# The membership row is seeded as Administrator: an org Admin has no desk
		# create permission on the doctype, only the endpoint's own path.
		self._add_member(self.org_a, self.disabled, "Learner")
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			get_member_sign_in_link(organisation=self.org_a, member=self.disabled)
		self.assertIn("no enabled account", str(context.exception))
		self.assertIsNone(frappe.db.get_value("User", self.disabled, "reset_password_key"))

	# Mailing a member a fresh invitation
	# -----------------------------------

	def test_admin_mails_a_member_a_fresh_invitation(self):
		self._as(self.admin)
		with patch("lms.lms.organisation_members.send_password_setup_mail") as helper:
			result = resend_member_invitation(organisation=self.org_a, member=self.existing)

		self.assertEqual(result, {"member": self.existing, "sent": 1})
		helper.assert_called_once()
		self.assertEqual(helper.call_args.kwargs["user_name"], self.existing)

	def test_invitation_is_refused_to_a_supervisor_and_another_admin(self):
		self._as(self.supervisor)
		with self.assertRaises(frappe.PermissionError):
			resend_member_invitation(organisation=self.org_a, member=self.existing)
		self._as(self.other_admin)
		with self.assertRaises(frappe.PermissionError):
			resend_member_invitation(organisation=self.org_a, member=self.existing)
		self.assertIsNone(frappe.db.get_value("User", self.existing, "reset_password_key"))

	def test_an_invitation_for_a_person_outside_the_organisation_is_refused(self):
		self._as(self.admin)
		with patch("lms.lms.organisation_members.send_password_setup_mail") as helper:
			with self.assertRaises(frappe.ValidationError) as context:
				resend_member_invitation(organisation=self.org_a, member=self.outsider)
		self.assertIn("No membership row", str(context.exception))
		helper.assert_not_called()
