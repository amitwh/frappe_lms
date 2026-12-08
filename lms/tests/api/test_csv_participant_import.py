# Copyright (c) 2026, Frappe and Contributors
# See license.txt

from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.auth import CookieManager, LoginManager
from frappe.core.doctype.user.user import update_password
from frappe.utils import set_request
from frappe.utils.data import sha256_hash

from lms.lms import branded_mail
from lms.lms.api import (
	enroll_students_in_course,
	import_course_participants_csv,
	preview_course_participants_csv,
)
from lms.lms.participant_import import (
	MAX_CSV_BYTES,
	MAX_CSV_PARTICIPANTS,
	create_participant,
	create_scope,
	csv_preview,
	invitation_mail_args,
	parse_participant_csv,
	password_setup_link,
	send_participant_invitations,
)
from lms.lms.permissions import administered_learners, is_organisation_admin, is_organisation_supervisor
from lms.lms.test_helpers import BaseTestUtils
from lms.patches.v16_0.participant_invitation_signed_in_wording import execute
from lms.patches.v16_0.seed_participant_invitation_template import BODY, SUBJECT, TEMPLATE_NAME


class TestCsvParticipantImport(BaseTestUtils):
	"""The parser, the preview, the import and the invitation mail of the CSV."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.hash = hash

		cls.admin = cls._create_user(
			f"csv-admin-{hash}@example.com", "CSV", "Admin", ["LMS Organisation Admin"]
		).name
		cls.author = cls._create_user(
			f"csv-author-{hash}@example.com", "CSV", "Author", ["Course Creator"]
		).name
		cls.learner = cls._create_user(
			f"csv-learner-{hash}@example.com", "CSV", "Learner", ["LMS Student"]
		).name
		cls.outsider = cls._create_user(
			f"csv-outsider-{hash}@example.com", "CSV", "Outsider", ["LMS Student"]
		).name

		cls.org_a = cls._create_organisation(f"CsvA-{hash}")
		cls.org_b = cls._create_organisation(f"CsvB-{hash}")

		cls._add_member(cls.org_a, cls.admin, "Admin")
		cls._add_member(cls.org_a, cls.learner, "Supervisor")
		cls._add_member(cls.org_b, cls.outsider, "Supervisor")

		cls.course = cls._organisation_course(f"CSV Course {hash}", organisation=cls.org_a)
		cls.unknown = f"csv-new-{hash}@example.com"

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

	@classmethod
	def _organisation_course(cls, title, organisation=None):
		course = cls._create_course(title=title, instructor=cls.author)
		# The organisation is placed by the server, so it is written straight to the
		# row: an insert would be refused for anybody but ConcreteInfo's staff.
		frappe.db.set_value("LMS Course", course.name, {"published": 0, "organisation": organisation})
		return course.name

	def _as(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def _row(self, rows, member):
		return next(row for row in rows if row["member"] == member)

	def _error_for(self, result, member):
		return next((error for error in result["errors"] if error["member"] == member), None)

	# Parsing
	# -------

	def test_parses_header_email_and_name(self):
		participants, errors = parse_participant_csv("email,full_name\nravi@example.com,Ravi Kumar\n")
		self.assertEqual(errors, [])
		self.assertEqual(participants, [{"email": "ravi@example.com", "full_name": "Ravi Kumar"}])

	def test_parses_a_phone_column(self):
		participants, errors = parse_participant_csv(
			"email,full_name,phone\nravi@example.com,Ravi Kumar,+91 98765 43210\n"
		)
		self.assertEqual(errors, [])
		self.assertEqual(
			participants, [{"email": "ravi@example.com", "full_name": "Ravi Kumar", "phone": "919876543210"}]
		)

	def test_the_phone_header_is_matched_case_insensitively(self):
		participants, errors = parse_participant_csv(
			"email,full_name,PHONE\nravi@example.com,Ravi,9876543210\n"
		)
		self.assertEqual(errors, [])
		self.assertEqual(participants[0]["phone"], "9876543210")

	def test_a_blank_phone_cell_is_fine(self):
		participants, errors = parse_participant_csv("email,full_name,phone\nravi@example.com,Ravi,\n")
		self.assertEqual(errors, [])
		self.assertEqual(participants, [{"email": "ravi@example.com", "full_name": "Ravi", "phone": None}])

	def test_an_invalid_phone_is_a_row_error(self):
		participants, errors = parse_participant_csv(
			"email,full_name,phone\nravi@example.com,Ravi,9876543210\nbad@example.com,Bad Row,12345\n"
		)
		self.assertEqual(len(participants), 1)
		self.assertEqual(participants[0]["email"], "ravi@example.com")
		self.assertEqual(len(errors), 1)
		self.assertEqual(errors[0]["row"], 2)
		self.assertEqual(errors[0]["email"], "bad@example.com")
		self.assertIn("12345", errors[0]["error"])

	def test_accepts_name_as_alias_for_full_name(self):
		participants, errors = parse_participant_csv("email,name\nravi@example.com,Ravi Kumar\n")
		self.assertEqual(errors, [])
		self.assertEqual(participants, [{"email": "ravi@example.com", "full_name": "Ravi Kumar"}])

	def test_parses_quoted_names(self):
		participants, errors = parse_participant_csv('email,full_name\nravi@example.com,"Khan, Dr. Ravi"\n')
		self.assertEqual(errors, [])
		self.assertEqual(participants, [{"email": "ravi@example.com", "full_name": "Khan, Dr. Ravi"}])

	def test_parses_a_bom_prefixed_file(self):
		participants, errors = parse_participant_csv("\ufeffemail,full_name\nravi@example.com,Ravi\n")
		self.assertEqual(errors, [])
		self.assertEqual(participants, [{"email": "ravi@example.com", "full_name": "Ravi"}])

	def test_reports_an_invalid_email_as_a_row_error(self):
		participants, errors = parse_participant_csv(
			"email,full_name\nravi@example.com,Ravi\nnot-an-email,Bad Row\n"
		)
		self.assertEqual(len(participants), 1)
		self.assertEqual(participants[0]["email"], "ravi@example.com")
		self.assertEqual(len(errors), 1)
		self.assertEqual(errors[0]["row"], 2)
		self.assertEqual(errors[0]["email"], "not-an-email")
		self.assertIn("not-an-email", errors[0]["error"])

	def test_requires_an_email_column(self):
		with self.assertRaises(frappe.ValidationError) as context:
			parse_participant_csv("full_name\nRavi Kumar\n")
		self.assertIn("email column", str(context.exception))

	def test_dedupes_emails_case_insensitively(self):
		participants, errors = parse_participant_csv(
			"email,full_name\nRavi@Example.com,Ravi\nravi@example.com,Ravi Kumar\n"
		)
		self.assertEqual(errors, [])
		self.assertEqual(len(participants), 1)
		self.assertEqual(participants[0]["email"], "Ravi@Example.com")
		self.assertEqual(participants[0]["full_name"], "Ravi")

	def test_refuses_more_than_500_rows(self):
		content = "email,full_name\n" + "".join(
			f"user{i}-{self.hash}@example.com,User {i}\n" for i in range(MAX_CSV_PARTICIPANTS + 1)
		)
		with self.assertRaises(frappe.ValidationError) as context:
			parse_participant_csv(content)
		self.assertIn(str(MAX_CSV_PARTICIPANTS), str(context.exception))

	def test_refuses_an_oversize_file(self):
		with self.assertRaises(frappe.ValidationError):
			parse_participant_csv("x" * (MAX_CSV_BYTES + 1))

	# Preview
	# -------

	def test_preview_marks_unknown_emails_will_create_for_an_org_admin(self):
		self._as(self.admin)
		self.assertEqual(create_scope(self.course), self.org_a)
		preview = preview_course_participants_csv(
			self.course, f"email,full_name\n{self.unknown},New Participant\n"
		)
		row = self._row(preview["rows"], self.unknown)
		self.assertEqual(row["status"], "will_create")
		self.assertEqual(row["full_name"], "New Participant")
		self.assertIsNone(row["user_image"])
		self.assertEqual(row["linkable_payments"], [])

	def test_preview_passes_a_valid_phone_without_errors(self):
		self._as(self.admin)
		preview = preview_course_participants_csv(
			self.course, f"email,full_name,phone\n{self.unknown},New Participant,9876543210\n"
		)
		self.assertEqual(preview["row_errors"], [])
		row = self._row(preview["rows"], self.unknown)
		self.assertEqual(row["status"], "will_create")
		self.assertEqual(row["full_name"], "New Participant")

	def test_preview_reports_an_invalid_phone(self):
		self._as(self.admin)
		preview = preview_course_participants_csv(
			self.course, f"email,full_name,phone\n{self.unknown},New Participant,12345\n"
		)
		self.assertEqual(len(preview["row_errors"]), 1)
		error = preview["row_errors"][0]
		self.assertEqual(error["email"], self.unknown)
		self.assertIn("12345", error["error"])
		self.assertFalse(frappe.db.exists("User", self.unknown))

	def test_preview_marks_unknown_emails_no_user_for_an_author(self):
		self._as(self.author)
		self.assertIsNone(create_scope(self.course))
		preview = csv_preview(self.course, [{"email": self.unknown, "full_name": "New Participant"}])
		row = self._row(preview["rows"], self.unknown)
		self.assertEqual(row["status"], "no_user")
		self.assertIsNone(row["full_name"])

	def test_preview_refuses_another_orgs_user(self):
		self._as(self.admin)
		preview = csv_preview(self.course, [{"email": self.outsider, "full_name": "Hidden Name"}])
		row = self._row(preview["rows"], self.outsider)
		self.assertEqual(row["status"], "refused")
		self.assertIsNone(row["full_name"])
		self.assertIsNone(row["user_image"])

	def test_preview_keeps_existing_statuses_for_own_people(self):
		self._as(self.admin)
		preview = csv_preview(self.course, [{"email": self.learner, "full_name": "CSV Learner"}])
		row = self._row(preview["rows"], self.learner)
		self.assertEqual(row["status"], "ready")
		self.assertEqual(row["full_name"], "CSV Learner")

		enroll_students_in_course(self.course, [self.learner])
		preview = csv_preview(self.course, [{"email": self.learner, "full_name": "CSV Learner"}])
		self.assertEqual(self._row(preview["rows"], self.learner)["status"], "enrolled")

	# Import
	# ------

	def test_import_creates_enrolls_and_joins_the_organisation(self):
		self._as(self.admin)
		email = f"csv-created-{self.hash}@example.com"
		result = import_course_participants_csv(self.course, f"email,full_name\n{email},Created One\n")
		self.assertEqual(result["errors"], [])
		self.assertEqual(result["created"], [email])
		self.assertEqual(result["added"], [email])
		self.assertEqual(result["upgraded"], [])

		user = frappe.db.get_value("User", email, ["user_type", "enabled"], as_dict=True)
		self.assertEqual(user.user_type, "Website User")
		self.assertTrue(user.enabled)

		member = frappe.db.get_value(
			"LMS Organisation Member",
			{"member": email, "organisation": self.org_a},
			["role", "active"],
			as_dict=True,
		)
		self.assertEqual(member.role, "Learner")
		self.assertTrue(member.active)
		self.assertTrue(frappe.db.exists("LMS Enrollment", {"course": self.course, "member": email}))

	def test_import_creates_the_new_user_with_their_phone(self):
		self._as(self.admin)
		email = f"csv-phoned-{self.hash}@example.com"
		result = import_course_participants_csv(
			self.course, f"email,full_name,phone\n{email},Phoned One,98765 43210\n"
		)
		self.assertEqual(result["created"], [email])
		self.assertEqual(frappe.db.get_value("User", email, "mobile_no"), "9876543210")

	def test_import_ignores_the_phone_of_known_users(self):
		self._as(self.admin)
		result = import_course_participants_csv(
			self.course, f"email,full_name,phone\n{self.learner},CSV Learner,9876543210\n"
		)
		self.assertEqual(result["created"], [])
		self.assertIn(self.learner, result["added"])
		self.assertIsNone(frappe.db.get_value("User", self.learner, "mobile_no"))

	def test_an_invalid_phone_keeps_the_row_out_of_the_import(self):
		self._as(self.admin)
		email = f"csv-badphone-{self.hash}@example.com"
		result = import_course_participants_csv(
			self.course, f"email,full_name,phone\n{email},Bad Phone,abcdefgh\n"
		)
		self.assertEqual(result["created"], [])
		self.assertFalse(frappe.db.exists("User", email))
		error = self._error_for(result, email)
		self.assertIsNotNone(error)
		self.assertIn("abcdefgh", error["error"])

	def test_an_author_cannot_create_users(self):
		self._as(self.author)
		result = import_course_participants_csv(
			self.course, f"email,full_name\n{self.unknown},Stranger\n{self.learner},CSV Learner\n"
		)
		self.assertEqual(result["created"], [])
		self.assertFalse(frappe.db.exists("User", self.unknown))
		self.assertIn(self.learner, result["added"])
		self.assertEqual(len(result["errors"]), 1)
		self.assertEqual(result["errors"][0]["member"], self.unknown)

	def test_import_refuses_another_orgs_user(self):
		self._as(self.admin)
		result = import_course_participants_csv(self.course, f"email,full_name\n{self.outsider},Outsider\n")
		self.assertEqual(result["created"], [])
		self.assertEqual(result["added"], [])
		self.assertEqual(len(result["errors"]), 1)
		self.assertEqual(result["errors"][0]["member"], self.outsider)
		self.assertFalse(
			frappe.db.exists("LMS Organisation Member", {"member": self.outsider, "organisation": self.org_a})
		)
		self.assertFalse(frappe.db.exists("LMS Enrollment", {"course": self.course, "member": self.outsider}))

	def test_a_failed_creation_rolls_back_the_whole_row(self):
		self._as(self.admin)
		doomed = f"csv-doomed-{self.hash}@example.com"
		sibling = f"csv-sibling-{self.hash}@example.com"
		# The email has no User yet but org_a already counts it, so the row's
		# membership insert hits the controller's duplicate check -- after the
		# User was created. The savepoint has to take the User back with the row.
		frappe.get_doc(
			{
				"doctype": "LMS Organisation Member",
				"organisation": self.org_a,
				"member": doomed,
				"role": "Learner",
				"active": 1,
			}
		).insert(ignore_permissions=True, ignore_links=True)

		result = import_course_participants_csv(
			self.course, f"email,full_name\n{doomed},Doomed\n{sibling},Sibling\n"
		)
		self.assertEqual(result["created"], [sibling])
		self.assertEqual(result["added"], [sibling])
		self.assertEqual(len(result["errors"]), 1)
		self.assertEqual(result["errors"][0]["member"], doomed)
		self.assertFalse(frappe.db.exists("User", doomed))

	def test_import_writes_nothing_when_cap_exceeded(self):
		self._as(self.admin)
		content = "email,full_name\n" + "".join(
			f"bulk{i}-{self.hash}@example.com,User {i}\n" for i in range(MAX_CSV_PARTICIPANTS + 1)
		)
		before = frappe.db.count("User")
		with self.assertRaises(frappe.ValidationError):
			import_course_participants_csv(self.course, content)
		self.assertEqual(frappe.db.count("User"), before)

	def test_duplicate_emails_enroll_once(self):
		self._as(self.admin)
		email = f"csv-twice-{self.hash}@example.com"
		result = import_course_participants_csv(
			self.course, f"email,full_name\n{email},Twice\n{email.upper()},Twice Again\n"
		)
		self.assertEqual(result["created"], [email])
		self.assertEqual(result["added"], [email])
		self.assertEqual(frappe.db.count("LMS Enrollment", {"course": self.course, "member": email}), 1)

	def test_a_disabled_user_is_reported_not_recreated(self):
		email = f"csv-disabled-{self.hash}@example.com"
		# The fixture user is made before the caller becomes the organisation's
		# admin, who may not create a user one at a time.
		self._create_user(email, "CSV", "Disabled", ["LMS Student"])
		frappe.db.set_value("User", email, "enabled", 0)

		with patch.object(branded_mail, "BCC_COPY_TO", ""):
			# The owner's standing copy is switched off: this test is about the
			# import's own report, not about who rides along on its mail.
			self._as(self.admin)
			result = import_course_participants_csv(self.course, f"email,full_name\n{email},Disabled One\n")
		self.assertEqual(result["created"], [])
		error = self._error_for(result, email)
		self.assertIsNotNone(error)
		self.assertIn("disabled", error["error"])

	def test_a_learner_row_carries_no_authority(self):
		self._as(self.admin)
		email = f"csv-plain-{self.hash}@example.com"
		create_participant(email, "Plain One", self.org_a)
		self.assertTrue(
			frappe.db.exists(
				"LMS Organisation Member", {"member": email, "organisation": self.org_a, "active": 1}
			)
		)
		self.assertFalse(is_organisation_admin(email))
		self.assertFalse(is_organisation_supervisor(email))
		self.assertIn(email, administered_learners())

	# Invitation mail
	# ---------------

	def test_invitation_mail_args_shape(self):
		args = invitation_mail_args(self.learner, self.course)
		self.assertEqual(
			sorted(args), ["course_title", "email", "link_valid_till", "participant_name", "site_url"]
		)
		self.assertEqual(args["participant_name"], "CSV Learner")
		self.assertEqual(args["email"], self.learner)
		self.assertEqual(args["course_title"], frappe.db.get_value("LMS Course", self.course, "title"))
		# The expiry the site sets decides between a date and the words for "never".
		self.assertRegex(args["link_valid_till"], r"\d{2}/\d{2}/\d{4}|it does not expire")
		self.assertTrue(args["site_url"].startswith("http"))

	def test_send_uses_the_settings_template(self):
		template = frappe.get_doc(
			{
				"doctype": "Email Template",
				"__newname": f"LMS Participant Invitation {self.hash}",
				"name": f"LMS Participant Invitation {self.hash}",
				"subject": "Enrolled in {{ course_title }}",
				"use_html": 1,
				"response_html": "<p>Dear {{ participant_name | e }},</p>",
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Email Template", template.name, force=1)
		frappe.db.set_single_value("LMS Settings", "participant_invitation_template", template.name)
		self.addCleanup(frappe.db.set_single_value, "LMS Settings", "participant_invitation_template", None)

		# The send now points the setup link at the course page; the stored
		# redirect is redis state, so it is dropped again by hand.
		self.addCleanup(frappe.cache.hdel, "redirect_after_login", self.learner)
		with patch("lms.lms.participant_import.send_branded_mail") as mock_send:
			send_participant_invitations([self.learner], self.course)

		mock_send.assert_called_once()
		call = mock_send.call_args.kwargs
		self.assertEqual(call["recipients"], self.learner)
		self.assertEqual(call["email_template"], template.name)
		self.assertEqual(call["args"]["participant_name"], "CSV Learner")
		self.assertEqual(call["args"]["email"], self.learner)
		self.assertEqual(
			call["args"]["course_title"], frappe.db.get_value("LMS Course", self.course, "title")
		)
		self.assertIn("site_url", call["args"])
		self.assertTrue(call["args"]["setup_link"].startswith("http"))

	def test_fallback_invitation_carries_a_working_setup_link(self):
		"""The plain invitation embeds a one-click setup link whose key frappe accepts.

		The first body sent new participants through "Forgot Password"; with a
		short reset-link expiry that landed them on a form asking for a current
		password they had never set.
		"""
		frappe.db.set_single_value("LMS Settings", "participant_invitation_template", None)
		self.addCleanup(frappe.db.set_single_value, "LMS Settings", "participant_invitation_template", None)

		# The send now points the setup link at the course page; the stored
		# redirect is redis state, so it is dropped again by hand.
		self.addCleanup(frappe.cache.hdel, "redirect_after_login", self.learner)
		with patch("lms.lms.participant_import.send_branded_mail") as mock_send:
			send_participant_invitations([self.learner], self.course)

		mock_send.assert_called_once()
		call = mock_send.call_args.kwargs
		self.assertIn("/update-password?key=", call["message"])
		# The plain message says the learner is signed in and taken to the course.
		self.assertIn("signed in and taken to your course", call["message"])
		key = call["args"]["setup_link"].split("key=")[1]
		self.assertEqual(frappe.db.get_value("User", self.learner, "reset_password_key"), sha256_hash(key))
		self.assertTrue(frappe.db.get_value("User", self.learner, "last_reset_password_key_generated_on"))

	def test_the_setup_link_stores_the_course_redirect_for_update_password(self):
		"""The invitation's link stores the course page as the redirect, and the
		framework hands it back the moment the password is set — then forgets it."""
		redirect_to = "/lms/courses/x"
		link = password_setup_link(self.learner, redirect_to=redirect_to)
		self.addCleanup(frappe.cache.hdel, "redirect_after_login", self.learner)
		self.assertEqual(frappe.cache.hget("redirect_after_login", self.learner), redirect_to)

		# The learner finishes the flow the link opens, staged the way frappe's
		# own auth tests stage it: a request, the cookie manager, the login
		# manager. Both a sign-in and a session row commit, and a commit here
		# would destroy the savepoint the suite's tearDown rolls back to, so the
		# commit is held while the flow runs and the request state it leaves
		# behind is restored afterwards.
		previous_manager = getattr(frappe.local, "login_manager", None)
		previous_session_obj = getattr(frappe.local, "session_obj", None)
		self.addCleanup(setattr, frappe.local, "login_manager", previous_manager)
		self.addCleanup(setattr, frappe.local, "session_obj", previous_session_obj)
		with patch.object(frappe.db, "commit"):
			set_request(path="/random")
			frappe.local.request_ip = "127.0.0.69"
			frappe.local.cookie_manager = CookieManager()
			frappe.local.login_manager = LoginManager()
			returned = update_password(
				new_password="Adequate!Pass1", key=link.rsplit("key=", 1)[-1], logout_all_sessions=1
			)
		frappe.set_user("Administrator")

		self.assertEqual(returned, redirect_to)
		self.assertIsNone(frappe.cache.hget("redirect_after_login", self.learner))

	def test_the_seeded_template_mail_says_the_learner_is_signed_in(self):
		"""The mail a live site really sends is the seeded template rendered: it
		carries the new wording and the day the setup link stops working."""
		template = frappe.get_doc(
			{
				"doctype": "Email Template",
				"__newname": f"LMS Participant Invitation Seeded {self.hash}",
				"subject": SUBJECT,
				"use_html": 1,
				"response_html": BODY,
			}
		).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Email Template", template.name, force=1)
		frappe.db.set_single_value("LMS Settings", "participant_invitation_template", template.name)
		self.addCleanup(frappe.db.set_single_value, "LMS Settings", "participant_invitation_template", None)

		# A date needs an expiry: three days, the setting the sign-in tests use.
		original_expiry = frappe.db.get_single_value(
			"System Settings", "reset_password_link_expiry_duration", cache=False
		)
		frappe.db.set_single_value("System Settings", "reset_password_link_expiry_duration", 3 * 24 * 3600)
		frappe.db.value_cache.clear()
		self.addCleanup(
			frappe.db.set_single_value,
			"System Settings",
			"reset_password_link_expiry_duration",
			original_expiry,
		)
		self.addCleanup(frappe.db.value_cache.clear)
		# The send now points the setup link at the course page; the stored
		# redirect is redis state, so it is dropped again by hand.
		self.addCleanup(frappe.cache.hdel, "redirect_after_login", self.learner)

		send_participant_invitations([self.learner], self.course)

		rows = frappe.get_all("Email Queue Recipient", filters={"recipient": self.learner}, pluck="parent")
		self.assertTrue(rows)
		# The queued message is MIME, quoted-printable: read its HTML parts, not the wire form.
		content = " ".join(
			part.get_content()
			for name in rows
			for part in BytesParser(policy=policy.default)
			.parsebytes((frappe.db.get_value("Email Queue", name, "message") or "").encode())
			.walk()
			if part.get_content_type() == "text/html"
		)
		self.assertIn("signed in and taken to your course", content)
		self.assertRegex(content, r"\d{2}/\d{2}/\d{4}")

	def test_the_invitation_mail_is_not_copied_to_the_owner(self):
		"""The invitation embeds a one-click set-password link - a live credential,
		as with the password-reset mail - so the owner's standing copy stays out."""
		frappe.db.set_single_value("LMS Settings", "participant_invitation_template", None)
		self.addCleanup(frappe.db.set_single_value, "LMS Settings", "participant_invitation_template", None)

		owner_address = f"owner-{self.hash}@example.com"
		# The send now points the setup link at the course page; the stored
		# redirect is redis state, so it is dropped again by hand.
		self.addCleanup(frappe.cache.hdel, "redirect_after_login", self.learner)
		with patch.object(branded_mail, "BCC_COPY_TO", owner_address):
			send_participant_invitations([self.learner], self.course)

		parents = frappe.get_all("Email Queue Recipient", filters={"recipient": self.learner}, pluck="parent")
		self.assertTrue(parents)
		self.assertFalse(
			frappe.db.exists("Email Queue Recipient", {"parent": ("in", parents), "recipient": owner_address})
		)

	def test_send_survives_a_mail_failure(self):
		# Both recipients get a link before their mail is queued; the stored
		# redirects are redis state, so they are dropped again by hand.
		self.addCleanup(frappe.cache.hdel, "redirect_after_login", self.learner)
		self.addCleanup(frappe.cache.hdel, "redirect_after_login", self.admin)
		with patch("lms.lms.participant_import.send_branded_mail") as mock_send:
			mock_send.side_effect = [Exception("smtp down"), None]
			send_participant_invitations([self.learner, self.admin], self.course)
		self.assertEqual(mock_send.call_count, 2)

	def test_seed_patch_is_registered(self):
		app_path = Path(frappe.get_app_path("lms"))
		patches_txt = app_path.joinpath("patches.txt").read_text()
		self.assertIn("lms.patches.v16_0.seed_participant_invitation_template", patches_txt)
		self.assertTrue(
			app_path.joinpath("patches", "v16_0", "seed_participant_invitation_template.py").is_file()
		)

	def test_setup_link_patch_is_registered_after_the_seed(self):
		app_path = Path(frappe.get_app_path("lms"))
		patches_txt = app_path.joinpath("patches.txt").read_text()
		self.assertIn("lms.patches.v16_0.participant_invitation_setup_link", patches_txt)
		self.assertTrue(
			app_path.joinpath("patches", "v16_0", "participant_invitation_setup_link.py").is_file()
		)
		self.assertGreater(
			patches_txt.index("participant_invitation_setup_link"),
			patches_txt.index("seed_participant_invitation_template"),
		)

	def test_signed_in_wording_patch_is_registered(self):
		app_path = Path(frappe.get_app_path("lms"))
		patches_txt = app_path.joinpath("patches.txt").read_text()
		self.assertIn("lms.patches.v16_0.participant_invitation_signed_in_wording", patches_txt)
		self.assertTrue(
			app_path.joinpath("patches", "v16_0", "participant_invitation_signed_in_wording.py").is_file()
		)

	def test_signed_in_wording_patch_rewords_the_seeded_template(self):
		"""Running the patch on a site whose template still holds the old copy
		leaves the seed module's wording in the subject and the body."""
		if frappe.db.exists("Email Template", TEMPLATE_NAME):
			original = frappe.db.get_value(
				"Email Template", TEMPLATE_NAME, ["subject", "response_html"], as_dict=True
			)
			self.addCleanup(
				frappe.db.set_value,
				"Email Template",
				TEMPLATE_NAME,
				{"subject": original.subject, "response_html": original.response_html},
			)
		else:
			frappe.get_doc(
				{
					"doctype": "Email Template",
					"__newname": TEMPLATE_NAME,
					"name": TEMPLATE_NAME,
					"subject": "old subject",
					"use_html": 1,
					"response_html": "old",
				}
			).insert(ignore_permissions=True)
			self.addCleanup(frappe.delete_doc, "Email Template", TEMPLATE_NAME, force=1)

		frappe.db.set_value(
			"Email Template", TEMPLATE_NAME, {"subject": "old subject", "response_html": "old"}
		)

		# The patch commits, and a commit here would destroy the savepoint the
		# suite's tearDown rolls back to; its effect is checked inside the
		# transaction instead.
		with patch.object(frappe.db, "commit"):
			execute()

		self.assertEqual(frappe.db.get_value("Email Template", TEMPLATE_NAME, "subject"), SUBJECT)
		self.assertEqual(frappe.db.get_value("Email Template", TEMPLATE_NAME, "response_html"), BODY)

	def test_the_endpoint_sends_invitations_after_creation(self):
		self._as(self.admin)
		email = f"csv-invited-{self.hash}@example.com"
		with patch("lms.lms.api.send_participant_invitations") as mock_send:
			result = import_course_participants_csv(self.course, f"email,full_name\n{email},Invited One\n")
		self.assertEqual(result["created"], [email])
		mock_send.assert_called_once_with([email], self.course)

	def test_creation_carries_the_throttle_bypass(self):
		self._as(self.admin)
		email = f"csv-throttled-{self.hash}@example.com"
		with patch.object(frappe.db, "get_creation_count", return_value=999):
			created = create_participant(email, "Throttled Bypass", self.org_a)
		self.assertTrue(frappe.db.exists("User", created))
		self.assertFalse(frappe.flags.in_import)
