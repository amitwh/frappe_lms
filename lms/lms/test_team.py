import frappe

from lms.lms.team import get_my_team, reports_of, set_member_manager
from lms.lms.test_helpers import BaseTestUtils
from lms.lms.training_record import get_training_record


class TestTeam(BaseTestUtils):
	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		self.organisation = (
			frappe.get_doc(
				{
					"doctype": "LMS Organisation",
					"organisation_name": f"Team {key}",
					"contact_email": f"team-{key}@example.com",
					"active": 1,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		self.boss, self.worker, self.peer = (
			self._member(f"{who}-{key}@example.com", who) for who in ("boss", "worker", "peer")
		)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _member(self, email, first_name):
		user = self._create_user(email, first_name.title(), "T", ["LMS Student"]).name
		frappe.get_doc(
			{
				"doctype": "LMS Organisation Member",
				"organisation": self.organisation,
				"member": user,
				"role": "Learner",
				"active": 1,
			}
		).insert(ignore_permissions=True)
		return user

	def test_a_manager_sees_their_reports_and_their_records_only(self):
		set_member_manager(self.organisation, self.worker, self.boss)
		frappe.set_user(self.boss)
		self.assertEqual([row["member"] for row in get_my_team()], [self.worker])
		self.assertEqual(get_training_record(self.worker)["member"], self.worker)
		self.assertRaises(frappe.PermissionError, get_training_record, self.peer)

	def test_a_report_does_not_see_their_manager(self):
		set_member_manager(self.organisation, self.worker, self.boss)
		frappe.set_user(self.worker)
		self.assertEqual(get_my_team(), [])
		self.assertRaises(frappe.PermissionError, get_training_record, self.boss)

	def test_a_manager_who_leaves_loses_the_team(self):
		set_member_manager(self.organisation, self.worker, self.boss)
		row = frappe.db.get_value("LMS Organisation Member", {"member": self.boss})
		frappe.db.set_value("LMS Organisation Member", row, "active", 0)
		self.assertEqual(reports_of(self.boss), set())

	def test_loops_and_self_management_are_refused(self):
		set_member_manager(self.organisation, self.worker, self.boss)
		self.assertRaises(
			frappe.ValidationError, set_member_manager, self.organisation, self.boss, self.worker
		)
		self.assertRaises(frappe.ValidationError, set_member_manager, self.organisation, self.boss, self.boss)

	def test_only_an_admin_names_managers(self):
		frappe.set_user(self.peer)
		self.assertRaises(
			frappe.PermissionError, set_member_manager, self.organisation, self.worker, self.peer
		)
