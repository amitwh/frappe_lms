# Copyright (c) 2026, Frappe and Contributors
# See license.txt

import frappe
from frappe import _
from frappe.utils import add_days, add_months, formatdate, get_url, getdate, nowdate

from lms.lms.doctype.lms_certificate.lms_certificate import get_default_certificate_template
from lms.lms.downloads import EXCEL_MARK
from lms.lms.organisation_certificates import (
	export_organisation_records,
	issue_organisation_certificates,
)
from lms.lms.test_helpers import BaseTestUtils


class TestOrganisationCertificatesApi(BaseTestUtils):
	"""The bulk issue and the training-record export behind an organisation's
	certificates: who may run them, what the issue certifies and skips, and
	what the exported file holds."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.hash = hash

		cls.admin = cls._create_user(
			f"oc-admin-{hash}@example.com", "Bulk", "Admin", ["LMS Organisation Admin"]
		).name
		cls.other_admin = cls._create_user(
			f"oc-other-{hash}@example.com", "Bulk", "Other", ["LMS Organisation Admin"]
		).name
		cls.moderator = cls._create_user(f"oc-mod-{hash}@example.com", "Bulk", "Mod", ["Moderator"]).name
		cls.outsider = cls._create_user(f"oc-out-{hash}@example.com", "Bulk", "Out", ["LMS Student"]).name

		cls.org = cls._create_organisation(f"OcOrg-{hash}")
		cls.other_org = cls._create_organisation(f"OcOther-{hash}")
		cls.org_name = frappe.db.get_value("LMS Organisation", cls.org, "organisation_name")
		cls._add_member(cls.org, cls.admin, "Admin")
		cls._add_member(cls.other_org, cls.other_admin, "Admin")

		cls.instructor = cls._create_user(
			f"oc-instructor-{hash}@example.com", "Bulk", "Instructor", ["Course Creator"]
		).name
		cls.course = cls._course(f"Oc Course {hash}", organisation=cls.org, certifiable=True)
		cls.other_course = cls._course(f"Oc Other Course {hash}", organisation=cls.other_org)
		cls.export_course = cls._course(f"Oc Export Course {hash}", organisation=cls.org)

		cls.chapter = cls._create_chapter(f"Oc Chapter {hash}", cls.course)
		cls._create_chapter_reference(cls.course, cls.chapter.name)
		cls.lesson = cls._create_lesson(f"Oc Lesson {hash}", cls.chapter.name, cls.course)
		cls._create_lesson_reference(cls.chapter.name, cls.lesson.name)

		cls.finished = cls._create_user(
			f"oc-done-{hash}@example.com", "Done", "Learner", ["LMS Student"]
		).name
		cls.pending = cls._create_user(f"oc-wip-{hash}@example.com", "Wip", "Learner", ["LMS Student"]).name
		cls.certified = cls._create_user(
			f"oc-cert-{hash}@example.com", "Cert", "Learner", ["LMS Student"]
		).name
		for member in (cls.finished, cls.pending, cls.certified):
			cls._add_member(cls.org, member, "Learner")
			cls._create_enrollment(member, cls.course)
		cls._create_lesson_progress(cls.finished, cls.course, cls.lesson.name)
		cls._create_lesson_progress(cls.certified, cls.course, cls.lesson.name)

	def tearDown(self):
		frappe.response.result = None
		frappe.response.update(filename=None, filecontent=None, doctype=None, type=None)
		super().tearDown()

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
	def _course(cls, title, organisation, certifiable=False):
		course = cls._create_course(title=title, instructor=cls.instructor)
		frappe.db.set_value(
			"LMS Course",
			course.name,
			{"organisation": organisation, "enable_certification": certifiable},
		)
		return course.name

	@classmethod
	def _certificate(cls, member, course=None, **fields):
		payload = {
			"doctype": "LMS Certificate",
			"member": member,
			"course": course or cls.course,
			"issue_date": nowdate(),
			"template": get_default_certificate_template(),
		}
		payload.update(fields)
		# nosemgrep: lms-unjustified-ignore-permissions - seeding the rows the rules under test are measured against
		return frappe.get_doc(payload).insert(ignore_permissions=True)

	# The bulk issue
	# --------------

	def test_the_bulk_issue_certifies_the_finished_and_skips_the_rest(self):
		pre = self._certificate(self.certified)
		frappe.db.set_value("LMS Course", self.course, "certificate_validity_months", 12)

		frappe.set_user(self.admin)
		result = issue_organisation_certificates(self.org, self.course)

		self.assertEqual(result, {"issued": 1, "skipped": 2})
		self.assertTrue(frappe.db.exists("LMS Certificate", {"member": self.finished, "course": self.course}))
		# The one who was certified keeps only the certificate they already held.
		self.assertEqual(
			frappe.get_all(
				"LMS Certificate", filters={"member": self.certified, "course": self.course}, pluck="name"
			),
			[pre.name],
		)
		self.assertFalse(frappe.db.exists("LMS Certificate", {"member": self.pending, "course": self.course}))

	def test_the_issued_certificate_expires_as_the_course_promises(self):
		frappe.db.set_value("LMS Course", self.course, "certificate_validity_months", 12)

		frappe.set_user(self.admin)
		issue_organisation_certificates(self.org, self.course)

		name = frappe.db.get_value("LMS Certificate", {"member": self.finished, "course": self.course})
		self.assertEqual(
			getdate(frappe.db.get_value("LMS Certificate", name, "expiry_date")),
			add_months(getdate(nowdate()), 12),
		)

	def test_the_bulk_issue_leaves_one_activity_log_row(self):
		self._certificate(self.certified)
		frappe.set_user(self.admin)
		issue_organisation_certificates(self.org, self.course)

		subject = _("Issued {0} certificates for {1} ({2})").format(
			1, frappe.db.get_value("LMS Course", self.course, "title"), self.org_name
		)
		self.assertEqual(frappe.db.count("Activity Log", {"user": self.admin, "subject": subject}), 1)

	def test_the_bulk_issue_is_refused_to_an_outsider(self):
		frappe.set_user(self.outsider)
		with self.assertRaises(frappe.PermissionError):
			issue_organisation_certificates(self.org, self.course)
		self.assertFalse(
			frappe.db.exists("LMS Certificate", {"member": self.finished, "course": self.course})
		)

	def test_the_bulk_issue_refuses_a_course_of_another_organisation(self):
		frappe.set_user(self.admin)
		with self.assertRaises(frappe.PermissionError):
			issue_organisation_certificates(self.other_org, self.other_course)

		# A Moderator passes the course's dashboard gate, so the belonging
		# check is what refuses the run.
		frappe.set_user(self.moderator)
		with self.assertRaises(frappe.ValidationError):
			issue_organisation_certificates(self.org, self.other_course)

	# The export
	# ----------

	def _export_certificates(self):
		"""One certificate per status, one member each, ordered by member name.
		The windows are relative to today, so the run does not rot as the year
		turns: Ay beyond the 90-day window, Bee inside it, Cee past it, Dee with
		no expiry at all."""
		today = getdate()
		cases = (
			("Ay", today, add_days(today, 91), 0),
			("Bee", today, add_days(today, 30), 0),
			("Cee", add_days(today, -190), add_days(today, -1), 0),
			("Dee", today, None, 1),
		)
		for last_name, issue, expiry, published in cases:
			member = self._create_user(
				f"oc-export-{last_name.lower()}-{self.hash}@example.com",
				"Export",
				last_name,
				["LMS Student"],
			).name
			self._add_member(self.org, member, "Learner")
			self._create_enrollment(member, self.export_course)
			self._certificate(
				member, self.export_course, issue_date=issue, expiry_date=expiry, published=published
			)

	def _expected_row(self, member_name, issued, expires, status, published):
		return [
			member_name,
			frappe.db.get_value("LMS Course", self.export_course, "title"),
			formatdate(issued, "dd/MM/yyyy"),
			formatdate(expires, "dd/MM/yyyy"),
			status,
			f"{get_url().rstrip('/')}/lms/certificates/verify",
			# The code is printed on the certificate, so a filed record can be checked.
			frappe.db.get_value(
				"LMS Certificate", {"organisation": self.org, "member_name": member_name}, "verification_code"
			),
			published,
		]

	def test_the_export_answers_csv_with_the_header_and_one_row_per_certificate(self):
		self._export_certificates()
		frappe.set_user(self.admin)
		export_organisation_records(self.org, "csv")

		result = frappe.response.result
		self.assertTrue(result.startswith(EXCEL_MARK))
		self.assertEqual(frappe.response.type, "csv")
		self.assertEqual(frappe.response.doctype, f"{self.org_name}-certificates.csv")
		self.assertEqual(
			result[len(EXCEL_MARK) :].splitlines(),
			[
				'"Member","Course","Issued on","Expires on","Status","Verification link","Verification code","Published"',
				self._expected_csv_line("Export Ay", nowdate(), add_days(nowdate(), 91), "Valid", "No"),
				self._expected_csv_line(
					"Export Bee", nowdate(), add_days(nowdate(), 30), "Expiring within 90 days", "No"
				),
				self._expected_csv_line(
					"Export Cee", add_days(nowdate(), -190), add_days(nowdate(), -1), "Expired", "No"
				),
				self._expected_csv_line("Export Dee", nowdate(), None, "No expiry", "Yes"),
			],
		)

	def _expected_csv_line(self, member_name, issued, expires, status, published):
		"""The one CSV line the export writes for a member's certificate, quotes and all."""
		cells = self._expected_row(member_name, issued, expires, status, published)
		return ",".join(f'"{cell}"' for cell in cells)

	def test_the_export_answers_xlsx_as_a_binary_attachment(self):
		self._export_certificates()
		frappe.set_user(self.admin)
		export_organisation_records(self.org, "xlsx")

		self.assertEqual(frappe.response.type, "binary")
		self.assertEqual(frappe.response.filename, f"{self.org_name}-certificates.xlsx")
		# An xlsx file is a zip archive.
		self.assertEqual(bytes(frappe.response.filecontent)[:2], b"PK")

	def test_the_export_names_an_organisation_that_does_not_exist(self):
		frappe.set_user(self.moderator)
		with self.assertRaises(frappe.ValidationError):
			export_organisation_records("No Such Organisation")

	def test_the_export_is_refused_without_an_organisation_role(self):
		self._export_certificates()
		frappe.set_user(self.outsider)
		with self.assertRaises(frappe.PermissionError):
			export_organisation_records(self.org)

		# Another organisation's Admin is no reader of this one's records.
		frappe.set_user(self.other_admin)
		with self.assertRaises(frappe.PermissionError):
			export_organisation_records(self.org)

	def test_the_export_refuses_a_format_it_does_not_speak(self):
		frappe.set_user(self.admin)
		with self.assertRaises(frappe.ValidationError):
			export_organisation_records(self.org, "pdf")
