from unittest.mock import patch

import frappe
from frappe.utils import add_days, today

from lms.lms import waitlist
from lms.lms.test_helpers import BaseTestUtils


class TestWaitlist(BaseTestUtils):
	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		self.users = [
			self._create_user(f"wl{i}-{key}@example.com", "Wait", str(i), ["LMS Student"]).name
			for i in range(3)
		]
		self.batch = frappe.get_doc(
			{
				"doctype": "LMS Batch",
				"title": f"Full {key}",
				"description": "d",
				"batch_details": "d",
				"start_date": add_days(today(), 10),
				"end_date": add_days(today(), 12),
				"start_time": "09:00:00",
				"end_time": "17:00:00",
				"published": 1,
				"seat_count": 1,
				"timezone": "Asia/Kolkata",
			}
		)
		self.batch.flags.ignore_mandatory = True
		self.batch.flags.ignore_validate = True
		self.batch.insert(ignore_permissions=True)
		self.seat = frappe.get_doc(
			{"doctype": "LMS Batch Enrollment", "batch": self.batch.name, "member": self.users[0]}
		)
		self.seat.flags.ignore_validate = True
		self.seat.db_insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _join(self, user):
		frappe.set_user(user)
		try:
			return waitlist.join_waitlist(self.batch.name)
		finally:
			frappe.set_user("Administrator")

	def _offer(self):
		with patch.object(waitlist, "send_branded_mail") as mail:
			waitlist.offer_free_seats()
		return [call.kwargs["recipients"][0] for call in mail.call_args_list]

	def test_people_queue_in_order_and_only_once(self):
		self.assertEqual(self._join(self.users[1])["position"], 1)
		self.assertEqual(self._join(self.users[2])["position"], 2)
		self.assertEqual(self._join(self.users[1])["position"], 1)
		self.assertEqual(self._offer(), [])

	def test_a_freed_seat_is_offered_to_the_first_and_not_twice(self):
		self._join(self.users[1])
		self._join(self.users[2])
		frappe.db.delete("LMS Batch Enrollment", {"name": self.seat.name})
		self.assertEqual(self._offer(), [self.users[1]])
		self.assertEqual(self._offer(), [])

	def test_a_batch_with_seats_cannot_be_queued_for(self):
		frappe.db.delete("LMS Batch Enrollment", {"name": self.seat.name})
		self.assertRaises(frappe.ValidationError, self._join, self.users[1])
