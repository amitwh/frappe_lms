# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""An organisation Admin certifies their own people, on their own courses and
batches, and on nothing else.

The rule the codebase already asserts for the course's authors and the batch's
evaluator is that a batch certificate names one of the batch's own courses. An
organisation Admin is a tenant-scoped principal, so the rule binds them too:
otherwise an Admin could mint a certificate for their learner against a course
the batch never ran, and the certificate would read as a completed course."""

import frappe
from frappe.utils import add_days, getdate, nowdate

from lms.lms.api import get_user_certificates, save_evaluation_details
from lms.lms.doctype.lms_certificate.lms_certificate import get_default_certificate_template
from lms.lms.test_helpers import BaseTestUtils


class TestCertificateOrganisationScope(BaseTestUtils):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6)
		cls.hash = hash

		cls.admin = cls._create_user(
			f"cos-admin-{hash}@example.com", "Co", "Admin", ["LMS Organisation Admin"]
		).name
		cls.other_admin = cls._create_user(
			f"cos-other-{hash}@example.com", "Co", "Other", ["LMS Organisation Admin"]
		).name
		cls.supervisor = cls._create_user(
			f"cos-super-{hash}@example.com", "Co", "Super", ["LMS Organisation Supervisor"]
		).name
		cls.learner = cls._create_user(f"cos-learn-{hash}@example.com", "Co", "Learner", ["LMS Student"]).name
		cls.other_learner = cls._create_user(
			f"cos-other-learn-{hash}@example.com", "Co", "OtherLearner", ["LMS Student"]
		).name
		cls.moderator = cls._create_user(f"cos-mod-{hash}@example.com", "Co", "Moderator", ["Moderator"]).name
		cls.outsider = cls._create_user(f"cos-out-{hash}@example.com", "Co", "Out", ["LMS Student"]).name

		cls.org_a = cls._create_organisation(f"CertOrgA-{hash}")
		cls.org_b = cls._create_organisation(f"CertOrgB-{hash}")

		cls._add_member(cls.org_a, cls.admin, "Admin")
		cls._add_member(cls.org_a, cls.supervisor, "Supervisor")
		cls._add_member(cls.org_b, cls.other_admin, "Admin")
		cls._add_member(cls.org_a, cls.learner, "Supervisor")
		cls._add_member(cls.org_b, cls.other_learner, "Supervisor")
		# The profile endpoint looks a member up by username, not email.
		cls.learner_username = f"cos-learner-{hash}"
		frappe.db.set_value("User", cls.learner, "username", cls.learner_username)

		cls.course = cls._course(f"Cert Org Course {hash}", organisation=cls.org_a)
		cls.other_course = cls._course(f"Cert Other Course {hash}", organisation=cls.org_b)
		# A ConcreteInfo course: nobody's organisation owns it, but it is a course.
		cls.public_course = cls._course(f"Cert Public Course {hash}", organisation=None)

		# A batch's course row links a Course Evaluator, which is a document of its
		# own rather than the user.
		cls.evaluator = cls._create_evaluator(evaluator_email=cls.moderator).name

		cls.batch = cls._batch(f"Cert Org Batch {hash}", cls.course, organisation=cls.org_a)
		cls.other_batch = cls._batch(f"Cert Other Batch {hash}", cls.other_course, organisation=cls.org_b)

		cls._create_enrollment(cls.learner, cls.course)
		cls._create_batch_enrollment(cls.learner, cls.batch)
		cls._create_enrollment(cls.other_learner, cls.other_course)
		cls._create_batch_enrollment(cls.other_learner, cls.other_batch)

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
	def _add_member(cls, organisation, member, role):
		doc = frappe.get_doc(
			{
				"doctype": "LMS Organisation Member",
				"organisation": organisation,
				"member": member,
				"role": role,
				"active": 1,
			}
		)
		doc.insert()
		return doc

	@classmethod
	def _course(cls, title, organisation):
		course = cls._create_course(title=title, instructor=cls.moderator)
		frappe.db.set_value("LMS Course", course.name, "organisation", organisation)
		return course.name

	@classmethod
	def _batch(cls, title, course, organisation):
		batch = cls._create_batch(course, instructor=cls.moderator, title=title, evaluator=cls.evaluator)
		frappe.db.set_value("LMS Batch", batch.name, "organisation", organisation)
		return batch.name

	def _certificate(self, **fields):
		return frappe.get_doc(
			{
				"doctype": "LMS Certificate",
				"member": self.learner,
				"issue_date": nowdate(),
				"template": get_default_certificate_template(),
				"published": 1,
				**fields,
			}
		)

	def _can_create(self, user, **fields):
		doc = self._certificate(**fields)
		return frappe.has_permission("LMS Certificate", "create", doc=doc, user=user)

	def test_the_admin_certifies_their_own_learner_on_their_own_course(self):
		self.assertTrue(self._can_create(self.admin, course=self.course))

	def test_the_admin_certifies_their_own_learner_on_their_own_batch(self):
		self.assertTrue(self._can_create(self.admin, batch_name=self.batch))
		self.assertTrue(self._can_create(self.admin, course=self.course, batch_name=self.batch))

	def test_the_admin_cannot_certify_against_a_course_the_batch_does_not_run(self):
		"""The batch runs one course. A certificate that names another one does
		not describe an enrolment the learner holds."""
		self.assertFalse(self._can_create(self.admin, course=self.public_course, batch_name=self.batch))
		self.assertFalse(self._can_create(self.admin, course=self.other_course, batch_name=self.batch))

	def test_the_admin_cannot_certify_a_learner_of_another_organisation(self):
		self.assertFalse(self._can_create(self.admin, member=self.other_learner, course=self.course))

	def test_the_admin_cannot_certify_on_another_organisations_course(self):
		self.assertFalse(self._can_create(self.admin, course=self.other_course))

	def test_the_admin_cannot_certify_on_a_concreteinfo_course(self):
		"""The twelve programmes are ConcreteInfo's. An organisation runs batches
		of them; it does not certify against them on its own."""
		self.assertFalse(self._can_create(self.admin, course=self.public_course))

	def test_the_admin_cannot_certify_on_another_organisations_batch(self):
		self.assertFalse(self._can_create(self.admin, batch_name=self.other_batch))

	def test_a_supervisor_certifies_nobody(self):
		"""A Supervisor observes the certificates and issues none."""
		self.assertFalse(self._can_create(self.supervisor, course=self.course))
		self.assertFalse(self._can_create(self.supervisor, batch_name=self.batch))

	def test_the_certificate_refuses_a_course_the_batch_does_not_run(self):
		"""The controller holds the rule, so it binds every path into the table
		and not only the organisation's."""
		doc = self._certificate(course=self.public_course, batch_name=self.batch)
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
			doc.insert(ignore_permissions=True)

	def test_the_certificate_carries_the_organisations_tenant(self):
		"""The certificate belongs to the organisation that owns the batch it
		comes from, so the audit trail chains it on that tenant."""
		doc = self._certificate(course=self.course, batch_name=self.batch)
		doc.insert(ignore_permissions=True)
		self.assertEqual(doc.organisation, self.org_a)

	def test_the_admin_records_the_evaluation_of_their_own_learner(self):
		"""The evaluation is the record behind the certificate, so the Admin who
		may issue the certificate may record it."""
		frappe.set_user(self.admin)
		name = save_evaluation_details(
			member=self.learner,
			course=self.course,
			batch_name=self.batch,
			date_value=nowdate(),
			start_time="10:00:00",
			end_time="11:00:00",
			status="Pending",
			rating=0,
			summary="graded by the organisation",
		)
		self.assertTrue(name)
		stored = frappe.db.get_value(
			"LMS Certificate Evaluation", name, ["member", "course", "batch_name"], as_dict=True
		)
		self.assertEqual(stored.member, self.learner)
		self.assertEqual(stored.course, self.course)
		self.assertEqual(stored.batch_name, self.batch)

	def test_the_admin_regrades_their_own_evaluation(self):
		frappe.set_user(self.admin)
		name = save_evaluation_details(
			member=self.learner,
			course=self.course,
			batch_name=self.batch,
			date_value=nowdate(),
			start_time="10:00:00",
			end_time="11:00:00",
			status="Pending",
			rating=0,
			summary="first verdict",
		)
		save_evaluation_details(
			member=self.learner,
			course=self.course,
			batch_name=self.batch,
			date_value=nowdate(),
			start_time="10:00:00",
			end_time="11:00:00",
			status="In Progress",
			rating=0,
			summary="second verdict",
		)
		self.assertEqual(frappe.db.get_value("LMS Certificate Evaluation", name, "summary"), "second verdict")

	def test_a_supervisor_records_no_evaluation(self):
		frappe.set_user(self.supervisor)
		with self.assertRaises(frappe.PermissionError):
			save_evaluation_details(
				member=self.learner,
				course=self.course,
				batch_name=self.batch,
				date_value=nowdate(),
				start_time="10:00:00",
				end_time="11:00:00",
				status="Pending",
				rating=0,
				summary="graded by a supervisor",
			)

	def test_the_admin_records_no_evaluation_for_another_organisation(self):
		frappe.set_user(self.admin)
		with self.assertRaises(frappe.PermissionError):
			save_evaluation_details(
				member=self.other_learner,
				course=self.other_course,
				batch_name=self.other_batch,
				date_value=nowdate(),
				start_time="10:00:00",
				end_time="11:00:00",
				status="Pending",
				rating=0,
				summary="graded for another organisation",
			)

	def test_the_admin_updates_the_certificate_they_issued(self):
		"""Issuing a certificate is not one-shot: an expiry or a publication
		change is a correction of the certificate the Admin already holds."""
		doc = self._certificate(course=self.course, batch_name=self.batch)
		doc.insert(ignore_permissions=True)

		frappe.set_user(self.admin)
		stored = frappe.get_doc("LMS Certificate", doc.name)
		stored.expiry_date = add_days(nowdate(), 30)
		stored.save()

		self.assertEqual(
			frappe.db.get_value("LMS Certificate", doc.name, "expiry_date"),
			getdate(add_days(nowdate(), 30)),
		)

	def test_the_admin_cannot_move_a_certificate_to_another_learner(self):
		"""The scope comes from the stored row, so a certificate cannot be
		re-homed onto somebody the Admin does not certify."""
		doc = self._certificate(course=self.course, batch_name=self.batch)
		doc.insert(ignore_permissions=True)

		frappe.set_user(self.admin)
		stored = frappe.get_doc("LMS Certificate", doc.name)
		stored.member = self.other_learner
		with self.assertRaises(frappe.PermissionError):
			stored.save()

	def test_the_admin_lists_their_organisations_certificates(self):
		"""Regression: the list rule escaped a whole list of learners with one
		frappe.db.escape call, so an organisation Admin's certificates tab
		failed outright with a TypeError."""
		# One per batch plus one course-level: the two a member may hold. The
		# batch one is unpublished, so only the member rule puts it in reach.
		batch_certificate = self._certificate(course=self.course, batch_name=self.batch, published=0)
		batch_certificate.insert(ignore_permissions=True)
		published = self._certificate(course=self.course, published=1)
		published.insert(ignore_permissions=True)

		frappe.set_user(self.admin)
		rows = frappe.get_list("LMS Certificate", filters={"member": self.learner}, fields=["name"])
		self.assertCountEqual([row.name for row in rows], [batch_certificate.name, published.name])

		certificates = get_user_certificates(self.learner_username)
		self.assertIsInstance(certificates, list)
		self.assertCountEqual([row.name for row in certificates], [batch_certificate.name, published.name])

	def test_an_outsider_lists_only_published_certificates(self):
		"""A caller with no organisation role reads the published certificates
		and nothing of the organisation's own."""
		batch_certificate = self._certificate(course=self.course, batch_name=self.batch, published=0)
		batch_certificate.insert(ignore_permissions=True)
		published = self._certificate(course=self.course, published=1)
		published.insert(ignore_permissions=True)

		frappe.set_user(self.outsider)
		rows = frappe.get_list("LMS Certificate", filters={"member": self.learner}, fields=["name"])
		self.assertEqual([row.name for row in rows], [published.name])
