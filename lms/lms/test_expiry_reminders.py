from unittest.mock import patch

import frappe
from frappe.utils import add_days, getdate, today

from lms.lms import nudges
from lms.lms.test_helpers import BaseTestUtils


class TestExpiryReminders(BaseTestUtils):
	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		self.member = self._create_user(f"expiry-{key}@example.com", "Ravi", "Kumar", ["LMS Student"]).name
		self.organisation = (
			frappe.get_doc(
				{
					"doctype": "LMS Organisation",
					"organisation_name": f"Expiry {key}",
					"contact_email": f"training-{key}@example.com",
					"active": 1,
					"nudge_expiring_certificates": 1,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		frappe.get_doc(
			{
				"doctype": "LMS Organisation Member",
				"organisation": self.organisation,
				"member": self.member,
				"role": "Learner",
				"active": 1,
			}
		).insert(ignore_permissions=True)
		self.course = self._create_course(f"Expiry {key}").name
		frappe.get_doc({"doctype": "LMS Enrollment", "member": self.member, "course": self.course}).insert(
			ignore_permissions=True
		)

	def _certificate(self, expires_in):
		doc = frappe.get_doc(
			{
				"doctype": "LMS Certificate",
				"member": self.member,
				"course": self.course,
				"issue_date": add_days(today(), -300),
				"published": 1,
			}
		)
		doc.flags.ignore_mandatory = True
		doc.insert(ignore_permissions=True)
		doc.db_set("expiry_date", add_days(today(), expires_in))
		return doc

	def _run(self):
		settings = frappe._dict(organisation_name="Expiry")
		with patch.object(nudges, "send_branded_mail") as mail:
			nudges._remind_expiring(self.organisation, settings)
		return mail

	def test_stages(self):
		now = getdate()
		for days, stage in (
			(31, None),
			(30, "30"),
			(8, "30"),
			(7, "7"),
			(0, "7"),
			(-1, "expired"),
			(-31, None),
		):
			self.assertEqual(nudges.expiry_stage(add_days(now, days), now), stage, days)

	def test_a_learner_is_told_once_per_stage(self):
		certificate = self._certificate(expires_in=20)
		first = self._run()
		self.assertEqual(first.call_count, 1)
		self.assertEqual(first.call_args.kwargs["recipients"], [self.member])
		self.assertIn("expires on", first.call_args.kwargs["subject"])
		self.assertEqual(self._run().call_count, 0)

		certificate.db_set("expiry_date", add_days(today(), 5))
		self.assertEqual(self._run().call_count, 1)

	def test_a_renewed_certificate_is_not_chased(self):
		self._certificate(expires_in=5)
		renewal = frappe.get_doc(
			{
				"doctype": "LMS Certificate",
				"member": self.member,
				"course": self.course,
				"issue_date": today(),
				"published": 1,
			}
		)
		renewal.flags.ignore_validate = True
		renewal.db_insert()
		self.assertEqual(self._run().call_count, 0)

	def test_saving_the_other_switches_leaves_this_one(self):
		nudges.set_organisation_nudges(self.organisation, 0, 2, 0, 7, 0)
		self.assertEqual(
			frappe.db.get_value("LMS Organisation", self.organisation, "nudge_expiring_certificates"), 1
		)
