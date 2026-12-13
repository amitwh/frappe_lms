# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt

import frappe

from lms.lms.privacy import ERASED_NAME, erase_learner_data, export_learner_data
from lms.lms.test_helpers import BaseTestUtils


class TestLearnerPrivacy(BaseTestUtils):
	"""The DPDP export and erasure: who may ask, what the export carries, and
	what erasure removes or anonymises."""

	def setUp(self):
		super().setUp()
		hash = frappe.generate_hash(length=8).lower()
		self.learner = self._create_user(
			f"privacy-learner-{hash}@example.com", "Privacy", "Learner", ["LMS Student"]
		).name
		self.other = self._create_user(
			f"privacy-other-{hash}@example.com", "Privacy", "Other", ["LMS Student"]
		).name
		self.moderator = self._create_user(
			f"privacy-mod-{hash}@example.com", "Privacy", "Moderator", ["Moderator"]
		).name
		# User.mobile_no is unique on the site, and this suite's rows survive a
		# run, so the number is derived from the test's own hash.
		self.phone = "919" + "".join(str(int(c, 16) % 10) for c in hash)[:9]
		frappe.db.set_value("User", self.learner, "mobile_no", self.phone)

		self.course = self._create_course(f"Privacy Course {hash}", instructor=self.moderator).name
		self.chapter = self._create_chapter(f"Privacy Chapter {hash}", self.course).name
		self.lesson = self._create_lesson(f"Privacy Lesson {hash}", self.chapter, self.course).name
		self._create_enrollment(self.learner, self.course)
		self.organisation = (
			frappe.get_doc(
				{
					"doctype": "LMS Organisation",
					"organisation_name": f"Privacy Org {hash}",
					"contact_email": f"privacy-org-{hash}@example.com",
					"active": 1,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		frappe.get_doc(
			{
				"doctype": "LMS Organisation Member",
				"organisation": self.organisation,
				"member": self.learner,
				"role": "Learner",
				"active": 1,
			}
		).insert(ignore_permissions=True)

		self.note = frappe.get_doc(
			{
				"doctype": "LMS Lesson Note",
				"lesson": self.lesson,
				"course": self.course,
				"member": self.learner,
				"note": "A private note",
			}
		).insert(ignore_permissions=True)

		frappe.set_user(self.learner)
		self.file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"privacy-{hash}.txt",
				"content": "private upload",
				"is_private": 1,
			}
		).insert(ignore_permissions=True)
		self.course_file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"privacy-course-{hash}.txt",
				"content": "a course asset, not the learner's data",
				"is_private": 1,
				"attached_to_doctype": "LMS Course",
				"attached_to_name": self.course,
			}
		).insert(ignore_permissions=True)
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")

	def test_a_learner_exports_their_own_data(self):
		frappe.set_user(self.learner)
		data = export_learner_data(self.learner)

		self.assertEqual(data["profile"]["name"], self.learner)
		self.assertEqual(data["profile"]["mobile_no"], self.phone)
		self.assertEqual(len(data["enrollments"]), 1)
		self.assertEqual(data["enrollments"][0]["course"], self.course)
		self.assertEqual(len(data["notes"]), 1)
		self.assertEqual(data["notes"][0]["note"], "A private note")
		# Both uploads are listed: the export is everything they own, even the
		# file that belongs to authored content and therefore survives erasure.
		self.assertEqual(len(data["files"]), 2)
		self.assertTrue(data["profile"]["creation"])

	def test_another_learner_cannot_export(self):
		frappe.set_user(self.other)
		with self.assertRaises(frappe.PermissionError):
			export_learner_data(self.learner)

	def test_a_moderator_exports_any_learner(self):
		frappe.set_user(self.moderator)
		data = export_learner_data(self.learner)
		self.assertEqual(data["profile"]["name"], self.learner)

	def test_a_learner_cannot_erase(self):
		frappe.set_user(self.learner)
		with self.assertRaises(frappe.PermissionError):
			erase_learner_data(self.learner, "ERASE")

	def test_erasure_needs_the_word(self):
		frappe.set_user(self.moderator)
		with self.assertRaises(frappe.ValidationError):
			erase_learner_data(self.learner, "yes")

	def test_erasure_anonymises_the_account_and_deletes_what_they_wrote(self):
		frappe.set_user(self.moderator)
		result = erase_learner_data(self.learner, "ERASE")

		self.assertTrue(result["disabled"])
		self.assertFalse(frappe.db.exists("LMS Lesson Note", self.note.name))
		self.assertFalse(frappe.db.exists("File", self.file.name))
		# A file the learner uploaded but that belongs to authored content stays:
		# it is the course's asset, not their personal data.
		self.assertTrue(frappe.db.exists("File", self.course_file.name))

		user = frappe.db.get_value(
			"User", self.learner, ["enabled", "full_name", "first_name", "mobile_no"], as_dict=True
		)
		self.assertEqual(user.enabled, 0)
		self.assertEqual(user.full_name, ERASED_NAME)
		self.assertEqual(user.first_name, ERASED_NAME)
		self.assertFalse(user.mobile_no)

		# The training record stays, under the erased name.
		self.assertTrue(frappe.db.exists("LMS Enrollment", {"member": self.learner, "course": self.course}))
		self.assertEqual(
			frappe.db.get_value(
				"LMS Enrollment", {"member": self.learner, "course": self.course}, "member_name"
			),
			ERASED_NAME,
		)
		self.assertEqual(
			frappe.db.get_value(
				"LMS Organisation Member",
				{"member": self.learner, "organisation": self.organisation},
				"member_name",
			),
			ERASED_NAME,
		)
		self.assertIsNone(frappe.db.get_value("User", self.learner, "lms_organisation"))
		self.assertTrue(
			frappe.db.exists(
				"Activity Log",
				{"subject": ("like", "%Learner data erased%"), "user": self.moderator},
			)
		)
