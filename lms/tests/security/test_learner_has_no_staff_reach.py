# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt
"""A learner of an organisation holds none of its staff's reach.

Found on the request path on 08-12-2026: `user_organisations` counted a Learner's membership as
"belonging", so every check built on it — the course and batch dashboards, and with them the
organisation screens — answered a plain learner of the organisation, fellow participants'
names and addresses included. The unit tests of each screen had refused only a person with no
membership at all. Here the outsider is a learner of that very organisation, enrolled in its
course and its batch.
"""

import frappe

from lms.lms.dashboard.batch import (
	export_batch_students,
	get_batch_dashboard_stats,
	get_batch_student_detail,
	get_batch_students,
	send_batch_reminder,
)
from lms.lms.dashboard.course import (
	export_course_analytics,
	export_course_students,
	get_course_assessment_stats,
	get_course_dashboard_stats,
	get_course_student_detail,
	get_course_students,
	issue_course_certificate,
	send_course_reminder,
)
from lms.lms.dashboard.organisation import (
	export_organisation_progress,
	get_organisation_dashboard,
	get_organisation_progress,
)
from lms.lms.dashboard.training_report import export_training_report, get_training_report
from lms.lms.nudges import set_organisation_nudges
from lms.lms.organisation_certificates import (
	export_organisation_records,
	issue_organisation_certificates,
)
from lms.lms.organisation_members import (
	get_member_sign_in_link,
	get_member_whatsapp_link,
	get_organisation_members,
	resend_member_invitation,
	set_organisation_member_phone,
)
from lms.lms.permissions import (
	can_read_course_records,
	can_view_learner,
	can_view_organisation,
	organisation_learners,
	user_organisations,
)
from lms.lms.test_helpers import BaseTestUtils

NUDGE_SETTINGS = {
	"nudge_never_signed_in": 1,
	"nudge_after_days": 2,
	"nudge_stalled": 1,
	"nudge_interval_days": 7,
	"weekly_digest": 1,
}


class TestLearnerHasNoStaffReach(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.hash = hash

		def person(label, roles):
			return cls._create_user(f"reach-{label}-{hash}@example.com", "Reach", label.title(), roles).name

		cls.admin = person("admin", ["LMS Student"])
		cls.instructor = person("instructor", ["Course Creator"])
		# The two learners: plain students, and nothing more.
		cls.learner = person("learner", ["LMS Student"])
		cls.other_learner = person("other", ["LMS Student"])
		cls._require_no_moderators(cls.admin, cls.instructor, cls.learner, cls.other_learner)

		cls.org = cls._create_organisation(f"Reach Org {hash}")
		cls._add_member(cls.org, cls.admin, "Admin")
		cls._add_member(cls.org, cls.learner, "Learner")
		cls._add_member(cls.org, cls.other_learner, "Learner")

		cls.course = cls._create_course(title=f"Reach Course {hash}", instructor=cls.instructor).name
		frappe.db.set_value("LMS Course", cls.course, {"organisation": cls.org, "enable_certification": 1})
		chapter = cls._create_chapter(f"Reach Chapter {hash}", cls.course).name
		cls._create_chapter_reference(cls.course, chapter)
		lesson = cls._create_lesson(f"Reach Lesson {hash}", chapter, cls.course).name
		cls._create_lesson_reference(chapter, lesson)
		for member in (cls.learner, cls.other_learner):
			cls._create_enrollment(member, cls.course)
		cls._create_progress(cls.other_learner, cls.course, lesson)
		cls.other_certificate = cls._create_certificate(cls.course, cls.other_learner).name

		evaluator = cls._create_evaluator(cls.instructor).name
		batch = cls._create_batch(
			cls.course, instructor=cls.instructor, title=f"Reach Batch {hash}", evaluator=evaluator
		)
		frappe.db.set_value("LMS Batch", batch.name, "organisation", cls.org)
		cls.batch = batch.name
		for member in (cls.learner, cls.other_learner):
			cls._create_batch_enrollment(member, cls.batch)

	@classmethod
	def _create_organisation(cls, name):
		return (
			frappe.get_doc(
				{
					"doctype": "LMS Organisation",
					"organisation_name": name,
					"contact_email": f"{name.lower()}@example.com",
					"active": 1,
				}
			)
			.insert()
			.name
		)

	@classmethod
	def _add_member(cls, organisation, member, role):
		return frappe.get_doc(
			{
				"doctype": "LMS Organisation Member",
				"organisation": organisation,
				"member": member,
				"role": role,
			}
		).insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	# The rule itself
	# ---------------

	def test_a_learners_membership_is_no_belonging_in_the_staffs_sense(self):
		self.assertEqual(user_organisations(self.admin), [self.org])
		self.assertEqual(user_organisations(self.learner), [])
		self.assertFalse(can_view_organisation(self.org, user=self.learner))
		self.assertTrue(can_view_organisation(self.org, user=self.admin))
		self.assertFalse(can_read_course_records(self.course, user=self.learner))
		self.assertTrue(can_read_course_records(self.course, user=self.admin))

	def test_a_learner_has_nobody_in_reach_not_even_a_fellow_learner(self):
		self.assertEqual(organisation_learners(self.learner), [])
		self.assertFalse(can_view_learner(self.other_learner, user=self.learner))
		self.assertFalse(can_view_learner(self.learner, user=self.learner))
		# The staff read both.
		self.assertIn(self.other_learner, organisation_learners(self.admin))
		self.assertTrue(can_view_learner(self.other_learner, user=self.admin))

	# Every staff read, called by the learner
	# ---------------------------------------

	def staff_reads(self):
		"""(label, call) for every read the organisation's staff make of its people."""
		other_enrollment = frappe.db.get_value(
			"LMS Enrollment", {"course": self.course, "member": self.other_learner}
		)
		other_batch_enrollment = frappe.db.get_value(
			"LMS Batch Enrollment", {"batch": self.batch, "member": self.other_learner}
		)
		return (
			("course stats", lambda: get_course_dashboard_stats(self.course)),
			("course students", lambda: get_course_students(self.course)),
			("one student", lambda: get_course_student_detail(self.course, other_enrollment)),
			("course assessments", lambda: get_course_assessment_stats(self.course)),
			("course export", lambda: export_course_analytics(self.course)),
			("course students export", lambda: export_course_students(self.course, file_format="csv")),
			("batch stats", lambda: get_batch_dashboard_stats(self.batch)),
			("batch students", lambda: get_batch_students(self.batch)),
			("one batch student", lambda: get_batch_student_detail(self.batch, other_batch_enrollment)),
			("batch students export", lambda: export_batch_students(self.batch, file_format="csv")),
			("organisation dashboard", lambda: get_organisation_dashboard(self.org)),
			("organisation grid", lambda: get_organisation_progress(self.org)),
			("organisation export", lambda: export_organisation_progress(self.org, file_format="csv")),
			("certificate records", lambda: export_organisation_records(self.org, file_format="csv")),
			("session report of the course", lambda: get_training_report("course", self.course)),
			("session report of the batch", lambda: get_training_report("batch", self.batch)),
			("session report export", lambda: export_training_report("course", self.course)),
			("member list", lambda: get_organisation_members()),
		)

	def test_every_staff_read_refuses_a_learner(self):
		frappe.set_user(self.learner)
		for label, read in self.staff_reads():
			with self.subTest(read=label), self.assertRaises(frappe.PermissionError):
				read()

	def test_the_staff_reads_still_answer_the_organisations_admin(self):
		"""Control: the refusals above are the learner's, not a blanket refusal."""
		frappe.set_user(self.admin)
		self.assertEqual(get_course_dashboard_stats(self.course)["enrolled"], 2)
		self.assertEqual(get_batch_dashboard_stats(self.batch)["enrolled"], 2)
		self.assertEqual(get_organisation_dashboard(self.org)["members"]["total"], 3)
		self.assertEqual(get_organisation_progress(self.org)["total"], 3)
		self.assertEqual(get_training_report("course", self.course)["total"], 2)
		self.assertEqual(get_training_report("batch", self.batch)["total"], 2)
		self.assertEqual(len(get_organisation_members()["members"]), 3)

	def test_the_staff_writes_refuse_a_learner_too(self):
		other_enrollment = frappe.db.get_value(
			"LMS Enrollment", {"course": self.course, "member": self.other_learner}
		)
		other_batch_enrollment = frappe.db.get_value(
			"LMS Batch Enrollment", {"batch": self.batch, "member": self.other_learner}
		)
		frappe.set_user(self.learner)
		writes = (
			("course reminder", lambda: send_course_reminder(self.course, other_enrollment)),
			("batch reminder", lambda: send_batch_reminder(self.batch, other_batch_enrollment)),
			("one certificate", lambda: issue_course_certificate(self.course, other_enrollment)),
			("bulk certificates", lambda: issue_organisation_certificates(self.org, self.course)),
			("nudge settings", lambda: set_organisation_nudges(self.org, **NUDGE_SETTINGS)),
			(
				"sign-in link",
				lambda: get_member_sign_in_link(self.org, self.other_learner),
			),
			("invitation", lambda: resend_member_invitation(self.org, self.other_learner)),
			(
				"phone number",
				lambda: set_organisation_member_phone(self.org, self.other_learner, "9876543210"),
			),
			(
				"WhatsApp link",
				lambda: get_member_whatsapp_link(self.org, self.other_learner),
			),
		)
		for label, write in writes:
			with self.subTest(write=label), self.assertRaises(frappe.PermissionError):
				write()

	# What the learner keeps
	# ----------------------

	def test_the_learner_keeps_their_own_place(self):
		"""The fix takes the staff's reach away, not the learner's own records."""
		self.assertTrue(
			frappe.db.exists("LMS Organisation Member", {"organisation": self.org, "member": self.learner})
		)
		self.assertTrue(frappe.db.exists("LMS Enrollment", {"course": self.course, "member": self.learner}))
		self.assertTrue(
			frappe.db.exists("LMS Batch Enrollment", {"batch": self.batch, "member": self.learner})
		)
		# Their course's instructor still sees the class.
		frappe.set_user(self.instructor)
		self.assertEqual(get_course_students(self.course)["total"], 2)
