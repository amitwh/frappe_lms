"""The day-1 email is off on this site.

It was a Frappe Cloud trial nudge, carrying Frappe's own sign-off and reply-to,
so it must never be able to send here. The helpers it used are kept, because
they still say which next step an admin is looking at, but the entry point
returns at once.
"""

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.cache_manager import clear_defaults_cache
from frappe.utils import now_datetime

import lms.lms.day1_email as day1_email
from lms.lms.day1_email import SENT_KEY, Day1Email, first_admin, send_day1_email
from lms.lms.test_helpers import BaseTestUtils

MODULE = "lms.lms.day1_email"
ON_FC = {"fc_communication_secret": "secret"}


def admin_row(hours_old=24, quiet_hours=None, email="day1-admin@example.com"):
	last_active = None if quiet_hours is None else now_datetime() - timedelta(hours=quiet_hours)
	return frappe._dict(
		name=email,
		email=email,
		first_name="Asha",
		creation=now_datetime() - timedelta(hours=hours_old),
		last_active=last_active,
	)


class TestSendDay1Email(BaseTestUtils):
	def setUp(self):
		super().setUp()
		frappe.db.set_default(SENT_KEY, None)
		# A test rolled back leaves its value in the defaults cache, and unsetting a key that is
		# not stored no longer clears that cache, so the next test would read it.
		clear_defaults_cache("__default")

	def run_job(self, admin=None, conf=ON_FC, step=None):
		admin = admin or admin_row()
		step = step or {"key": "create_course", "subject": "s", "message": "m", "action": "a", "link": "l"}
		with (
			patch.dict(frappe.conf, conf),
			patch(f"{MODULE}.first_admin", return_value=admin),
			patch.object(Day1Email, "next_step", return_value=step),
			patch("frappe.sendmail") as sendmail,
		):
			send_day1_email()
		return sendmail

	def test_the_job_never_sends(self):
		self.run_job().assert_not_called()

	def test_the_job_never_sends_even_with_the_cloud_secret_set(self):
		"""The guard used to be the secret alone, which a site could set."""
		self.run_job(conf=ON_FC).assert_not_called()

	def test_the_site_is_not_marked_as_sent(self):
		send_day1_email()
		self.assertFalse(frappe.db.get_default(SENT_KEY))

	def test_the_mail_carries_no_frappe_identity(self):
		"""No reply-to and no sign-off from the upstream product."""
		source = open(day1_email.__file__, encoding="utf-8").read()
		self.assertNotIn("frappe.io", source)
		self.assertNotIn("Jannat", source)


class TestNextStep(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.instructor = cls._create_user(
			"day1-instructor@example.com", "Day", "One", ["Course Creator"], "System User"
		)

	def email_for(self, *courses):
		email = Day1Email.__new__(Day1Email)
		email.admin = admin_row()
		email.courses = [
			frappe._dict(
				name=c.name, title=c.title, published=frappe.db.get_value("LMS Course", c.name, "published")
			)
			for c in courses
		]
		return email.next_step()

	def new_course(self, title, published=0):
		course = self._create_course(title, self.instructor.name)
		frappe.db.set_value("LMS Course", course.name, "published", published)
		return course

	def test_no_course_of_their_own_means_create_one(self):
		step = self.email_for()
		self.assertEqual(step["key"], "create_course")
		self.assertTrue(step["link"].endswith("/courses/new"))

	def test_course_without_lessons_means_add_a_lesson(self):
		course = self.new_course("Day1 Empty Course")
		step = self.email_for(course)
		self.assertEqual(step["key"], "add_lesson")
		self.assertTrue(step["link"].endswith(f"/courses/{course.name}#editor"))

	def test_unpublished_course_with_lessons_means_publish(self):
		course = self.new_course("Day1 Draft Course")
		chapter = self._create_chapter("Day1 Chapter", course.name)
		self._create_lesson("Day1 Lesson", chapter.name, course.name)
		self.assertEqual(self.email_for(course)["key"], "publish_course")

	def test_published_course_without_learners_means_add_learners(self):
		course = self.new_course("Day1 Live Course", published=1)
		chapter = self._create_chapter("Day1 Live Chapter", course.name)
		self._create_lesson("Day1 Live Lesson", chapter.name, course.name)
		step = self.email_for(course)
		self.assertEqual(step["key"], "add_learners")
		self.assertTrue(step["link"].endswith("#dashboard"))

	def test_course_with_learners_means_no_email(self):
		course = self.new_course("Day1 Busy Course", published=1)
		learner = self._create_user("day1-learner@example.com", "Day", "Learner", ["LMS Student"])
		self._create_enrollment(learner.name, course.name)
		self.assertIsNone(self.email_for(course))


class TestFirstAdmin(BaseTestUtils):
	def test_oldest_real_system_manager_is_picked(self):
		user = self._create_user(
			"day1-first-admin@example.com", "First", "Admin", ["System Manager"], "System User"
		)
		frappe.db.set_value("User", user.name, "creation", "2000-01-01 00:00:00", update_modified=False)
		self.assertEqual(first_admin().name, user.name)

	def test_administrator_is_never_picked(self):
		# first_admin reads whoever is on the site; arrange our own admin so this
		# does not depend on state leaked by whichever modules discovery (unsorted
		# os.walk order) happened to run first.
		self._create_user("day1-real-admin@example.com", "Real", "Admin", ["System Manager"], "System User")
		admin = first_admin()
		self.assertIsNotNone(admin)
		self.assertNotEqual(admin.name, "Administrator")
