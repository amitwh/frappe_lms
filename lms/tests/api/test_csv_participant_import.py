# Copyright (c) 2026, Frappe and Contributors
# See license.txt

import frappe

from lms.lms.api import enroll_students_in_course, preview_course_participants_csv
from lms.lms.participant_import import (
	MAX_CSV_BYTES,
	MAX_CSV_PARTICIPANTS,
	create_scope,
	csv_preview,
	parse_participant_csv,
)
from lms.lms.test_helpers import BaseTestUtils


class TestCsvParticipantImport(BaseTestUtils):
	"""The parser and the preview of the course participants CSV import."""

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

	# Parsing
	# -------

	def test_parses_header_email_and_name(self):
		participants, errors = parse_participant_csv(
			"email,full_name,phone\nravi@example.com,Ravi Kumar,9876543210\n"
		)
		self.assertEqual(errors, [])
		self.assertEqual(participants, [{"email": "ravi@example.com", "full_name": "Ravi Kumar"}])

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
