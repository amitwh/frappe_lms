# Copyright (c) 2021, FOSS United and Contributors
# See license.txt

import frappe
import frappe.client
from frappe.exceptions import FrappeTypeError
from frappe.utils import add_days, getdate, nowdate

from lms.lms.api import save_certificate_details, save_evaluation_details, verify_certificate
from lms.lms.doctype.lms_certificate.lms_certificate import (
	get_default_certificate_template,
	is_certified,
)
from lms.lms.test_helpers import BaseTestUtils


class TestLMSCertificate(BaseTestUtils):
	"""The Batch Evaluator DocPerm grants CRUD on the whole doctype, so these pin
	one evaluator out of another batch's certificates and evaluations."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# Lowercase: User names are the lowercased email, and a mixed-case session
		# user compares unequal to its own row and fakes a denial.
		hash = frappe.generate_hash(length=6).lower()
		cls.evaluator_a = cls._create_user(
			f"cert-eval-a-{hash}@example.com", "Eval", "Ay", ["Batch Evaluator"]
		).name
		cls.evaluator_b = cls._create_user(
			f"cert-eval-b-{hash}@example.com", "Eval", "Bee", ["Batch Evaluator"]
		).name
		cls.member_a = cls._create_user(
			f"cert-member-a-{hash}@example.com", "Member", "Ay", ["LMS Student"]
		).name
		cls.member_b = cls._create_user(
			f"cert-member-b-{hash}@example.com", "Member", "Bee", ["LMS Student"]
		).name
		cls.instructor = cls._create_user(
			f"cert-instructor-{hash}@example.com", "Cert", "Instructor", ["Course Creator"]
		).name
		cls._create_evaluator(cls.evaluator_a)
		cls._create_evaluator(cls.evaluator_b)

		# One course in two batches: the batch, not the course, is what separates
		# the two evaluators.
		cls.course = cls._create_course(title=f"Cert Scope Course {hash}", instructor=cls.instructor)
		cls.batch_a = cls._create_batch(
			cls.course.name,
			title=f"Cert Scope Batch A {hash}",
			instructor=cls.instructor,
			evaluator=cls.evaluator_a,
		).name
		cls.batch_b = cls._create_batch(
			cls.course.name,
			title=f"Cert Scope Batch B {hash}",
			instructor=cls.instructor,
			evaluator=cls.evaluator_b,
		).name
		for member in (cls.member_a, cls.member_b):
			for batch in (cls.batch_a, cls.batch_b):
				cls._create_batch_enrollment(member, batch)

	def setUp(self):
		super().setUp()
		self.certificate_a = self._certificate(self.member_a, self.batch_a, self.evaluator_a)
		self.certificate_b = self._certificate(self.member_b, self.batch_b, self.evaluator_b)

	def _certificate(self, member, batch, evaluator):
		# nosemgrep: lms-unjustified-ignore-permissions - seeding the rows the rules under test are measured against
		return frappe.get_doc(self._certificate_payload(member, batch, evaluator)).insert(
			ignore_permissions=True
		)

	def _certificate_payload(self, member, batch, evaluator):
		return {
			"doctype": "LMS Certificate",
			"member": member,
			"course": self.course.name,
			"batch_name": batch,
			"evaluator": evaluator,
			"issue_date": nowdate(),
			"template": get_default_certificate_template(),
			"published": 0,
		}

	def test_an_evaluator_cannot_write_another_batchs_certificate(self):
		frappe.set_user(self.evaluator_a)
		with self.assertRaises(frappe.PermissionError):
			frappe.client.set_value("LMS Certificate", self.certificate_b.name, "published", 1)

	def test_an_evaluator_cannot_delete_another_batchs_certificate(self):
		frappe.set_user(self.evaluator_a)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("LMS Certificate", self.certificate_b.name)

	def test_an_evaluator_cannot_create_a_certificate_in_another_batch(self):
		"""The caller picks `evaluator` on a new row, so naming themselves must not help."""
		frappe.db.delete("LMS Certificate", {"name": self.certificate_b.name})
		frappe.set_user(self.evaluator_a)
		with self.assertRaises(frappe.PermissionError):
			frappe.client.insert(self._certificate_payload(self.member_b, self.batch_b, self.evaluator_a))

	def test_an_evaluator_cannot_claim_another_batchs_certificate(self):
		"""The write check sees the caller's in-memory row, so it reads scope from the stored one."""
		frappe.set_user(self.evaluator_a)
		certificate = frappe.get_doc("LMS Certificate", self.certificate_b.name)
		certificate.evaluator = self.evaluator_a
		with self.assertRaises(frappe.PermissionError):
			certificate.save()

	def test_an_evaluator_cannot_move_their_certificate_into_another_batch(self):
		frappe.set_user(self.evaluator_a)
		certificate = frappe.get_doc("LMS Certificate", self.certificate_a.name)
		certificate.batch_name = self.batch_b
		with self.assertRaises(frappe.PermissionError):
			certificate.save()

	def test_save_certificate_details_does_not_overwrite_another_batchs_row(self):
		frappe.set_user(self.evaluator_a)
		created = save_certificate_details(
			member=self.member_b,
			course=self.course.name,
			batch_name=self.batch_a,
			issue_date=nowdate(),
			template=get_default_certificate_template(),
			published=True,
		)

		self.assertNotEqual(created, self.certificate_b.name)
		stored = frappe.db.get_value(
			"LMS Certificate", self.certificate_b.name, ["batch_name", "published"], as_dict=True
		)
		self.assertEqual(stored, {"batch_name": self.batch_b, "published": 0})

	def test_a_member_certified_in_two_batches_of_a_course_holds_both(self):
		frappe.set_user(self.evaluator_b)
		save_certificate_details(
			member=self.member_a,
			course=self.course.name,
			batch_name=self.batch_b,
			issue_date=nowdate(),
			template=get_default_certificate_template(),
		)

		batches = frappe.get_all(
			"LMS Certificate",
			filters={"member": self.member_a, "course": self.course.name},
			pluck="batch_name",
		)
		self.assertCountEqual(batches, [self.batch_a, self.batch_b])

	def _batch_certificate_payload(self, member, batch):
		payload = self._certificate_payload(member, batch, self.evaluator_a)
		payload["course"] = None
		return payload

	def test_a_batch_evaluator_issues_a_batch_certificate_to_its_student(self):
		frappe.set_user(self.evaluator_a)
		certificate = frappe.client.insert(self._batch_certificate_payload(self.member_b, self.batch_a))
		self.assertEqual(certificate["batch_name"], self.batch_a)

	def test_a_batch_certificate_is_refused_in_another_batch(self):
		frappe.set_user(self.evaluator_a)
		with self.assertRaises(frappe.PermissionError):
			frappe.client.insert(self._batch_certificate_payload(self.member_a, self.batch_b))

	def test_a_batch_certificate_is_refused_for_a_user_outside_the_batch(self):
		frappe.set_user(self.evaluator_a)
		with self.assertRaises(frappe.PermissionError):
			frappe.client.insert(self._batch_certificate_payload(self.instructor, self.batch_a))

	def test_the_save_endpoints_reject_a_filter_in_place_of_a_name(self):
		frappe.set_user(self.evaluator_a)
		with self.assertRaises(FrappeTypeError):
			save_certificate_details(
				member=self.member_b,
				course=self.course.name,
				batch_name={"like": "%"},
				issue_date=nowdate(),
				template=get_default_certificate_template(),
			)
		with self.assertRaises(FrappeTypeError):
			save_evaluation_details(
				member={"like": "%"},
				course=self.course.name,
				batch_name=self.batch_a,
				date_value=nowdate(),
				start_time="10:00",
				end_time="11:00",
				status="Pass",
			)

	def test_a_second_certificate_in_the_same_batch_is_still_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self._certificate(self.member_a, self.batch_a, self.evaluator_a)

	def test_every_certificate_carries_its_own_verification_code(self):
		"""Two certificates must never share a code: the code is the credential a
		sponsor checks the certificate with."""
		codes = {self.certificate_a.verification_code, self.certificate_b.verification_code}
		self.assertTrue(all(codes))
		self.assertEqual(len(codes), 2)

	def test_save_evaluation_details_does_not_overwrite_another_batchs_row(self):
		# nosemgrep: lms-unjustified-ignore-permissions - seeding the row the endpoint is measured against
		evaluation_b = frappe.get_doc(
			{
				"doctype": "LMS Certificate Evaluation",
				"member": self.member_b,
				"course": self.course.name,
				"batch_name": self.batch_b,
				"evaluator": self.evaluator_b,
				"date": nowdate(),
				"start_time": "10:00:00",
				"status": "Pending",
				"summary": "untouched",
			}
		).insert(ignore_permissions=True)

		frappe.set_user(self.evaluator_a)
		name = save_evaluation_details(
			member=self.member_b,
			course=self.course.name,
			batch_name=self.batch_a,
			date_value=nowdate(),
			start_time="10:00:00",
			end_time="11:00:00",
			status="Pass",
			rating=5,
			summary="forged",
		)

		self.assertNotEqual(name, evaluation_b.name)
		stored = frappe.db.get_value(
			"LMS Certificate Evaluation", evaluation_b.name, ["batch_name", "status", "summary"], as_dict=True
		)
		self.assertEqual(stored, {"batch_name": self.batch_b, "status": "Pending", "summary": "untouched"})

	def test_the_assigned_evaluator_still_works_their_own_batch(self):
		frappe.set_user(self.evaluator_a)
		frappe.client.set_value("LMS Certificate", self.certificate_a.name, "published", 1)
		self.assertEqual(frappe.db.get_value("LMS Certificate", self.certificate_a.name, "published"), 1)

		# Read stays open to every evaluator, as before.
		self.assertTrue(frappe.has_permission("LMS Certificate", "read", self.certificate_b.name))

		frappe.delete_doc("LMS Certificate", self.certificate_a.name)
		self.assertFalse(frappe.db.exists("LMS Certificate", self.certificate_a.name))

		created = frappe.client.insert(
			self._certificate_payload(self.member_a, self.batch_a, self.evaluator_a)
		)
		self.assertEqual(created["batch_name"], self.batch_a)

	def test_save_certificate_details_updates_the_own_batch_row(self):
		frappe.set_user(self.evaluator_a)
		name = save_certificate_details(
			member=self.member_a,
			course=self.course.name,
			batch_name=self.batch_a,
			issue_date=nowdate(),
			template=get_default_certificate_template(),
			published=True,
		)
		self.assertEqual(name, self.certificate_a.name)
		self.assertEqual(frappe.db.get_value("LMS Certificate", name, "published"), 1)

	def test_a_moderator_is_unrestricted(self):
		moderator = self._create_user(
			f"cert-mod-{frappe.generate_hash(length=6).lower()}@example.com",
			"Cert",
			"Mod",
			["Moderator", "Batch Evaluator"],
		).name
		frappe.set_user(moderator)
		frappe.client.set_value("LMS Certificate", self.certificate_b.name, "published", 1)
		frappe.delete_doc("LMS Certificate", self.certificate_b.name)
		self.assertFalse(frappe.db.exists("LMS Certificate", self.certificate_b.name))

	def test_a_student_cannot_write_someone_elses_certificate(self):
		frappe.set_user(self.member_a)
		with self.assertRaises(frappe.PermissionError):
			frappe.client.set_value("LMS Certificate", self.certificate_b.name, "published", 1)

	def test_a_system_manager_keeps_docperm_access(self):
		"""has_permission can only subtract from DocPerm roles, never grant one back."""
		manager = self._create_user(
			f"cert-sysman-{frappe.generate_hash(length=6).lower()}@example.com",
			"Cert",
			"Sysman",
			["System Manager"],
		).name
		frappe.set_user(manager)
		frappe.client.set_value("LMS Certificate", self.certificate_b.name, "published", 1)
		frappe.delete_doc("LMS Certificate", self.certificate_b.name)
		self.assertFalse(frappe.db.exists("LMS Certificate", self.certificate_b.name))

	def test_is_certified_picks_the_most_recently_issued_batch_certificate(self):
		newer = self._certificate(self.member_a, self.batch_b, self.evaluator_b)
		frappe.db.set_value("LMS Certificate", newer.name, "issue_date", add_days(nowdate(), 1))

		frappe.set_user(self.member_a)
		self.assertEqual(is_certified(self.course.name), newer.name)

	def test_is_certified_prefers_the_course_level_certificate_over_any_batch(self):
		newer = self._certificate(self.member_a, self.batch_b, self.evaluator_b)
		frappe.db.set_value("LMS Certificate", newer.name, "issue_date", add_days(nowdate(), 1))
		course_level = self._certificate(self.member_a, None, self.evaluator_a)

		frappe.set_user(self.member_a)
		self.assertEqual(is_certified(self.course.name), course_level.name)

	def _grade(self, status, rating):
		return save_evaluation_details(
			member=self.member_a,
			course=self.course.name,
			batch_name=self.batch_a,
			date_value=nowdate(),
			start_time="10:00:00",
			end_time="11:00:00",
			status=status,
			rating=rating,
			summary="graded",
		)

	def test_regrading_an_evaluation_validates_the_rating(self):
		"""Regression: updates went through db.set_value (#1010), so a Pass could carry rating 0.
		Added for audit finding #61."""
		frappe.set_user(self.evaluator_a)
		name = self._grade("Pending", 0)

		with self.assertRaises(frappe.ValidationError):
			self._grade("Pass", 0)

		self.assertEqual(frappe.db.get_value("LMS Certificate Evaluation", name, "status"), "Pending")

	def test_updating_a_certificate_validates_its_links(self):
		"""Regression: certificate updates skipped validation too (#1010).
		Added for audit finding #61."""
		frappe.set_user(self.evaluator_a)

		with self.assertRaises(frappe.LinkValidationError):
			save_certificate_details(
				member=self.member_a,
				course=self.course.name,
				batch_name=self.batch_a,
				issue_date=nowdate(),
				template=f"No Such Format {frappe.generate_hash(length=6)}",
			)

		self.assertEqual(
			frappe.db.get_value("LMS Certificate", self.certificate_a.name, "template"),
			get_default_certificate_template(),
		)

	def _reassign_evaluator(self, batch, evaluator):
		"""The batch's Graders are who evaluates its courses."""
		doc = frappe.get_doc("LMS Batch", batch)
		doc.set("people", [row for row in doc.people if row.role != "Grader"])
		if evaluator:
			doc.append("people", {"member": evaluator, "role": "Grader"})
		doc.save()

	def test_a_reassigned_evaluator_regrades_their_predecessors_evaluation(self):
		"""The save endpoint authorises the batch's current evaluator, so the
		doctype's write check must not demand the row's previous grader."""
		frappe.set_user(self.evaluator_a)
		name = self._grade("Pending", 0)

		frappe.set_user("Administrator")
		self._reassign_evaluator(self.batch_a, self.evaluator_b)

		frappe.set_user(self.evaluator_b)
		self.assertEqual(self._grade("Pass", 5), name)
		stored = frappe.db.get_value(
			"LMS Certificate Evaluation", name, ["status", "evaluator"], as_dict=True
		)
		self.assertEqual(stored, {"status": "Pass", "evaluator": self.evaluator_b})

		# The previous grader no longer evaluates the batch and is out.
		frappe.set_user(self.evaluator_a)
		with self.assertRaises(frappe.PermissionError):
			self._grade("Fail", 1)

	def test_a_moderator_correction_keeps_the_grader(self):
		"""With no evaluator assigned, a Moderator's regrade must not take the row
		from the evaluator who graded it."""
		frappe.set_user(self.evaluator_a)
		name = self._grade("Pending", 0)

		frappe.set_user("Administrator")
		self._reassign_evaluator(self.batch_a, None)
		moderator = self._create_user(
			f"eval-mod-{frappe.generate_hash(length=6).lower()}@example.com",
			"Eval",
			"Mod",
			["Moderator", "Batch Evaluator"],
		).name

		frappe.set_user(moderator)
		self.assertEqual(self._grade("Pass", 5), name)
		self.assertEqual(
			frappe.db.get_value("LMS Certificate Evaluation", name, "evaluator"), self.evaluator_a
		)

	def test_a_reassigned_evaluator_cannot_move_the_evaluation_off_their_batch(self):
		frappe.set_user(self.evaluator_a)
		name = self._grade("Pending", 0)

		frappe.set_user("Administrator")
		self._reassign_evaluator(self.batch_a, self.evaluator_b)
		self._reassign_evaluator(self.batch_b, self.evaluator_a)

		frappe.set_user(self.evaluator_b)
		evaluation = frappe.get_doc("LMS Certificate Evaluation", name)
		evaluation.evaluator = self.evaluator_b
		evaluation.batch_name = self.batch_b
		with self.assertRaises(frappe.PermissionError):
			evaluation.save()

	def test_editing_an_issued_certificate_skips_the_eligibility_checks(self):
		"""Progress or enrolment may change after issue; that must not lock the certificate."""
		frappe.db.delete("LMS Batch Enrollment", {"batch": self.batch_a, "member": self.member_a})

		frappe.set_user(self.evaluator_a)
		expiry = add_days(nowdate(), 30)
		name = save_certificate_details(
			member=self.member_a,
			course=self.course.name,
			batch_name=self.batch_a,
			issue_date=nowdate(),
			expiry_date=expiry,
			template=get_default_certificate_template(),
			published=True,
		)
		self.assertEqual(name, self.certificate_a.name)
		self.assertEqual(str(frappe.db.get_value("LMS Certificate", name, "expiry_date")), expiry)

		# Re-homing the certificate still checks the new holder.
		frappe.set_user("Administrator")
		certificate = frappe.get_doc("LMS Certificate", name)
		certificate.member = self.instructor
		with self.assertRaises(frappe.ValidationError):
			certificate.save()

	def test_send_mail_includes_batch_details_in_args(self):
		from unittest.mock import patch

		cert = self.certificate_a
		with patch("frappe.sendmail") as mock_sendmail:
			cert.send_mail()
			self.assertTrue(mock_sendmail.called)
			args = mock_sendmail.call_args[1].get("args")
			self.assertEqual(args.get("batch_name"), cert.batch_name)
			self.assertEqual(args.get("batch_title"), cert.batch_title)
			self.assertEqual(args.get("doc"), cert)

	def test_send_mail_batch_only_falls_back_course_title_to_batch_title(self):
		from unittest.mock import patch

		cert = self.certificate_a
		original_course = cert.course
		cert.course = None
		try:
			with patch("frappe.sendmail") as mock_sendmail:
				cert.send_mail()
				self.assertTrue(mock_sendmail.called)
				args = mock_sendmail.call_args[1].get("args")
				self.assertIsNone(args.get("course_name"))
				self.assertEqual(args.get("batch_title"), cert.batch_title)
				self.assertEqual(args.get("course_title"), cert.batch_title)
		finally:
			cert.course = original_course

	def test_send_mail_fetches_batch_title_from_db_when_cleared(self):
		from unittest.mock import patch

		cert = self.certificate_a
		original_batch_title = cert.batch_title
		cert.batch_title = None
		expected_title = frappe.db.get_value("LMS Batch", self.batch_a, "title")
		self.assertTrue(expected_title)

		try:
			with patch("frappe.sendmail") as mock_sendmail:
				cert.send_mail()
				self.assertTrue(mock_sendmail.called)
				args = mock_sendmail.call_args[1].get("args")
				self.assertEqual(args.get("batch_title"), expected_title)
		finally:
			cert.batch_title = original_batch_title

	def test_certificate_takes_the_new_name_after_a_profile_name_change(self):
		member = self._create_user(
			f"cert-rename-{frappe.generate_hash(length=6).lower()}@example.com",
			"Old",
			"Name",
			["LMS Student"],
		)
		course = self._create_course(
			title=f"Cert Rename Course {frappe.generate_hash(length=6)}", instructor=self.instructor
		)
		self._create_enrollment(member.name, course.name)
		certificate = self._create_certificate(course.name, member.name)
		self.assertEqual(certificate.member_name, "Old Name")

		member.reload()
		member.first_name = "New"
		member.save()

		self.assertEqual(frappe.db.get_value("LMS Certificate", certificate.name, "member_name"), "New Name")
		# Other records keep the name too, such as the enrolment shown to instructors.
		self.assertEqual(
			frappe.db.get_value(
				"LMS Enrollment", {"member": member.name, "course": course.name}, "member_name"
			),
			"New Name",
		)

	def test_certificate_takes_the_evaluators_new_name_after_a_profile_name_change(self):
		evaluator = self._create_user(
			f"cert-rename-eval-{frappe.generate_hash(length=6).lower()}@example.com",
			"Old",
			"Evaluator",
			["Batch Evaluator"],
		)
		self._create_evaluator(evaluator.name)
		member = self._create_user(
			f"cert-rename-learner-{frappe.generate_hash(length=6).lower()}@example.com",
			"Some",
			"Learner",
			["LMS Student"],
		)
		course = self._create_course(
			title=f"Cert Evaluator Rename {frappe.generate_hash(length=6)}", instructor=self.instructor
		)
		self._create_enrollment(member.name, course.name)
		certificate = self._create_certificate(course.name, member.name)
		certificate.evaluator = evaluator.name
		certificate.save()
		self.assertEqual(certificate.evaluator_name, "Old Evaluator")

		evaluator.reload()
		evaluator.first_name = "New"
		evaluator.save()

		self.assertEqual(
			frappe.db.get_value("LMS Certificate", certificate.name, "evaluator_name"), "New Evaluator"
		)
		# A save copies the name again from the Course Evaluator, so that record must change too.
		self.assertEqual(
			frappe.db.get_value("Course Evaluator", evaluator.name, "full_name"), "New Evaluator"
		)
		certificate.reload()
		certificate.save()
		self.assertEqual(
			frappe.db.get_value("LMS Certificate", certificate.name, "evaluator_name"), "New Evaluator"
		)
		# The learner's own name is untouched by someone else's rename.
		self.assertEqual(
			frappe.db.get_value("LMS Certificate", certificate.name, "member_name"), "Some Learner"
		)


class TestLMSCertificateAutoIssue(BaseTestUtils):
	"""The batch's certificate is issued by the app, not by a person: every
	lesson of every course in the batch done, and every evaluation for the
	learner in the batch passed. Each of those facts is enough on its own to
	trigger the check, so both are exercised here."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.evaluator = cls._create_user(
			f"cert-auto-eval-{hash}@example.com", "Eval", "Auto", ["Batch Evaluator"]
		).name
		cls.member = cls._create_user(
			f"cert-auto-member-{hash}@example.com", "Member", "Auto", ["LMS Student"]
		).name
		cls.instructor = cls._create_user(
			f"cert-auto-instructor-{hash}@example.com", "Cert", "Instructor", ["Course Creator"]
		).name
		cls._create_evaluator(cls.evaluator)

		cls.course = cls._create_course(title=f"Auto Certificate Course {hash}", instructor=cls.instructor)
		cls.chapter = cls._create_chapter(f"Auto Chapter {hash}", cls.course.name)
		cls._create_chapter_reference(cls.course.name, cls.chapter.name)
		cls.lesson = cls._create_lesson(f"Auto Lesson {hash}", cls.chapter.name, cls.course.name)
		cls._create_lesson_reference(cls.chapter.name, cls.lesson.name)
		cls.batch = cls._create_batch(
			cls.course.name,
			title=f"Auto Certificate Batch {hash}",
			instructor=cls.instructor,
			evaluator=cls.evaluator,
		)
		# The batch has to promise its participants a certificate: the
		# Certification switch is what says so, and a batch without it issues
		# nothing at all.
		cls.batch.certification = 1
		cls.batch.save()
		# The batch enrolment is what creates the course enrolment the progress
		# is written to.
		cls._create_batch_enrollment(cls.member, cls.batch.name)

	def _evaluation(self, status="Pass"):
		return frappe.get_doc(
			{
				"doctype": "LMS Certificate Evaluation",
				"member": self.member,
				"course": self.course.name,
				"batch_name": self.batch.name,
				"evaluator": self.evaluator,
				"date": nowdate(),
				"start_time": "10:00:00",
				"end_time": "11:00:00",
				"rating": 1 if status == "Pass" else 0.2,
				"status": status,
				"summary": "graded",
			}
		).insert(ignore_permissions=True)

	def _complete_the_course(self):
		return self._create_lesson_progress(self.member, self.course.name, self.lesson.name)

	def _certificates(self):
		return frappe.get_all(
			"LMS Certificate",
			filters={"member": self.member, "batch_name": self.batch.name},
			pluck="name",
		)

	def test_the_certificate_is_issued_when_the_last_evaluation_passes(self):
		self._complete_the_course()
		self.assertEqual(self._certificates(), [])

		self._evaluation("Pass")

		self.assertEqual(len(self._certificates()), 1)

	def test_the_certificate_is_issued_when_the_last_lesson_is_completed(self):
		self._evaluation("Pass")
		self.assertEqual(self._certificates(), [])

		self._complete_the_course()

		self.assertEqual(len(self._certificates()), 1)

	def test_no_certificate_while_an_evaluation_has_not_passed(self):
		self._complete_the_course()
		self._evaluation("Fail")

		self.assertEqual(self._certificates(), [])

	def test_no_certificate_while_the_course_is_not_completed(self):
		self._evaluation("Pass")

		self.assertEqual(self._certificates(), [])

	def test_a_second_pass_does_not_issue_a_second_certificate(self):
		self._complete_the_course()
		evaluation = self._evaluation("Pass")
		self.assertEqual(len(self._certificates()), 1)

		evaluation.status = "Pass"
		evaluation.save()

		self.assertEqual(len(self._certificates()), 1)

	def test_the_issued_certificate_carries_the_batch_the_course_and_a_code(self):
		self._complete_the_course()
		self._evaluation("Pass")

		name = self._certificates()[0]
		certificate = frappe.db.get_value(
			"LMS Certificate",
			name,
			["member", "course", "batch_name", "issue_date", "template", "verification_code"],
			as_dict=True,
		)
		self.assertEqual(certificate.member, self.member)
		self.assertEqual(certificate.course, self.course.name)
		self.assertEqual(certificate.batch_name, self.batch.name)
		self.assertEqual(str(certificate.issue_date), nowdate())
		self.assertEqual(certificate.template, get_default_certificate_template())
		self.assertTrue(certificate.verification_code)

	def test_verify_certificate_answers_for_a_known_code(self):
		self._complete_the_course()
		self._evaluation("Pass")

		name = self._certificates()[0]
		code = frappe.db.get_value("LMS Certificate", name, "verification_code")

		details = verify_certificate(code)
		self.assertEqual(
			details,
			{
				"learner": frappe.db.get_value("User", self.member, "full_name"),
				"course": self.course.title,
				"batch": self.batch.title,
				"issue_date": frappe.db.get_value("LMS Certificate", name, "issue_date"),
				"expiry_date": None,
				"expired": False,
				"verification_code": code,
			},
		)

	def test_verify_certificate_marks_one_that_has_expired(self):
		"""An expired certificate is still the certificate it was - the answer
		says so, so the holder is not told it is valid."""
		self._complete_the_course()
		self._evaluation("Pass")

		name = self._certificates()[0]
		frappe.db.set_value("LMS Certificate", name, "expiry_date", add_days(nowdate(), -1))
		code = frappe.db.get_value("LMS Certificate", name, "verification_code")

		details = verify_certificate(code)

		self.assertTrue(details["expired"])
		self.assertEqual(str(details["expiry_date"]), add_days(nowdate(), -1))

	def test_verify_certificate_does_not_call_one_that_has_not_expired(self):
		self._complete_the_course()
		self._evaluation("Pass")

		name = self._certificates()[0]
		frappe.db.set_value("LMS Certificate", name, "expiry_date", add_days(nowdate(), 30))
		code = frappe.db.get_value("LMS Certificate", name, "verification_code")

		self.assertFalse(verify_certificate(code)["expired"])

	def test_a_batch_that_promises_no_certificate_issues_none(self):
		"""Certification is the switch the batch's author ticks. Without it the
		batch issues nothing, and nothing is mailed."""
		self.batch.certification = 0
		self.batch.save()

		self._complete_the_course()
		self._evaluation("Pass")

		self.assertEqual(self._certificates(), [])

	def test_verify_certificate_says_nothing_about_an_unknown_code(self):
		"""A wrong code is not an error: the caller learns nothing beyond the
		answer, and learns it the same way for every wrong code."""
		self.assertIsNone(verify_certificate("no-such-code"))
		self.assertIsNone(verify_certificate(""))


class TestLMSCertificateExpiry(BaseTestUtils):
	"""A certificate the course promises expires when the course says so: the
	course's validity in months counts onto an empty expiry from the issue date,
	a date given by hand stays as given, and one that expires before it was
	issued is refused."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6).lower()
		cls.member = cls._create_user(
			f"cert-expiry-member-{hash}@example.com", "Expiry", "Member", ["LMS Student"]
		).name
		cls.instructor = cls._create_user(
			f"cert-expiry-instructor-{hash}@example.com", "Expiry", "Instructor", ["Course Creator"]
		).name
		cls.course = cls._create_course(title=f"Cert Expiry Course {hash}", instructor=cls.instructor).name
		cls._create_enrollment(cls.member, cls.course)

	@classmethod
	def _certificate(cls, **fields):
		payload = {
			"doctype": "LMS Certificate",
			"member": cls.member,
			"course": cls.course,
			"issue_date": "2026-01-01",
			"template": get_default_certificate_template(),
		}
		payload.update(fields)
		# nosemgrep: lms-unjustified-ignore-permissions - seeding the rows the rules under test are measured against
		return frappe.get_doc(payload).insert(ignore_permissions=True)

	def test_a_twelve_month_validity_fills_the_expiry_a_year_out(self):
		frappe.db.set_value("LMS Course", self.course, "certificate_validity_months", 12)
		certificate = self._certificate()

		self.assertEqual(
			frappe.db.get_value("LMS Certificate", certificate.name, "expiry_date"),
			getdate("2027-01-01"),
		)

	def test_a_course_without_a_validity_expires_nothing(self):
		certificate = self._certificate()

		self.assertFalse(certificate.expiry_date)
		self.assertFalse(frappe.db.get_value("LMS Certificate", certificate.name, "expiry_date"))

	def test_a_date_given_by_hand_is_kept(self):
		frappe.db.set_value("LMS Course", self.course, "certificate_validity_months", 12)
		certificate = self._certificate(expiry_date="2026-06-30")

		self.assertEqual(
			frappe.db.get_value("LMS Certificate", certificate.name, "expiry_date"),
			getdate("2026-06-30"),
		)

	def test_the_certificate_cannot_expire_before_it_is_issued(self):
		with self.assertRaises(frappe.ValidationError):
			self._certificate(expiry_date="2025-12-31")

	def test_an_edited_certificate_keeps_the_date_it_was_given(self):
		"""The validity fills an empty expiry once; a correction on the issued
		certificate is not overridden by the course again."""
		frappe.db.set_value("LMS Course", self.course, "certificate_validity_months", 12)
		certificate = self._certificate()
		self.assertEqual(getdate(certificate.expiry_date), getdate("2027-01-01"))

		certificate.expiry_date = "2026-06-30"
		certificate.save(ignore_permissions=True)

		self.assertEqual(
			frappe.db.get_value("LMS Certificate", certificate.name, "expiry_date"),
			getdate("2026-06-30"),
		)
