# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt

from datetime import datetime, time
from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from lms.lms.permissions import whatsapp_message_query_conditions
from lms.lms.test_helpers import BaseTestUtils
from lms.lms.whatsapp import (
	flush_outbox,
	preview_notice,
	queue_session_reminders,
	send_notice,
	send_sign_in_link,
	whatsapp_recipient,
)


def _free_number() -> str:
	"""An unused 12-digit Indian number: User.mobile_no is unique on the site."""
	rng = __import__("random").SystemRandom()
	for _ in range(50):
		number = "91" + str(rng.randrange(10**9, 10**10))
		if not frappe.db.exists("User", {"mobile_no": number}):
			return number
	raise AssertionError("Could not find a free test number")


class TestWhatsApp(BaseTestUtils):
	"""The recipient rule, the notice queue, the flush job and session
	reminders. Nothing here talks to a phone: the gateway call and the mailer
	are replaced."""

	def setUp(self):
		super().setUp()
		hash = frappe.generate_hash(length=8).lower()
		self.instructor = self._create_user(
			f"wa-instructor-{hash}@example.com", "Wa", "Instructor", ["Moderator"]
		).name
		self.learner = self._create_user(
			f"wa-learner-{hash}@example.com", "Wa", "Learner", ["LMS Student"]
		).name
		self.opted_out = self._create_user(
			f"wa-opted-{hash}@example.com", "Wa", "Opted", ["LMS Student"]
		).name
		self.disabled = self._create_user(
			f"wa-disabled-{hash}@example.com", "Wa", "Disabled", ["LMS Student"]
		).name
		frappe.db.set_value("User", self.disabled, "enabled", 0)
		self.course = self._create_course(f"WhatsApp Course {hash}", instructor=self.instructor).name
		frappe.db.set_value("LMS Course", self.course, "published", 1)
		self._create_enrollment(self.learner, self.course)
		self._create_enrollment(self.opted_out, self.course)
		self._create_enrollment(self.disabled, self.course)

		self.organisation = (
			frappe.get_doc(
				{
					"doctype": "LMS Organisation",
					"organisation_name": f"WhatsApp Org {hash}",
					"contact_email": f"wa-org-{hash}@example.com",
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

		self.phone = _free_number()
		frappe.db.set_value("User", self.learner, "mobile_no", self.phone)
		frappe.db.set_value("User", self.opted_out, "mobile_no", _free_number())
		frappe.db.set_value("User", self.opted_out, "whatsapp_opt_out", 1)

	def _as(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def test_the_outbox_is_scoped_to_the_callers_organisation(self):
		# A learner has no organisation role, so no outbox row is theirs.
		self.assertEqual(whatsapp_message_query_conditions(self.learner), "1 = 0")
		# Site staff read every organisation's.
		self.assertEqual(whatsapp_message_query_conditions(self.instructor), "")

	def test_the_recipient_rule(self):
		phone, reason = whatsapp_recipient(self.learner, course=self.course)
		self.assertEqual(phone, self.phone)
		self.assertIsNone(reason)

		phone, reason = whatsapp_recipient(self.opted_out, course=self.course)
		self.assertIsNone(phone)
		self.assertIn("opted out", reason)

		frappe.db.set_value("User", self.learner, "mobile_no", None)
		phone, reason = whatsapp_recipient(self.learner, course=self.course)
		self.assertIsNone(phone)
		self.assertIn("phone number", reason)

	def test_a_sign_in_link_is_sent_and_never_stored(self):
		self._as(self.instructor)
		with (
			patch("lms.lms.whatsapp.channel_enabled", return_value=True),
			patch("lms.lms.whatsapp.send_text", return_value="gw-link"),
			patch("lms.lms.whatsapp._wait_for_spacing"),
		):
			result = send_sign_in_link(self.organisation, self.learner)

		self.assertTrue(result["sent"])
		row = frappe.get_last_doc(
			"LMS WhatsApp Message",
			filters={"member": self.learner, "kind": "Sign-in link"},
		)
		self.assertEqual(row.status, "Sent")
		self.assertEqual(row.gateway_id, "gw-link")
		# The credential is never written down, not even on a success row.
		self.assertFalse(row.body)

	def test_a_learner_cannot_send_their_own_sign_in_link(self):
		self._as(self.learner)
		with self.assertRaises(frappe.PermissionError):
			send_sign_in_link(self.organisation, self.learner)

	def test_the_preview_counts_without_writing(self):
		self._as(self.instructor)
		with patch("lms.lms.whatsapp.channel_enabled", return_value=True):
			result = preview_notice(self.course)

		self.assertEqual(result["recipients"], 1)
		self.assertEqual(result["skipped"], {"the account is off": 1, "they opted out": 1})
		self.assertFalse(frappe.db.exists("LMS WhatsApp Message", {"course": self.course}))

	def test_a_notice_queues_one_row_per_eligible_learner(self):
		self._as(self.instructor)
		with patch("lms.lms.whatsapp.channel_enabled", return_value=True):
			result = send_notice(self.course, "The session moves to 10:00.", include_link=0)

		self.assertEqual(result["queued"], 1)
		self.assertEqual(result["skipped"], {"the account is off": 1, "they opted out": 1})
		rows = frappe.get_all(
			"LMS WhatsApp Message",
			filters={"course": self.course, "kind": "Notice"},
			fields=["member", "status", "body", "error"],
		)
		self.assertEqual({row.member: row.status for row in rows}[self.learner], "Queued")
		self.assertEqual({row.member: row.status for row in rows}[self.opted_out], "Not sent")
		body = next(row.body for row in rows if row.member == self.learner)
		self.assertTrue(body.endswith("Reply STOP to stop these messages."))

	def test_a_notice_with_the_channel_off_is_recorded_as_not_sent(self):
		self._as(self.instructor)
		with patch("lms.lms.whatsapp.channel_enabled", return_value=False):
			result = send_notice(self.course, "Hello", include_link=0)

		self.assertEqual(result["queued"], 0)
		self.assertTrue(
			frappe.db.exists(
				"LMS WhatsApp Message",
				{"course": self.course, "member": self.learner, "status": "Not sent"},
			)
		)

	def test_the_flush_sends_a_queued_row_once(self):
		frappe.get_doc(
			{
				"doctype": "LMS WhatsApp Message",
				"member": self.learner,
				"member_name": "Wa Learner",
				"phone": self.phone,
				"kind": "Notice",
				"course": self.course,
				"body": "Hello",
				"status": "Queued",
			}
		).insert(ignore_permissions=True)

		with (
			patch("lms.lms.whatsapp.channel_enabled", return_value=True),
			patch("lms.lms.whatsapp.send_text", return_value="gw-1") as send,
			patch(
				"lms.lms.whatsapp.now_datetime",
				return_value=datetime.combine(datetime.strptime(nowdate(), "%Y-%m-%d").date(), time(10, 0)),
			),
			patch("lms.lms.whatsapp._wait_for_spacing"),
			patch("lms.lms.whatsapp._sent_today", return_value=0),
		):
			result = flush_outbox()

		self.assertEqual(result["sent"], 1)
		send.assert_called_once_with(self.phone, "Hello")
		row = frappe.get_last_doc("LMS WhatsApp Message", filters={"member": self.learner})
		self.assertEqual(row.status, "Sent")
		self.assertEqual(row.gateway_id, "gw-1")

	def test_a_reminder_is_not_sent_after_its_session_started(self):
		course = frappe.get_doc("LMS Course", self.course)
		course.append(
			"sessions",
			{
				"session_date": nowdate(),
				"start_time": "09:30:00",
				"end_time": "11:00:00",
				"title": "Morning session",
				"mode": "Online",
			},
		)
		course.save(ignore_permissions=True)
		session = frappe.get_doc("LMS Course", self.course).sessions[0]
		frappe.get_doc(
			{
				"doctype": "LMS WhatsApp Message",
				"member": self.learner,
				"member_name": "Wa Learner",
				"phone": self.phone,
				"kind": "Session reminder",
				"course": self.course,
				"session_date": nowdate(),
				"session_id": session.session_id,
				"body": "A reminder",
				"status": "Queued",
			}
		).insert(ignore_permissions=True)

		now = datetime.combine(datetime.strptime(nowdate(), "%Y-%m-%d").date(), time(10, 0))
		with (
			patch("lms.lms.whatsapp.channel_enabled", return_value=True),
			patch("lms.lms.whatsapp.send_text") as send,
			patch("lms.lms.whatsapp.now_datetime", return_value=now),
			patch("lms.lms.whatsapp._wait_for_spacing"),
			patch("lms.lms.whatsapp._sent_today", return_value=0),
		):
			result = flush_outbox()

		self.assertEqual(result["sent"], 0)
		send.assert_not_called()
		row = frappe.get_last_doc("LMS WhatsApp Message", filters={"member": self.learner})
		self.assertEqual(row.status, "Not sent")
		self.assertIn("passed", row.error)

	def test_a_session_reminder_is_queued_and_mailed_once(self):
		now = datetime.combine(datetime.strptime(nowdate(), "%Y-%m-%d").date(), time(18, 0))
		tomorrow = add_days(now.date(), 1)
		course = frappe.get_doc("LMS Course", self.course)
		course.append(
			"sessions",
			{
				"session_date": tomorrow,
				"start_time": "09:30:00",
				"end_time": "11:00:00",
				"title": "Formwork basics",
				"mode": "Online",
				"venue": "https://meet.example.com/x",
			},
		)
		course.session_reminder_evening = "18:00:00"
		course.save(ignore_permissions=True)

		with (
			patch("lms.lms.whatsapp.channel_enabled", return_value=True),
			patch("lms.lms.whatsapp.send_branded_mail") as mail,
		):
			first = queue_session_reminders(now=now)
			second = queue_session_reminders(now=now)

		self.assertEqual(first["queued"], 1)
		self.assertEqual(first["emailed"], 2)
		self.assertEqual(second["queued"], 0)
		self.assertEqual(second["emailed"], 0)
		self.assertEqual(
			frappe.db.count(
				"LMS WhatsApp Message",
				{
					"course": self.course,
					"kind": "Session reminder",
					"channel": "WhatsApp",
					"status": "Queued",
				},
			),
			1,
		)
		# The opted-out learner still gets a row, marked Not sent, so the sender
		# can see who was left out.
		self.assertEqual(
			frappe.db.count(
				"LMS WhatsApp Message",
				{
					"course": self.course,
					"kind": "Session reminder",
					"channel": "WhatsApp",
					"status": "Not sent",
				},
			),
			1,
		)
		self.assertEqual(
			frappe.db.count(
				"LMS WhatsApp Message",
				{"course": self.course, "kind": "Session reminder", "channel": "Email"},
			),
			2,
		)
		mail.assert_called()
