import frappe
from frappe.utils import add_days, today

from lms.lms.test_helpers import BaseTestUtils
from lms.lms.training_record import get_training_record


class TestTrainingRecord(BaseTestUtils):
	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		self.learner = self._create_user(f"rec-{key}@example.com", "Meena", "Das", ["LMS Student"]).name
		self.other = self._create_user(f"oth-{key}@example.com", "Om", "Jain", ["LMS Student"]).name
		self.course = self._create_course(f"Record {key}")
		self.enrollment = frappe.get_doc(
			{"doctype": "LMS Enrollment", "course": self.course.name, "member": self.learner}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_a_learner_reads_their_own_record(self):
		certificate = frappe.get_doc(
			{
				"doctype": "LMS Certificate",
				"member": self.learner,
				"course": self.course.name,
				"issue_date": add_days(today(), -400),
				"published": 1,
			}
		)
		certificate.flags.ignore_mandatory = True
		certificate.insert(ignore_permissions=True)
		certificate.db_set("expiry_date", add_days(today(), -1))

		frappe.set_user(self.learner)
		record = get_training_record()
		self.assertEqual(record["totals"]["courses"], 1)
		self.assertEqual(record["courses"][0]["title"], self.course.title)
		self.assertIsNone(record["courses"][0]["completed_on"])
		self.assertTrue(record["certificates"][0]["expired"])
		self.assertEqual(record["totals"]["valid_certificates"], 0)

	def test_a_stranger_cannot_read_it(self):
		frappe.set_user(self.other)
		self.assertRaises(frappe.PermissionError, get_training_record, self.learner)

	def test_a_moderator_can(self):
		self.assertEqual(get_training_record(self.learner)["full_name"], "Meena Das")
