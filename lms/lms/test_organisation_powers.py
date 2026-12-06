# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

"""The powers an organisation's staff have over their own organisation.

An organisation is a client of ConcreteInfo. Its Admin runs its people, its
courses and its batches; its Supervisor watches and changes nothing. Neither
reaches another organisation, and neither reaches the courses and batches
ConcreteInfo owns.
"""

import json

import frappe
from frappe.utils import add_days, nowdate

from lms.lms.api import (
	add_students_to_batch,
	enroll_students_in_course,
	generate_batch_certificates,
	get_bulk_enrollment_preview,
	search_users_to_enroll,
)
from lms.lms.doctype.lms_batch.lms_batch import check_can_schedule_live_class
from lms.lms.permissions import can_enrol_member, validate_organisation_field
from lms.lms.test_helpers import BaseTestUtils


class TestOrganisationPowers(BaseTestUtils):
	"""What an organisation's Admin may do, and what nobody of theirs may do
	to another organisation."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.hash = hash

		cls.moderator = cls._create_user(f"op-mod-{hash}@example.com", "Org", "Mod", ["Moderator"]).name
		cls.admin = cls._create_user(
			f"op-admin-{hash}@example.com", "Org", "Admin", ["LMS Organisation Admin"]
		).name
		cls.supervisor = cls._create_user(
			f"op-sup-{hash}@example.com", "Org", "Sup", ["LMS Organisation Supervisor"]
		).name
		cls.other_admin = cls._create_user(
			f"op-other-{hash}@example.com", "Org", "Other", ["LMS Organisation Admin"]
		).name
		cls.learner = cls._create_user(
			f"op-learner-{hash}@example.com", "Org", "Learner", ["LMS Student"]
		).name
		cls.other_learner = cls._create_user(
			f"op-outsider-{hash}@example.com", "Org", "Outsider", ["LMS Student"]
		).name

		cls.org_a = cls._create_organisation(f"OpA-{hash}")
		cls.org_b = cls._create_organisation(f"OpB-{hash}")

		cls._add_member(cls.org_a, cls.admin, "Admin")
		cls._add_member(cls.org_a, cls.supervisor, "Supervisor")
		cls._add_member(cls.org_a, cls.learner, "Supervisor")
		cls._add_member(cls.org_b, cls.other_admin, "Admin")
		cls._add_member(cls.org_b, cls.other_learner, "Supervisor")

		cls.course_a = cls._organisation_course(f"Op Course A {hash}", organisation=cls.org_a)
		cls.course_b = cls._organisation_course(f"Op Course B {hash}", organisation=cls.org_b)
		cls.course_public = cls._organisation_course(f"Op Course Public {hash}")

		cls.batch_a = cls._organisation_batch(f"Op Batch A {hash}", cls.course_a, organisation=cls.org_a)
		cls.batch_b = cls._organisation_batch(f"Op Batch B {hash}", cls.course_b, organisation=cls.org_b)
		cls.batch_public = cls._organisation_batch(f"Op Batch Public {hash}", cls.course_public)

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
	def _organisation_course(cls, title, organisation=None):
		course = cls._create_course(title=title, instructor=cls.moderator)
		# The organisation is placed by the server, so it is written straight to the
		# row: an insert would be refused for anybody but ConcreteInfo's staff.
		frappe.db.set_value("LMS Course", course.name, {"published": 0, "organisation": organisation})
		return course.name

	@classmethod
	def _organisation_batch(cls, title, course, organisation=None):
		evaluator = cls._create_evaluator(evaluator_email=cls.moderator).name
		batch = cls._create_batch(course, instructor=cls.moderator, title=title, evaluator=evaluator)
		frappe.db.set_value("LMS Batch", batch.name, {"published": 0, "organisation": organisation})
		return batch.name

	def _as(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def _enrolled_in_course(self, member, course):
		return frappe.db.exists("LMS Enrollment", {"course": course, "member": member})

	def _enrolled_in_batch(self, member, batch):
		return frappe.db.exists("LMS Batch Enrollment", {"batch": batch, "member": member})

	# Enrolling and de-enrolling
	# --------------------------

	def test_the_admin_enrols_their_own_learner_in_their_own_course(self):
		self._as(self.admin)

		result = enroll_students_in_course(self.course_a, json.dumps([self.learner]))

		self.assertEqual(result["added"], [self.learner])
		self.assertEqual(result["errors"], [])
		self.assertTrue(self._enrolled_in_course(self.learner, self.course_a))

	def test_the_admin_enrols_their_own_learner_in_their_own_batch(self):
		self._as(self.admin)

		result = add_students_to_batch(self.batch_a, json.dumps([self.learner]))

		self.assertEqual(result["added"], [self.learner])
		self.assertEqual(result["errors"], [])
		self.assertTrue(self._enrolled_in_batch(self.learner, self.batch_a))
		# The batch carries its courses with it.
		self.assertTrue(self._enrolled_in_course(self.learner, self.course_a))

	def test_the_admin_de_enrols_their_own_learner(self):
		self._as(self.admin)
		enroll_students_in_course(self.course_a, json.dumps([self.learner]))
		enrollment = frappe.get_doc("LMS Enrollment", {"course": self.course_a, "member": self.learner})

		frappe.delete_doc("LMS Enrollment", enrollment.name)

		self.assertFalse(self._enrolled_in_course(self.learner, self.course_a))

	def test_the_admin_de_enrols_their_own_learner_from_their_own_batch(self):
		self._as(self.admin)
		add_students_to_batch(self.batch_a, json.dumps([self.learner]))
		enrollment = frappe.get_doc("LMS Batch Enrollment", {"batch": self.batch_a, "member": self.learner})

		frappe.delete_doc("LMS Batch Enrollment", enrollment.name)

		self.assertFalse(self._enrolled_in_batch(self.learner, self.batch_a))

	def test_the_admin_may_not_enrol_a_learner_who_is_not_theirs(self):
		self._as(self.admin)

		# The rule itself: their own people only.
		self.assertTrue(can_enrol_member(self.course_a, self.learner, user=self.admin))
		self.assertFalse(can_enrol_member(self.course_a, self.other_learner, user=self.admin))

		result = enroll_students_in_course(self.course_a, json.dumps([self.other_learner]))

		self.assertEqual(result["added"], [])
		self.assertTrue(result["errors"])
		self.assertFalse(self._enrolled_in_course(self.other_learner, self.course_a))

	def test_the_admin_may_not_add_a_stranger_to_their_own_batch(self):
		self._as(self.admin)

		self.assertTrue(can_enrol_member(self.batch_a, self.learner, user=self.admin))
		self.assertFalse(can_enrol_member(self.batch_a, self.other_learner, user=self.admin))

		result = add_students_to_batch(self.batch_a, json.dumps([self.other_learner]))

		self.assertEqual(result["added"], [])
		self.assertTrue(result["errors"])
		self.assertFalse(self._enrolled_in_batch(self.other_learner, self.batch_a))

	# No cross-organisation takeover
	# ------------------------------

	def test_the_admin_may_not_enrol_into_another_organisations_course(self):
		self._as(self.admin)

		with self.assertRaises(frappe.PermissionError):
			enroll_students_in_course(self.course_b, json.dumps([self.learner]))

		self.assertFalse(self._enrolled_in_course(self.learner, self.course_b))

	def test_the_admin_may_not_enrol_into_another_organisations_batch(self):
		self._as(self.admin)

		with self.assertRaises(frappe.PermissionError):
			add_students_to_batch(self.batch_b, json.dumps([self.learner]))

		self.assertFalse(self._enrolled_in_batch(self.learner, self.batch_b))

	def test_the_admin_reads_their_own_organisations_course(self):
		"""Their organisation's course is theirs, published or not."""
		self._as(self.admin)

		self.assertTrue(frappe.has_permission("LMS Course", "read", doc=self.course_a, user=self.admin))

		# The Supervisor observes it too.
		self.assertTrue(frappe.has_permission("LMS Course", "read", doc=self.course_a, user=self.supervisor))

	def test_the_admin_may_not_read_another_organisations_course(self):
		self._as(self.admin)

		self.assertFalse(frappe.has_permission("LMS Course", "read", doc=self.course_b, user=self.admin))

	def test_the_admin_may_not_read_another_organisations_batch(self):
		self._as(self.admin)

		self.assertFalse(frappe.has_permission("LMS Batch", "read", doc=self.batch_b, user=self.admin))

	def test_the_admin_may_not_read_their_own_organisations_course_of_another(self):
		"""The other organisation's own course is theirs; this one's is not."""
		self._as(self.other_admin)

		self.assertFalse(
			frappe.has_permission("LMS Course", "read", doc=self.course_a, user=self.other_admin)
		)
		self.assertFalse(frappe.has_permission("LMS Batch", "read", doc=self.batch_a, user=self.other_admin))

	def test_the_admin_may_not_act_on_a_course_of_no_organisation(self):
		"""A course that names no organisation belongs to ConcreteInfo."""
		self._as(self.admin)

		self.assertFalse(
			frappe.has_permission("LMS Course", "write", doc=self.course_public, user=self.admin)
		)
		with self.assertRaises(frappe.PermissionError):
			enroll_students_in_course(self.course_public, json.dumps([self.learner]))

	def test_the_admin_may_not_act_on_a_batch_of_no_organisation(self):
		self._as(self.admin)

		self.assertFalse(frappe.has_permission("LMS Batch", "write", doc=self.batch_public, user=self.admin))
		with self.assertRaises(frappe.PermissionError):
			add_students_to_batch(self.batch_public, json.dumps([self.learner]))

	def test_the_admin_may_not_run_another_organisations_batch(self):
		self._as(self.admin)

		self.assertFalse(frappe.has_permission("LMS Batch", "write", doc=self.batch_b, user=self.admin))
		self.assertFalse(frappe.has_permission("LMS Batch", "write", doc=self.batch_public, user=self.admin))

	def test_the_admin_runs_their_own_organisations_batch(self):
		self._as(self.admin)

		self.assertTrue(frappe.has_permission("LMS Batch", "write", doc=self.batch_a, user=self.admin))

	# The Supervisor observes and changes nothing
	# ---------------------------------------------

	def _learner_records(self, member):
		"""The learner's progress, quiz results and submissions."""
		progress = frappe.get_doc(
			{
				"doctype": "LMS Course Progress",
				"course": self.course_a,
				"member": member,
				"status": "Completed",
			}
		)
		progress.db_insert()

		quiz = frappe.get_doc(
			{
				"doctype": "LMS Quiz Submission",
				"quiz": self._quiz(),
				"member": member,
				"course": self.course_a,
				"score": 4,
				"score_out_of": 5,
				"percentage": 80,
				"passing_percentage": 40,
			}
		)
		quiz.db_insert()

		submission = frappe.get_doc(
			{
				"doctype": "LMS Assignment Submission",
				"assignment": self._assignment(),
				"member": member,
				"course": self.course_a,
				"answer": "An answer.",
				"status": "Pass",
			}
		)
		submission.db_insert()

		return progress.name, quiz.name, submission.name

	def _quiz(self):
		quiz = frappe.get_doc({"doctype": "LMS Quiz", "title": f"Op Quiz {self.hash}"})
		quiz.db_insert()
		return quiz.name

	def _assignment(self):
		assignment = frappe.get_doc({"doctype": "LMS Assignment", "title": f"Op Assignment {self.hash}"})
		assignment.db_insert()
		return assignment.name

	def test_the_supervisor_reads_their_organisations_learners_records(self):
		progress, quiz, submission = self._learner_records(self.learner)
		self._as(self.supervisor)

		self.assertTrue(
			frappe.has_permission(
				"LMS Course Progress",
				"read",
				doc=frappe.get_doc("LMS Course Progress", progress),
				user=self.supervisor,
			)
		)
		self.assertTrue(
			frappe.has_permission(
				"LMS Quiz Submission",
				"read",
				doc=frappe.get_doc("LMS Quiz Submission", quiz),
				user=self.supervisor,
			)
		)
		self.assertTrue(
			frappe.has_permission(
				"LMS Assignment Submission",
				"read",
				doc=frappe.get_doc("LMS Assignment Submission", submission),
				user=self.supervisor,
			)
		)

	def test_the_supervisors_lists_hold_their_own_learners_records(self):
		progress, quiz, submission = self._learner_records(self.learner)
		self._as(self.supervisor)

		self.assertIn(
			progress,
			frappe.get_list("LMS Course Progress", filters={"member": self.learner}, pluck="name"),
		)
		self.assertIn(
			quiz,
			frappe.get_list("LMS Quiz Submission", filters={"member": self.learner}, pluck="name"),
		)
		self.assertIn(
			submission,
			frappe.get_list("LMS Assignment Submission", filters={"member": self.learner}, pluck="name"),
		)

	def test_the_supervisor_may_not_change_an_enrolment(self):
		self._as(self.supervisor)

		with self.assertRaises(frappe.PermissionError):
			enroll_students_in_course(self.course_a, json.dumps([self.learner]))
		with self.assertRaises(frappe.PermissionError):
			add_students_to_batch(self.batch_a, json.dumps([self.learner]))

		self.assertFalse(self._enrolled_in_course(self.learner, self.course_a))
		self.assertFalse(self._enrolled_in_batch(self.learner, self.batch_a))

	def test_the_supervisor_may_not_issue_a_certificate(self):
		self._as(self.admin)
		enroll_students_in_course(self.course_a, json.dumps([self.learner]))
		self._as(self.supervisor)

		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "LMS Certificate",
					"member": self.learner,
					"course": self.course_a,
					"issue_date": nowdate(),
					"template": "Certificate",
				}
			).insert()

	def test_the_supervisor_may_not_create_anything(self):
		"""A Supervisor observes; the records they may create are none.

		Every user of this app is also an LMS Student, so a Supervisor may enrol
		themselves and keep their own progress. What they may not do is create a
		record on behalf of their organisation.
		"""
		self._as(self.supervisor)

		self.assertFalse(frappe.has_permission("LMS Batch", "create", doc=self.batch_a, user=self.supervisor))
		self.assertFalse(
			frappe.has_permission(
				"LMS Live Class", "create", doc=self._live_class(self.batch_a), user=self.supervisor
			)
		)
		self.assertFalse(frappe.has_permission("LMS Certificate", "create", user=self.supervisor))
		# An enrolment in their organisation's course, naming somebody else: the
		# enrolment itself is refused, whoever asked for it.
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "LMS Enrollment",
					"course": self.course_a,
					"member": self.learner,
				}
			).insert()

	def test_the_supervisor_may_not_delete_an_enrolment(self):
		self._as(self.admin)
		enroll_students_in_course(self.course_a, json.dumps([self.learner]))
		enrollment = frappe.get_doc("LMS Enrollment", {"course": self.course_a, "member": self.learner})

		self._as(self.supervisor)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("LMS Enrollment", enrollment.name)

		self.assertTrue(self._enrolled_in_course(self.learner, self.course_a))

	def test_the_supervisor_may_not_edit_a_batch(self):
		self._as(self.supervisor)

		self.assertFalse(frappe.has_permission("LMS Batch", "write", doc=self.batch_a, user=self.supervisor))
		self.assertFalse(frappe.has_permission("LMS Batch", "create", doc=self.batch_a, user=self.supervisor))

	def test_the_supervisor_may_not_read_another_organisations_learners_records(self):
		progress, quiz, submission = self._learner_records(self.other_learner)
		self._as(self.supervisor)

		self.assertFalse(
			frappe.has_permission(
				"LMS Course Progress",
				"read",
				doc=frappe.get_doc("LMS Course Progress", progress),
				user=self.supervisor,
			)
		)
		self.assertFalse(
			frappe.has_permission(
				"LMS Quiz Submission",
				"read",
				doc=frappe.get_doc("LMS Quiz Submission", quiz),
				user=self.supervisor,
			)
		)
		self.assertFalse(
			frappe.has_permission(
				"LMS Assignment Submission",
				"read",
				doc=frappe.get_doc("LMS Assignment Submission", submission),
				user=self.supervisor,
			)
		)

	# Running a batch
	# ----------------

	def test_the_admin_schedules_a_live_class_of_their_own_batch(self):
		self._as(self.admin)

		check_can_schedule_live_class(self.batch_a)

	def test_the_admin_may_not_schedule_a_live_class_of_another_organisation(self):
		self._as(self.admin)

		for batch in (self.batch_b, self.batch_public):
			with self.subTest(batch=batch), self.assertRaises(frappe.PermissionError):
				check_can_schedule_live_class(batch)

	def test_the_admin_may_not_write_a_live_class_of_another_organisation(self):
		self._as(self.admin)

		for batch in (self.batch_b, self.batch_public):
			with self.subTest(batch=batch):
				self.assertFalse(
					frappe.has_permission(
						"LMS Live Class", "create", doc=self._live_class(batch), user=self.admin
					)
				)

	def test_the_admin_writes_a_live_class_of_their_own_batch(self):
		self._as(self.admin)

		self.assertTrue(
			frappe.has_permission(
				"LMS Live Class", "create", doc=self._live_class(self.batch_a), user=self.admin
			)
		)

	def _live_class(self, batch):
		doc = frappe.get_doc(
			{
				"doctype": "LMS Live Class",
				"batch_name": batch,
				"title": f"Op Class {self.hash}",
				"date": add_days(nowdate(), 1),
				"time": "10:00:00",
				"duration": 60,
				"timezone": "Asia/Kolkata",
			}
		)
		doc.set_new_name()
		doc.db_insert()
		return doc

	# Certificates
	# ------------

	def test_the_admin_issues_a_certificate_for_their_learner(self):
		self._as(self.admin)
		enroll_students_in_course(self.course_a, json.dumps([self.learner]))

		certificate = frappe.get_doc(
			{
				"doctype": "LMS Certificate",
				"member": self.learner,
				"course": self.course_a,
				"issue_date": nowdate(),
				"template": "Certificate",
			}
		).insert()

		self.assertTrue(certificate.name)
		self.assertEqual(certificate.organisation, self.org_a)

	def test_the_admin_issues_the_certificates_of_their_own_batch(self):
		self._as(self.admin)
		add_students_to_batch(self.batch_a, json.dumps([self.learner]))

		result = generate_batch_certificates(
			self.batch_a, {"issue_date": nowdate(), "template": "Certificate"}
		)

		self.assertEqual(result["created"], 1)
		self.assertEqual(result["errors"], [])

	def test_the_admin_may_not_issue_a_certificate_for_another_organisations_learner(self):
		self._as(self.admin)
		enroll_students_in_course(self.course_a, json.dumps([self.learner]))

		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "LMS Certificate",
					"member": self.other_learner,
					"course": self.course_a,
					"issue_date": nowdate(),
					"template": "Certificate",
				}
			).insert()

	def test_the_admin_may_not_issue_a_certificate_for_a_concreteinfo_course(self):
		# The site's staff enrol the learner into ConcreteInfo's own course.
		self._as(self.moderator)
		enroll_students_in_course(self.course_public, json.dumps([self.learner]))
		self._as(self.admin)

		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "LMS Certificate",
					"member": self.learner,
					"course": self.course_public,
					"issue_date": nowdate(),
					"template": "Certificate",
				}
			).insert()

	# The organisation field is the server's
	# ---------------------------------------

	def test_the_organisation_of_an_enrolment_is_the_servers(self):
		self._as(self.admin)

		enrollment = frappe.get_doc(
			{
				"doctype": "LMS Enrollment",
				"course": self.course_a,
				"member": self.learner,
				"organisation": self.org_b,
			}
		).insert()

		self.assertEqual(enrollment.organisation, self.org_a)
		self.assertEqual(frappe.db.get_value("LMS Enrollment", enrollment.name, "organisation"), self.org_a)

	def test_the_organisation_of_a_certificate_is_the_servers(self):
		self._as(self.admin)
		enroll_students_in_course(self.course_a, json.dumps([self.learner]))

		certificate = frappe.get_doc(
			{
				"doctype": "LMS Certificate",
				"member": self.learner,
				"course": self.course_a,
				"organisation": self.org_b,
				"issue_date": nowdate(),
				"template": "Certificate",
			}
		).insert()

		self.assertEqual(certificate.organisation, self.org_a)

	def test_the_organisation_of_a_batch_enrolment_is_the_servers(self):
		self._as(self.admin)

		enrollment = frappe.get_doc(
			{
				"doctype": "LMS Batch Enrollment",
				"batch": self.batch_a,
				"member": self.learner,
				"organisation": self.org_b,
			}
		).insert()

		self.assertEqual(enrollment.organisation, self.org_a)

	def test_the_organisation_of_an_evaluation_is_the_servers(self):
		"""The evaluation is the record behind the certificate, so it carries the
		organisation too, and the server sets it."""
		from lms.lms.api import save_evaluation_details

		self._as(self.admin)

		name = save_evaluation_details(
			member=self.learner,
			course=self.course_a,
			batch_name=self.batch_a,
			date_value=nowdate(),
			start_time="10:00:00",
			end_time="11:00:00",
			status="Pending",
			rating=0,
			summary="graded by the organisation",
		)

		self.assertEqual(frappe.db.get_value("LMS Certificate Evaluation", name, "organisation"), self.org_a)

	# Who may name an organisation
	# -----------------------------

	def _course_doc(self, name):
		return frappe.get_doc("LMS Course", name)

	def test_the_admin_may_not_name_an_organisation_they_do_not_administer(self):
		self._as(self.admin)
		doc = self._course_doc(self.course_a)
		doc.organisation = self.org_b

		with self.assertRaises(frappe.PermissionError):
			validate_organisation_field(doc, user=self.admin)

	def test_the_admin_may_not_move_a_document_to_another_organisation(self):
		self._as(self.admin)
		doc = self._course_doc(self.course_a)
		doc.organisation = self.org_b

		with self.assertRaises(frappe.PermissionError):
			validate_organisation_field(doc, user=self.admin)

		self.assertEqual(frappe.db.get_value("LMS Course", self.course_a, "organisation"), self.org_a)

	def test_the_admin_may_not_take_a_concreteinfo_document_into_their_organisation(self):
		self._as(self.admin)
		doc = self._course_doc(self.course_public)
		doc.organisation = self.org_a

		with self.assertRaises(frappe.PermissionError):
			validate_organisation_field(doc, user=self.admin)

	def test_the_admin_may_not_clear_the_organisation(self):
		self._as(self.admin)
		doc = self._course_doc(self.course_a)
		doc.organisation = None

		with self.assertRaises(frappe.PermissionError):
			validate_organisation_field(doc, user=self.admin)

	def test_an_organisation_that_does_not_exist_is_refused(self):
		self._as(self.admin)
		doc = self._course_doc(self.course_a)
		doc.organisation = "No Such Organisation"

		with self.assertRaises(frappe.ValidationError):
			validate_organisation_field(doc, user=self.admin)

	def test_an_inactive_organisation_is_refused(self):
		self._as(self.admin)
		frappe.db.set_value("LMS Organisation", self.org_a, "active", 0)
		doc = self._course_doc(self.course_a)
		doc.organisation = self.org_a

		with self.assertRaises(frappe.ValidationError):
			validate_organisation_field(doc, user=self.admin)

	def test_concreteinfo_staff_may_name_move_and_clear(self):
		"""The site's staff place a course in an organisation on a client's behalf."""
		doc = self._course_doc(self.course_a)

		doc.organisation = self.org_b
		validate_organisation_field(doc, user=self.moderator)

		doc.organisation = None
		validate_organisation_field(doc, user=self.moderator)

		doc.organisation = self.org_b
		validate_organisation_field(doc, user=self.moderator)

	def test_concreteinfo_staff_may_move_a_document_between_organisations(self):
		doc = self._course_doc(self.course_a)

		doc.organisation = self.org_b
		validate_organisation_field(doc, user=self.moderator)

		self.assertEqual(frappe.db.get_value("LMS Course", self.course_a, "organisation"), self.org_a)

	# The lists
	# ----------

	def test_the_enrolment_picker_offers_only_the_callers_own_people(self):
		self._as(self.admin)

		rows = search_users_to_enroll("LMS Course", self.course_a, "")
		values = {row["value"] for row in rows}

		self.assertIn(self.learner, values)
		self.assertNotIn(self.other_learner, values)

		# And the preview of a bulk enrolment resolves their own people only: a row
		# for somebody else would carry another tenant's name and avatar.
		preview = get_bulk_enrollment_preview(
			"LMS Course", self.course_a, json.dumps([self.learner, self.other_learner])
		)

		self.assertEqual([row["member"] for row in preview["rows"]], [self.learner])

	def test_the_batches_the_caller_runs_include_their_own_organisation(self):
		from lms.lms.api import get_created_batches

		self._as(self.admin)

		names = {row.get("name") for row in get_created_batches(limit_page_length=20)}

		self.assertIn(self.batch_a, names)
		self.assertNotIn(self.batch_b, names)
		self.assertNotIn(self.batch_public, names)

	def test_the_batch_dashboard_is_the_organisations_own(self):
		from lms.lms.dashboard.batch import get_batch_students

		self._as(self.admin)
		add_students_to_batch(self.batch_a, json.dumps([self.learner]))

		rows = get_batch_students(self.batch_a)["rows"]

		self.assertEqual([row["member"] for row in rows], [self.learner])

	def test_the_batch_dashboard_of_another_organisation_is_refused(self):
		from lms.lms.dashboard.batch import get_batch_students

		self._as(self.admin)

		with self.assertRaises(frappe.PermissionError):
			get_batch_students(self.batch_b)
