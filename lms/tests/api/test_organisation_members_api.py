# Copyright (c) 2026, Frappe and Contributors
# See license.txt

from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import cint, get_url, now_datetime
from frappe.utils.data import sha256_hash

from lms.lms.organisation_members import (
	add_organisation_member,
	get_member_sign_in_link,
	get_member_whatsapp_link,
	get_organisation_members,
	normalise_phone,
	resend_member_invitation,
	set_organisation_member_active,
	set_organisation_member_phone,
	set_organisation_member_whatsapp_opt_out,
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

	def test_rows_carry_the_members_phone(self):
		self._as(self.admin)
		# A member with no number on their account leaves the field empty.
		row = self._row(get_organisation_members()["members"], self.existing)
		self.assertIsNone(row["mobile_no"])

		frappe.db.set_value("User", self.existing, "mobile_no", "+91 98765 43210")
		row = self._row(get_organisation_members()["members"], self.existing)
		self.assertEqual(row["mobile_no"], "919876543210")

		# A value that does not normalise is not shown as a number.
		frappe.db.set_value("User", self.existing, "mobile_no", "not-a-number")
		row = self._row(get_organisation_members()["members"], self.existing)
		self.assertIsNone(row["mobile_no"])

	def test_rows_carry_the_members_whatsapp_opt_out_flag(self):
		self._as(self.admin)
		self.addCleanup(frappe.db.set_value, "User", self.existing, "whatsapp_opt_out", 0)
		frappe.db.set_value("User", self.existing, "whatsapp_opt_out", 0)
		row = self._row(get_organisation_members()["members"], self.existing)
		self.assertFalse(row["whatsapp_opt_out"])

		frappe.db.set_value("User", self.existing, "whatsapp_opt_out", 1)
		row = self._row(get_organisation_members()["members"], self.existing)
		self.assertTrue(row["whatsapp_opt_out"])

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

	def test_an_org_admin_cannot_claim_another_orgs_member(self):
		# A membership decides the person's tenant, so an Admin of one client
		# adding a learner who already belongs to another would move them between
		# clients without either side asking.
		self._as(self.admin)
		with self.assertRaises(frappe.PermissionError) as context:
			add_organisation_member(organisation=self.org_a, role="Learner", member=self.other_admin)
		self.assertIn("already a member", str(context.exception))
		self.assertFalse(
			frappe.db.exists(
				"LMS Organisation Member",
				{"organisation": self.org_a, "member": self.other_admin},
			)
		)

	def test_a_moderator_may_move_a_member_between_orgs(self):
		self._as(self.moderator)
		result = add_organisation_member(organisation=self.org_a, role="Learner", member=self.other_admin)
		self.assertEqual(result["member"], self.other_admin)
		self.assertTrue(
			frappe.db.exists(
				"LMS Organisation Member",
				{"organisation": self.org_a, "member": self.other_admin, "active": 1},
			)
		)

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
		# The welcome greets by first name and names the organisation.
		self.assertIn(f"Hello New Person, OmA-{self.hash} has added you to", call["intro"])
		self.assertIn("you are signed in as soon as it is set", call["intro"])
		# The welcome carries a one-click setup link - a live credential - so the
		# owner's standing copy stays out, exactly as for the invitation mails.
		self.assertFalse(call["copy_owner"])

	def test_a_first_name_with_markup_reaches_the_welcome_escaped(self):
		"""The name is escaped on the account when it is created, so a `<b>` in
		it can never reach the mail as markup."""
		self._as(self.admin)
		email = f"om-marked-{self.hash}@example.com"
		with patch.object(frappe.db, "get_creation_count", return_value=999):
			with patch("lms.lms.organisation_members.send_password_setup_mail") as mock_send:
				add_organisation_member(
					organisation=self.org_a, role="Learner", email=email, full_name="Marked <b>Name</b>"
				)

		intro = mock_send.call_args.kwargs["intro"]
		self.assertIn("Hello Marked &lt;b&gt;Name&lt;/b&gt;", intro)
		self.assertNotIn("<b>", intro)

	def test_a_new_person_is_created_with_the_phone_from_the_call(self):
		self._as(self.admin)
		email = f"om-phoned-{self.hash}@example.com"
		with patch.object(frappe.db, "get_creation_count", return_value=999):
			with patch("lms.lms.organisation_members.send_password_setup_mail"):
				result = add_organisation_member(
					organisation=self.org_a,
					role="Learner",
					email=email,
					full_name="Phoned Person",
					phone="98765 43210",
				)
		self.assertEqual(result["mobile_no"], "9876543210")
		self.assertEqual(frappe.db.get_value("User", email, "mobile_no"), "9876543210")

	def test_an_existing_user_without_a_number_gets_the_one_from_the_call(self):
		self._as(self.admin)
		self.assertIsNone(frappe.db.get_value("User", self.outsider, "mobile_no"))
		result = add_organisation_member(
			organisation=self.org_a, role="Learner", member=self.outsider, phone="+91 98765 43210"
		)
		self.assertEqual(result["mobile_no"], "919876543210")
		self.assertEqual(frappe.db.get_value("User", self.outsider, "mobile_no"), "919876543210")

	def test_an_existing_user_keeps_the_number_they_already_have(self):
		self._as(self.admin)
		frappe.db.set_value("User", self.outsider, "mobile_no", "9000000001")
		result = add_organisation_member(
			organisation=self.org_a, role="Learner", member=self.outsider, phone="9876543210"
		)
		self.assertEqual(result["mobile_no"], "9000000001")
		self.assertEqual(frappe.db.get_value("User", self.outsider, "mobile_no"), "9000000001")

	def test_an_invalid_phone_on_add_is_refused_and_writes_nothing(self):
		self._as(self.admin)
		email = f"om-badphone-{self.hash}@example.com"
		with patch.object(frappe.db, "get_creation_count", return_value=999):
			with patch("lms.lms.organisation_members.send_password_setup_mail") as mock_send:
				with self.assertRaises(frappe.ValidationError) as context:
					add_organisation_member(
						organisation=self.org_a,
						role="Learner",
						email=email,
						full_name="Bad Phone",
						phone="abcde",
					)
		self.assertIn("6 to 15 digits", str(context.exception))
		self.assertFalse(frappe.db.exists("User", email))
		mock_send.assert_not_called()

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

	# Setting a member's phone number
	# -------------------------------

	def test_an_admin_sets_a_members_phone(self):
		self._as(self.admin)
		result = set_organisation_member_phone(
			organisation=self.org_a, member=self.existing, phone="+91 98765 43210"
		)
		self.assertEqual(result, {"member": self.existing, "mobile_no": "919876543210"})
		self.assertEqual(frappe.db.get_value("User", self.existing, "mobile_no"), "919876543210")
		logs = frappe.get_all(
			"Activity Log", filters={"user": self.admin, "subject": ("like", f"%{self.existing}%")}
		)
		self.assertEqual(len(logs), 1)

	def test_a_number_another_account_holds_is_refused(self):
		number = "919" + "".join(str(int(c, 16) % 10) for c in self.hash)[:9]
		frappe.db.set_value("User", self.existing, "mobile_no", number)

		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError):
			set_organisation_member_phone(organisation=self.org_a, member=self.outsider, phone=number)
		with self.assertRaises(frappe.ValidationError):
			add_organisation_member(
				organisation=self.org_a, role="Learner", member=self.outsider, phone=number
			)

	def test_a_moderator_sets_a_members_phone(self):
		self._as(self.moderator)
		result = set_organisation_member_phone(
			organisation=self.org_a, member=self.existing, phone="98-7654 3210"
		)
		self.assertEqual(result["mobile_no"], "9876543210")
		self.assertEqual(frappe.db.get_value("User", self.existing, "mobile_no"), "9876543210")

	def test_a_blank_phone_clears_the_number(self):
		self._as(self.admin)
		set_organisation_member_phone(organisation=self.org_a, member=self.existing, phone="9876543210")
		result = set_organisation_member_phone(organisation=self.org_a, member=self.existing, phone="")
		self.assertIsNone(result["mobile_no"])
		self.assertIsNone(frappe.db.get_value("User", self.existing, "mobile_no"))

	def test_an_invalid_phone_is_refused_and_stores_nothing(self):
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			set_organisation_member_phone(
				organisation=self.org_a, member=self.existing, phone="call me maybe"
			)
		self.assertIn("6 to 15 digits", str(context.exception))
		self.assertIsNone(frappe.db.get_value("User", self.existing, "mobile_no"))

	def test_the_phone_is_refused_to_an_outsider_and_another_admin(self):
		self._as(self.outsider)
		with self.assertRaises(frappe.PermissionError):
			set_organisation_member_phone(organisation=self.org_a, member=self.existing, phone="9876543210")
		self._as(self.other_admin)
		with self.assertRaises(frappe.PermissionError):
			set_organisation_member_phone(organisation=self.org_a, member=self.existing, phone="9876543210")
		self.assertIsNone(frappe.db.get_value("User", self.existing, "mobile_no"))

	def test_a_phone_for_a_person_outside_the_organisation_is_refused(self):
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			set_organisation_member_phone(organisation=self.org_a, member=self.outsider, phone="9876543210")
		self.assertIn("No membership row", str(context.exception))
		self.assertIsNone(frappe.db.get_value("User", self.outsider, "mobile_no"))

	# Pausing WhatsApp messages
	# -------------------------

	def test_an_admin_pauses_and_resumes_whatsapp_messages(self):
		self.addCleanup(frappe.db.set_value, "User", self.existing, "whatsapp_opt_out", 0)
		self._as(self.admin)
		result = set_organisation_member_whatsapp_opt_out(
			organisation=self.org_a, member=self.existing, opt_out=True
		)
		self.assertEqual(result, {"member": self.existing, "whatsapp_opt_out": True})
		self.assertEqual(frappe.db.get_value("User", self.existing, "whatsapp_opt_out"), 1)
		logs = frappe.get_all(
			"Activity Log",
			filters={
				"user": self.admin,
				"subject": ("like", f"%WhatsApp messages paused for {self.existing}%"),
			},
		)
		self.assertEqual(len(logs), 1)

		result = set_organisation_member_whatsapp_opt_out(
			organisation=self.org_a, member=self.existing, opt_out=False
		)
		self.assertEqual(result, {"member": self.existing, "whatsapp_opt_out": False})
		self.assertEqual(frappe.db.get_value("User", self.existing, "whatsapp_opt_out"), 0)
		logs = frappe.get_all(
			"Activity Log",
			filters={
				"user": self.admin,
				"subject": ("like", f"%WhatsApp messages resumed for {self.existing}%"),
			},
		)
		self.assertEqual(len(logs), 1)

	def test_a_moderator_pauses_whatsapp_messages(self):
		self.addCleanup(frappe.db.set_value, "User", self.existing, "whatsapp_opt_out", 0)
		self._as(self.moderator)
		result = set_organisation_member_whatsapp_opt_out(
			organisation=self.org_a, member=self.existing, opt_out=True
		)
		self.assertTrue(result["whatsapp_opt_out"])
		self.assertEqual(frappe.db.get_value("User", self.existing, "whatsapp_opt_out"), 1)

	def test_whatsapp_opt_out_is_refused_to_supervisor_other_admin_and_learner(self):
		self.addCleanup(frappe.db.set_value, "User", self.existing, "whatsapp_opt_out", 0)
		frappe.db.set_value("User", self.existing, "whatsapp_opt_out", 0)
		for caller in (self.supervisor, self.other_admin, self.outsider):
			self._as(caller)
			with self.assertRaises(frappe.PermissionError):
				set_organisation_member_whatsapp_opt_out(
					organisation=self.org_a, member=self.existing, opt_out=True
				)
		self.assertEqual(frappe.db.get_value("User", self.existing, "whatsapp_opt_out"), 0)

	def test_whatsapp_opt_out_for_a_person_outside_the_organisation_is_refused(self):
		self.addCleanup(frappe.db.set_value, "User", self.outsider, "whatsapp_opt_out", 0)
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			set_organisation_member_whatsapp_opt_out(
				organisation=self.org_a, member=self.outsider, opt_out=True
			)
		self.assertIn("No membership row", str(context.exception))
		self.assertFalse(frappe.db.get_value("User", self.outsider, "whatsapp_opt_out"))

	def test_whatsapp_opt_out_for_a_disabled_member_is_refused(self):
		self.addCleanup(frappe.db.set_value, "User", self.disabled, "whatsapp_opt_out", 0)
		self._add_member(self.org_a, self.disabled, "Learner")
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			set_organisation_member_whatsapp_opt_out(
				organisation=self.org_a, member=self.disabled, opt_out=True
			)
		self.assertIn("no enabled account", str(context.exception))

	# Handing the sign-in link over WhatsApp
	# --------------------------------------

	def test_the_whatsapp_url_carries_the_message(self):
		self._as(self.admin)
		frappe.db.set_value("User", self.existing, "mobile_no", "+91 98765 43210")
		expiry = cint(frappe.db.get_single_value("System Settings", "reset_password_link_expiry_duration"))
		before = (now_datetime() + timedelta(seconds=expiry)).strftime("%d/%m/%Y")
		result = get_member_whatsapp_link(organisation=self.org_a, member=self.existing)
		after = (now_datetime() + timedelta(seconds=expiry)).strftime("%d/%m/%Y")

		self.assertEqual(result["member"], self.existing)
		self.assertEqual(result["phone"], "919876543210")
		parsed = urlparse(result["url"])
		self.assertEqual(f"{parsed.scheme}://{parsed.netloc}", "https://wa.me")
		self.assertEqual(parsed.path, "/919876543210")
		message = parse_qs(parsed.query)["text"][0]
		self.assertEqual(message, result["message"])
		self.assertIn("Hello Org, your sign-in link for", message)
		self.assertIn(result["link"], message)
		self.assertIn(f"{get_url().rstrip('/')}/lms", message)
		self.assertIn("you are signed in as soon as it is set", message)
		if expiry:
			self.assertTrue(before in message or after in message)
		else:
			self.assertIn("It does not expire.", message)
		# The link in the message is the live one on the User, and its issue
		# leaves the same Activity Log trail any sign-in link does.
		key = result["link"].rsplit("key=", 1)[-1]
		self.assertEqual(frappe.db.get_value("User", self.existing, "reset_password_key"), sha256_hash(key))
		logs = frappe.get_all(
			"Activity Log", filters={"user": self.admin, "subject": ("like", f"%{self.existing}%")}
		)
		self.assertEqual(len(logs), 1)

	def test_the_message_is_plain_text_for_a_chat_not_html(self):
		"""A chat shows its text as it comes: a name with an apostrophe or an
		ampersand reaches WhatsApp as the name, never as an entity."""
		self._as(self.admin)
		frappe.db.set_value("User", self.existing, {"mobile_no": "9876543210", "first_name": "O'Brien & Co"})

		result = get_member_whatsapp_link(organisation=self.org_a, member=self.existing)

		self.assertIn("Hello O'Brien & Co, your sign-in link for", result["message"])
		self.assertNotIn("&#39;", result["message"])
		self.assertNotIn("&amp;", result["message"])

	def test_a_link_without_an_expiry_says_it_does_not_expire(self):
		self._as(self.admin)
		frappe.db.set_value("User", self.existing, "mobile_no", "9876543210")
		original = frappe.db.get_single_value(
			"System Settings", "reset_password_link_expiry_duration", cache=False
		)
		frappe.db.set_single_value("System Settings", "reset_password_link_expiry_duration", 0)
		frappe.db.value_cache.clear()
		self.addCleanup(
			frappe.db.set_single_value, "System Settings", "reset_password_link_expiry_duration", original
		)
		self.addCleanup(frappe.db.value_cache.clear)

		result = get_member_whatsapp_link(organisation=self.org_a, member=self.existing)
		self.assertIn("It does not expire.", result["message"])
		self.assertNotIn("till", result["message"])

	def test_a_second_whatsapp_link_replaces_the_first(self):
		self._as(self.admin)
		frappe.db.set_value("User", self.existing, "mobile_no", "9876543210")
		first = get_member_whatsapp_link(organisation=self.org_a, member=self.existing)["link"]
		second = get_member_whatsapp_link(organisation=self.org_a, member=self.existing)["link"]
		self.assertNotEqual(first, second)
		# The row holds the second key's hash, so the first link no longer opens
		# the password form.
		self.assertEqual(
			frappe.db.get_value("User", self.existing, "reset_password_key"),
			sha256_hash(second.rsplit("key=", 1)[-1]),
		)
		self.assertNotEqual(
			frappe.db.get_value("User", self.existing, "reset_password_key"),
			sha256_hash(first.rsplit("key=", 1)[-1]),
		)

	def test_a_whatsapp_link_for_a_member_without_a_phone_is_refused(self):
		self._as(self.admin)
		self.assertIsNone(frappe.db.get_value("User", self.existing, "mobile_no"))
		with self.assertRaises(frappe.ValidationError) as context:
			get_member_whatsapp_link(organisation=self.org_a, member=self.existing)
		self.assertIn("no phone number", str(context.exception))
		# Refused before anything was issued: the member holds no key.
		self.assertIsNone(frappe.db.get_value("User", self.existing, "reset_password_key"))

	def test_a_whatsapp_link_is_refused_to_a_supervisor_and_another_admin(self):
		self._as(self.supervisor)
		with self.assertRaises(frappe.PermissionError):
			get_member_whatsapp_link(organisation=self.org_a, member=self.existing)
		self._as(self.other_admin)
		with self.assertRaises(frappe.PermissionError):
			get_member_whatsapp_link(organisation=self.org_a, member=self.existing)
		self.assertIsNone(frappe.db.get_value("User", self.existing, "reset_password_key"))

	def test_a_whatsapp_link_for_a_person_outside_the_organisation_is_refused(self):
		self._as(self.admin)
		with self.assertRaises(frappe.ValidationError) as context:
			get_member_whatsapp_link(organisation=self.org_a, member=self.outsider)
		self.assertIn("No membership row", str(context.exception))
		self.assertIsNone(frappe.db.get_value("User", self.outsider, "reset_password_key"))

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


class TestNormalisePhone(IntegrationTestCase):
	"""The phone normalisation shared by the members' endpoints and the CSV import."""

	def test_strips_spaces_dots_dashes_brackets_and_one_leading_plus(self):
		self.assertEqual(normalise_phone("+91 98765 43210"), "919876543210")
		self.assertEqual(normalise_phone("(022) 123 4567"), "0221234567")
		self.assertEqual(normalise_phone("9876.543.210"), "9876543210")
		self.assertEqual(normalise_phone("98-7654-3210"), "9876543210")
		self.assertEqual(normalise_phone("[9876543210]"), "9876543210")

	def test_a_bare_number_passes_through(self):
		self.assertEqual(normalise_phone("9876543210"), "9876543210")

	def test_six_digits_are_enough_and_fifteen_do_not_overflow(self):
		self.assertEqual(normalise_phone("123456"), "123456")
		self.assertEqual(normalise_phone("123456789012345"), "123456789012345")

	def test_too_short_or_too_long_is_refused(self):
		self.assertIsNone(normalise_phone("12345"))
		self.assertIsNone(normalise_phone("1234567890123456"))

	def test_letters_are_refused(self):
		self.assertIsNone(normalise_phone("98765abcde"))
		self.assertIsNone(normalise_phone("not-a-number"))

	def test_blank_and_missing_are_none(self):
		self.assertIsNone(normalise_phone(None))
		self.assertIsNone(normalise_phone(""))
		self.assertIsNone(normalise_phone("   "))

	def test_a_plus_in_the_middle_is_refused(self):
		self.assertIsNone(normalise_phone("9876+543210"))
