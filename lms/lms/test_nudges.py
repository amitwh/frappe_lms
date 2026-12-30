# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""The scheduled nudges and the weekly digest: who is mailed, when, and who decides.

No mail leaves the site: `frappe.sendmail` is patched, and only the queue calls,
their recipients and the `LMS Nudge` rows are checked.
"""

from email import policy
from email.parser import BytesParser
from unittest.mock import patch

import frappe
from frappe import _
from frappe.exceptions import FrappeTypeError
from frappe.utils import add_days, now_datetime

from lms.lms.branded_mail import BCC_COPY_TO, app_name
from lms.lms.nudges import send_nudges, send_weekly_digest, set_organisation_nudges
from lms.lms.organisation_members import get_organisation_members
from lms.lms.sign_in import _cache_key
from lms.lms.test_helpers import BaseTestUtils


class TestNudges(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.hash = hash
		cls.organisation_name = f"NudgeOrg-{hash}"
		cls.course_title = f"Nudge Course {hash}"
		cls.lesson_title = f"Nudge Lesson {hash}"

		cls.org_admin = cls._staff("admin", "Admin", ["LMS Organisation Admin"])
		cls.org_admin_2 = cls._staff("admin2", "Second", ["LMS Organisation Admin"])
		cls.supervisor = cls._staff("super", "Super", ["LMS Organisation Supervisor"])
		cls.moderator = cls._staff("mod", "Mod", ["Moderator"])
		cls.outsider = cls._staff("out", "Out", ["LMS Student"])

		cls.organisation = cls._create_organisation(cls.organisation_name)
		cls.course = cls._organisation_course(cls.course_title)
		cls.lesson = cls._one_lesson()

		# People who never signed in: the never-signed-in candidates, and the staff.
		cls.learner = cls._never_signed_in("learner", joined_days_ago=5)
		cls.fresh_learner = cls._never_signed_in("fresh", joined_days_ago=1)
		cls.disabled_learner = cls._never_signed_in("off", joined_days_ago=5, enabled=False)
		cls._add_member(cls.organisation, cls.org_admin, "Admin")
		cls._add_member(cls.organisation, cls.org_admin_2, "Admin")
		cls._add_member(cls.organisation, cls.supervisor, "Supervisor")

		# People who took lessons: they signed in, so the never-signed-in nudge
		# must leave them alone and only the stalled nudge may look at them.
		cls.stalled_learner, cls.stalled_enrollment = cls._course_member("stalled", idle_days=20)
		cls.active_learner, cls.active_enrollment = cls._course_member("active", idle_days=1)
		cls.finished_learner, cls.finished_enrollment = cls._course_member(
			"done", idle_days=20, finished=True
		)

		cls.members = (
			cls.org_admin,
			cls.org_admin_2,
			cls.supervisor,
			cls.moderator,
			cls.outsider,
			cls.learner,
			cls.fresh_learner,
			cls.disabled_learner,
			cls.stalled_learner,
			cls.active_learner,
			cls.finished_learner,
		)

	@classmethod
	def _staff(cls, label, first_name, roles):
		email = f"nudge-{label}-{cls.hash}@example.com"
		return cls._create_user(email, f"Nudge {first_name}", label.title(), list(roles)).name

	@classmethod
	def _never_signed_in(cls, label, joined_days_ago, enabled=True):
		user = cls._staff(label, label.title(), ["LMS Student"])
		if not enabled:
			frappe.db.set_value("User", user, "enabled", 0)
		membership = cls._add_member(cls.organisation, user, "Learner")
		frappe.db.set_value(
			"LMS Organisation Member", membership.name, "creation", add_days(now_datetime(), -joined_days_ago)
		)
		return user

	@classmethod
	def _course_member(cls, label, idle_days, finished=False):
		user = cls._staff(label, label.title(), ["LMS Student"])
		cls._add_member(cls.organisation, user, "Learner")
		frappe.db.set_value("User", user, "last_login", add_days(now_datetime(), -1))
		enrollment = cls._create_enrollment(user, cls.course).name
		frappe.db.set_value("LMS Enrollment", enrollment, "creation", add_days(now_datetime(), -idle_days))
		if finished or label == "active":
			progress = cls._create_lesson_progress(user, cls.course, cls.lesson).name
			at = add_days(now_datetime(), -idle_days)
			frappe.db.set_value("LMS Course Progress", progress, {"creation": at, "modified": at})
		return user, enrollment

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
	def _add_member(cls, organisation, member, role="Learner"):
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
	def _organisation_course(cls, title):
		course = cls._create_course(title=title, instructor=cls.moderator).name
		frappe.db.set_value("LMS Course", course, {"published": 0, "organisation": cls.organisation})
		return course

	@classmethod
	def _one_lesson(cls):
		chapter = cls._create_chapter(f"Nudge Chapter {cls.hash}", cls.course).name
		cls._create_chapter_reference(cls.course, chapter)
		lesson = cls._create_lesson(cls.lesson_title, chapter, cls.course).name
		cls._create_lesson_reference(chapter, lesson)
		return lesson

	def setUp(self):
		super().setUp()
		# Redis outlives the savepoint rollback: a reminder claimed by an earlier test
		# must not refuse this one's send, and vice versa.
		frappe.cache.delete_keys("lms:progress_reminder:*")
		for member in self.members:
			frappe.cache.delete_value(_cache_key(member))
		# The jobs walk every organisation on the site. Another one left switched on —
		# rehearsal data on this shared test site was — answers in the counts below, so
		# for the length of this transaction the test's organisation is the only one
		# that can mail.
		frappe.db.set_value(
			"LMS Organisation",
			{"name": ("!=", self.organisation)},
			{"nudge_never_signed_in": 0, "nudge_stalled": 0, "weekly_digest": 0},
			update_modified=False,
		)

	def tearDown(self):
		frappe.cache.delete_keys("lms:progress_reminder:*")
		super().tearDown()

	def _switch_nudges(self, never=0, after=2, stalled=0, interval=7, weekly=0, active=1):
		frappe.db.set_value(
			"LMS Organisation",
			self.organisation,
			{
				"active": active,
				"nudge_never_signed_in": never,
				"nudge_after_days": after,
				"nudge_stalled": stalled,
				"nudge_interval_days": interval,
				"weekly_digest": weekly,
			},
		)

	def _nudge_row(self, member, kind, sent_days_ago=0, course=None):
		name = (
			frappe.get_doc(
				{
					"doctype": "LMS Nudge",
					"organisation": self.organisation,
					"member": member,
					"member_name": frappe.db.get_value("User", member, "full_name"),
					"kind": kind,
					"course": course,
					"sent_on": now_datetime(),
				}
			)
			.insert(
				ignore_permissions=True
			)  # nosemgrep: lms-unjustified-ignore-permissions - fixture seeding, not the permission under test
			.name
		)
		if sent_days_ago:
			frappe.db.set_value("LMS Nudge", name, "sent_on", add_days(now_datetime(), -sent_days_ago))
		return name

	def _nudges_for(self, **filters):
		return frappe.get_all("LMS Nudge", filters={"organisation": self.organisation, **filters})

	# Nothing goes out without the organisation's say-so
	# ---------------------------------------------------

	def test_nothing_is_sent_when_both_nudges_are_off(self):
		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_nudges(), {"never_signed_in": 0, "stalled": 0, "expiring": 0})
		self.assertEqual(sendmail.call_count, 0)
		self.assertFalse(self._nudges_for())

	def test_nothing_is_sent_for_an_inactive_organisation(self):
		self._switch_nudges(never=1, stalled=1)
		frappe.db.set_value("LMS Organisation", self.organisation, "active", 0)
		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_nudges(), {"never_signed_in": 0, "stalled": 0, "expiring": 0})
		self.assertEqual(sendmail.call_count, 0)
		self.assertFalse(self._nudges_for())

	# Never signed in
	# ---------------

	def test_a_never_signed_in_learner_gets_the_setup_mail_with_a_link(self):
		self._switch_nudges(never=1)
		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_nudges(), {"never_signed_in": 1, "stalled": 0, "expiring": 0})

		self.assertEqual(sendmail.call_count, 1)
		call = sendmail.call_args.kwargs
		self.assertEqual(call["recipients"], [self.learner])
		self.assertNotIn(BCC_COPY_TO.lower(), [recipient.lower() for recipient in call["recipients"]])
		self.assertEqual(call["subject"], _("Set your password to sign in to {0}").format(app_name()))
		self.assertIn("/update-password?key=", call["message"])

		rows = self._nudges_for(kind="Never signed in")
		self.assertEqual(len(rows), 1)
		row = frappe.db.get_value("LMS Nudge", rows[0].name, ["member", "note", "sent_on"], as_dict=True)
		self.assertEqual(row.member, self.learner)
		self.assertEqual(row.note, "with a link")
		self.assertTrue(row.sent_on)
		# The send generated the key the link carries.
		self.assertTrue(frappe.db.get_value("User", self.learner, "reset_password_key"))

	def test_a_learner_holding_a_live_link_gets_a_reminder_without_one(self):
		self._switch_nudges(never=1)
		frappe.db.set_value(
			"User",
			self.learner,
			{
				"reset_password_key": frappe.generate_hash(length=32),
				"last_reset_password_key_generated_on": now_datetime(),
			},
		)
		key = frappe.db.get_value("User", self.learner, "reset_password_key")

		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_nudges(), {"never_signed_in": 1, "stalled": 0, "expiring": 0})

		call = sendmail.call_args.kwargs
		self.assertIn(self.learner, call["recipients"])
		self.assertEqual(
			call["subject"], _("A reminder from {0}: your sign-in is waiting").format(self.organisation_name)
		)
		self.assertNotIn("update-password", call["content"])
		# A live link must never be overwritten.
		self.assertEqual(frappe.db.get_value("User", self.learner, "reset_password_key"), key)

		row = frappe.db.get_value(
			"LMS Nudge", self._nudges_for(kind="Never signed in")[0].name, "note", as_dict=True
		)
		self.assertEqual(row.note, "without a link: one sent earlier still works")

	def test_a_member_who_joined_yesterday_is_not_nudged_yet(self):
		self._switch_nudges(never=1, after=2)
		membership = frappe.db.get_value(
			"LMS Organisation Member", {"organisation": self.organisation, "member": self.learner}
		)
		frappe.db.set_value("LMS Organisation Member", membership, "creation", add_days(now_datetime(), -1))
		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_nudges(), {"never_signed_in": 0, "stalled": 0, "expiring": 0})
		self.assertEqual(sendmail.call_count, 0)
		self.assertFalse(self._nudges_for(member=self.learner))

	def test_a_member_nudged_three_days_ago_is_not_nudged_again(self):
		self._switch_nudges(never=1, interval=7)
		self._nudge_row(self.learner, "Never signed in", sent_days_ago=3)
		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_nudges(), {"never_signed_in": 0, "stalled": 0, "expiring": 0})
		self.assertEqual(sendmail.call_count, 0)
		self.assertEqual(len(self._nudges_for(kind="Never signed in", member=self.learner)), 1)

	def test_a_member_nudged_eight_days_ago_is_nudged_again(self):
		self._switch_nudges(never=1, interval=7)
		self._nudge_row(self.learner, "Never signed in", sent_days_ago=8)
		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_nudges(), {"never_signed_in": 1, "stalled": 0, "expiring": 0})
		self.assertEqual(sendmail.call_count, 1)
		self.assertEqual(len(self._nudges_for(kind="Never signed in", member=self.learner)), 2)

	def test_staff_and_disabled_members_are_never_nudged(self):
		self._switch_nudges(never=1)
		with patch("frappe.sendmail") as sendmail:
			send_nudges()
		recipients = {
			recipient for call in sendmail.call_args_list for recipient in call.kwargs["recipients"]
		}
		self.assertEqual(recipients, {self.learner})
		for member in (self.org_admin, self.supervisor, self.disabled_learner):
			self.assertFalse(self._nudges_for(member=member), member)

	# Stalled
	# -------

	def test_an_enrollment_idle_for_twenty_days_gets_the_course_reminder(self):
		self._switch_nudges(stalled=1)
		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_nudges(), {"never_signed_in": 0, "stalled": 1, "expiring": 0})

		self.assertEqual(sendmail.call_count, 1)
		call = sendmail.call_args.kwargs
		self.assertEqual(call["recipients"][0], self.stalled_learner)
		# The reminder carries no credential, so the owner's standing copy rides along.
		self.assertIn(BCC_COPY_TO, call["recipients"])
		self.assertEqual(call["subject"], _("Pick up where you left off in {0}").format(self.course_title))
		self.assertIn(self.lesson_title, call["content"])
		# The scheduled job runs as Administrator; the organisation's name is the sender.
		self.assertEqual(call["args"]["sender_name"], self.organisation_name)

		rows = self._nudges_for(kind="Stalled")
		self.assertEqual(len(rows), 1)
		row = frappe.db.get_value("LMS Nudge", rows[0].name, ["member", "course", "note"], as_dict=True)
		self.assertEqual(row.member, self.stalled_learner)
		self.assertEqual(row.course, self.course)
		self.assertEqual(row.note, self.lesson_title)

	def test_learners_active_or_finished_are_not_nudged(self):
		self._switch_nudges(stalled=1)
		with patch("frappe.sendmail") as sendmail:
			send_nudges()
		recipients = {
			recipient for call in sendmail.call_args_list for recipient in call.kwargs["recipients"]
		}
		self.assertEqual(recipients - {BCC_COPY_TO}, {self.stalled_learner})
		for member in (self.active_learner, self.finished_learner):
			self.assertFalse(self._nudges_for(kind="Stalled", member=member), member)

	def test_someone_who_never_signed_in_is_not_told_to_pick_up_where_they_left_off(self):
		"""A learner who never got in is waiting for the sign-in nudge, not for a lesson."""
		absent = self._staff("absent", "Absent", ["LMS Student"])
		self._add_member(self.organisation, absent, "Learner")
		enrollment = self._create_enrollment(absent, self.course).name
		frappe.db.set_value("LMS Enrollment", enrollment, "creation", add_days(now_datetime(), -20))

		self._switch_nudges(stalled=1)
		with patch("frappe.sendmail") as sendmail:
			# The fixture's own stalled learner is the one reminder that goes out.
			self.assertEqual(send_nudges(), {"never_signed_in": 0, "stalled": 1, "expiring": 0})
		recipients = {r for call in sendmail.call_args_list for r in call.kwargs["recipients"]}
		self.assertNotIn(absent, recipients)
		self.assertFalse(self._nudges_for(kind="Stalled", member=absent))

	def test_the_stalled_interval_holds(self):
		self._switch_nudges(stalled=1)
		self._nudge_row(self.stalled_learner, "Stalled", sent_days_ago=3, course=self.course)
		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_nudges(), {"never_signed_in": 0, "stalled": 0, "expiring": 0})
		self.assertEqual(sendmail.call_count, 0)

	def test_an_old_stalled_nudge_is_repeated(self):
		self._switch_nudges(stalled=1)
		self._nudge_row(self.stalled_learner, "Stalled", sent_days_ago=8, course=self.course)
		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_nudges(), {"never_signed_in": 0, "stalled": 1, "expiring": 0})
		self.assertEqual(sendmail.call_count, 1)
		self.assertEqual(len(self._nudges_for(kind="Stalled", member=self.stalled_learner)), 2)

	def test_calling_send_nudges_twice_sends_nothing_the_second_time(self):
		self._switch_nudges(never=1, stalled=1)
		with patch("frappe.sendmail") as sendmail:
			first = send_nudges()
			calls_after_first = sendmail.call_count
			second = send_nudges()

		self.assertEqual(first, {"never_signed_in": 1, "stalled": 1, "expiring": 0})
		self.assertEqual(second, {"never_signed_in": 0, "stalled": 0, "expiring": 0})
		self.assertEqual(sendmail.call_count, calls_after_first)

	# The weekly digest
	# -----------------

	def test_the_digest_goes_to_the_admins_only(self):
		self._switch_nudges(weekly=1)
		# The shape get_organisation_dashboard reports.
		numbers = {
			"organisation": self.organisation,
			"organisation_name": self.organisation_name,
			"members": {
				"total": 3,
				"signed_in": 2,
				"never_signed_in": 1,
				"active_7d": 2,
				"stalled": 1,
				"completed": 1,
				"certified": 1,
			},
			"courses": [
				{
					"name": self.course,
					"title": self.course_title,
					"enrolled": 3,
					"started": 2,
					"completed": 1,
					"certified": 1,
					"total_lessons": 1,
				}
			],
			"certificates": {"valid": 1, "expiring_90d": 0, "expired": 0},
			"nudges": {},
		}
		with (
			patch("lms.lms.nudges._digest_numbers", return_value=numbers) as digest_numbers,
			patch("frappe.sendmail") as sendmail,
		):
			self.assertEqual(send_weekly_digest(), {"sent": 1})

		digest_numbers.assert_called_once_with(self.organisation)
		self.assertEqual(sendmail.call_count, 1)
		call = sendmail.call_args.kwargs
		self.assertEqual(set(call["recipients"]), {self.org_admin, self.org_admin_2})
		self.assertNotIn(self.supervisor, call["recipients"])
		self.assertNotIn(self.learner, call["recipients"])
		self.assertEqual(
			call["subject"], _("Your week on {0}: {1}").format(app_name(), self.organisation_name)
		)
		content = call["content"]
		self.assertIn(self.course_title, content)
		self.assertIn("/lms#settings/organisation-progress", content)

	def test_the_digest_renders_from_the_real_dashboard(self):
		"""No stand-in for the numbers: the mail is built from the dashboard module
		itself, so a field renamed on one side is caught here, on the other."""
		self._switch_nudges(weekly=1)

		self.assertEqual(send_weekly_digest(), {"sent": 1})

		rows = frappe.get_all(
			"Email Queue Recipient",
			filters={"recipient": ("in", [self.org_admin, self.org_admin_2])},
			pluck="parent",
		)
		# The queued message is MIME, quoted-printable: read its HTML parts, not the wire form.
		content = " ".join(
			part.get_content()
			for name in rows
			for part in BytesParser(policy=policy.default)
			.parsebytes((frappe.db.get_value("Email Queue", name, "message") or "").encode())
			.walk()
			if part.get_content_type() == "text/html"
		)
		self.assertIn(self.organisation_name, content)
		self.assertIn(self.course_title, content)
		self.assertIn("/lms#settings/organisation-progress", content)

	def test_the_digest_is_silent_when_switched_off(self):
		with patch("frappe.sendmail") as sendmail:
			self.assertEqual(send_weekly_digest(), {"sent": 0})
		self.assertEqual(sendmail.call_count, 0)

	# The settings endpoint
	# ---------------------

	def test_an_admin_and_a_moderator_may_set_the_nudges(self):
		frappe.set_user(self.org_admin)
		result = set_organisation_nudges(self.organisation, 1, 3, 1, 10, 1)
		self.assertEqual(
			result,
			{
				"nudge_never_signed_in": 1,
				"nudge_after_days": 3,
				"nudge_stalled": 1,
				"nudge_interval_days": 10,
				"weekly_digest": 1,
			},
		)

		frappe.set_user(self.moderator)
		result = set_organisation_nudges(self.organisation, 0, 0, 0, 1, 0)
		self.assertEqual(result["nudge_after_days"], 0)

		stored = frappe.db.get_value(
			"LMS Organisation",
			self.organisation,
			[
				"nudge_never_signed_in",
				"nudge_after_days",
				"nudge_stalled",
				"nudge_interval_days",
				"weekly_digest",
			],
		)
		self.assertEqual(tuple(stored), (0, 0, 0, 1, 0))

	def test_a_supervisor_and_an_outsider_are_refused(self):
		for user in (self.supervisor, self.outsider):
			with self.subTest(user=user):
				frappe.set_user(user)
				with self.assertRaises(frappe.PermissionError):
					set_organisation_nudges(self.organisation, 1, 2, 1, 7, 1)

	def test_the_day_counts_are_bounded(self):
		frappe.set_user(self.org_admin)
		cases = (
			("after_days over 30", 1, 31, 1, 7, 1),
			("interval_days of 0", 1, 2, 1, 0, 1),
			("interval_days over 90", 1, 2, 1, 91, 1),
		)
		for case, never, after, stalled, interval, weekly in cases:
			with self.subTest(case=case), self.assertRaises(frappe.ValidationError):
				set_organisation_nudges(self.organisation, never, after, stalled, interval, weekly)

	def test_the_day_counts_arrive_as_text_from_a_request(self):
		"""The request path: every value a string, the way a form or a query sends it."""
		frappe.set_user(self.org_admin)
		values = {
			"nudge_never_signed_in": "1",
			"nudge_after_days": "5",
			"nudge_stalled": "0",
			"nudge_interval_days": "14",
			"weekly_digest": "1",
		}

		saved = frappe.call(set_organisation_nudges, organisation=self.organisation, **values)

		self.assertEqual(saved["nudge_never_signed_in"], 1)
		self.assertEqual(saved["nudge_after_days"], 5)
		self.assertEqual(saved["nudge_interval_days"], 14)
		for field, value in (
			("nudge_after_days", "31"),
			("nudge_interval_days", "0"),
			("nudge_interval_days", "91"),
		):
			with self.subTest(field=field, value=value), self.assertRaises(frappe.ValidationError):
				frappe.call(
					set_organisation_nudges, organisation=self.organisation, **{**values, field: value}
				)
		# Text that is not a whole number at all is refused by the framework, before the function runs.
		for field, value in (("nudge_after_days", "abc"), ("nudge_after_days", "2.5")):
			with self.subTest(field=field, value=value), self.assertRaises(FrappeTypeError):
				frappe.call(
					set_organisation_nudges, organisation=self.organisation, **{**values, field: value}
				)

	# The scheduler and the members' list
	# -----------------------------------

	def test_the_scheduler_entries_point_at_functions_that_exist(self):
		cron = frappe.get_hooks("scheduler_events")["cron"]
		self.assertIn("lms.lms.nudges.send_nudges", cron["0 10 * * *"])
		self.assertIn("lms.lms.nudges.send_weekly_digest", cron["30 9 * * 1"])
		self.assertTrue(callable(frappe.get_attr("lms.lms.nudges.send_nudges")))
		self.assertTrue(callable(frappe.get_attr("lms.lms.nudges.send_weekly_digest")))

	def test_member_rows_carry_their_last_nudge(self):
		self._nudge_row(self.learner, "Never signed in", sent_days_ago=8)
		self._nudge_row(self.learner, "Never signed in", sent_days_ago=2)
		self._nudge_row(self.stalled_learner, "Stalled", course=self.course)

		frappe.set_user(self.org_admin)
		rows = {row["member"]: row for row in get_organisation_members()["members"]}
		self.assertEqual(rows[self.learner]["last_nudge"], self._newest_nudge(self.learner))
		self.assertEqual(rows[self.stalled_learner]["last_nudge"], self._newest_nudge(self.stalled_learner))
		self.assertIsNone(rows[self.fresh_learner]["last_nudge"])

	def _newest_nudge(self, member):
		return frappe.get_all(
			"LMS Nudge",
			filters={"organisation": self.organisation, "member": member},
			order_by="sent_on desc",
			limit=1,
			pluck="sent_on",
		)[0]
