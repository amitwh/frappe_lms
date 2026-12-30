# Copyright (c) 2026, Frappe and Contributors
# See license.txt
"""The organisation dashboard endpoints: who may call them, the counts they report,
the six stages, the ordering and paging rules, and the export they hand the browser."""

import frappe
from frappe.utils import add_days, get_datetime, now_datetime, nowdate

from lms.lms.dashboard.organisation import (
	export_organisation_progress,
	get_organisation_dashboard,
	get_organisation_progress,
)
from lms.lms.downloads import EXCEL_MARK
from lms.lms.test_helpers import BaseTestUtils


class TestOrganisationDashboard(BaseTestUtils):
	"""A client's organisation seen whole: two courses and a handful of members,
	each standing in a different place."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6)
		cls.hash = hash

		cls.admin = cls._create_user(
			f"od-admin-{hash}@example.com", "Org", "Admin", ["LMS Organisation Admin"]
		).name
		cls.supervisor = cls._create_user(
			f"od-super-{hash}@example.com", "Org", "Super", ["LMS Organisation Supervisor"]
		).name
		cls.moderator = cls._create_user(f"od-mod-{hash}@example.com", "Org", "Mod", ["Moderator"]).name
		cls.outsider = cls._create_user(f"od-out-{hash}@example.com", "Out", "Sider", ["LMS Student"]).name
		cls.other_admin = cls._create_user(
			f"od-other-{hash}@example.com", "Ot", "Her", ["LMS Organisation Admin"]
		).name
		cls.inactive_admin = cls._create_user(
			f"od-inact-{hash}@example.com", "In", "Act", ["LMS Organisation Admin"]
		).name

		cls.org = cls._create_organisation(
			f"OdA-{hash}",
			nudge_never_signed_in=1,
			nudge_after_days=2,
			nudge_stalled=1,
			nudge_interval_days=7,
			weekly_digest=1,
		)
		cls.org_other = cls._create_organisation(f"OdB-{hash}")
		cls.org_inactive = cls._create_organisation(f"OdC-{hash}")
		frappe.db.set_value("LMS Organisation", cls.org_inactive, "active", 0)

		cls._add_member(cls.org, cls.admin, "Admin")
		cls._add_member(cls.org, cls.supervisor, "Supervisor")
		cls._add_member(cls.org_other, cls.other_admin, "Admin")
		cls._add_member(cls.org_inactive, cls.inactive_admin, "Admin")

		cls.never = cls._learner("never", "Alpha")
		cls.in_progress = cls._learner("progress", "Bravo")
		cls.stalled = cls._learner("stalled", "Charlie")
		cls.completed = cls._learner("done", "Delta")
		cls.certified = cls._learner("cert", "Echo")

		cls.course_x, cls.lessons_x = cls._organisation_course(f"OdX {hash}", lessons=2)
		cls.course_y, cls.lessons_y = cls._organisation_course(f"OdY {hash}", lessons=1)
		cls.course_z, cls.lessons_z = cls._organisation_course(f"OdZ {hash}", lessons=0)
		cls.course_other = cls._course_for(cls.org_other, f"OdOther {hash}")

		for learner in (cls.in_progress, cls.stalled, cls.completed, cls.certified):
			cls._create_enrollment(learner, cls.course_x)
		for learner in (cls.stalled, cls.completed):
			cls._create_enrollment(learner, cls.course_y)

		twenty_days_ago = add_days(now_datetime(), -20)
		cls._complete_lesson(cls.in_progress, cls.course_x, cls.lessons_x[0])
		cls._complete_lesson(cls.stalled, cls.course_x, cls.lessons_x[0], twenty_days_ago)
		for lesson in cls.lessons_x:
			cls._complete_lesson(cls.completed, cls.course_x, lesson)
		cls._complete_lesson(cls.completed, cls.course_y, cls.lessons_y[0])
		for lesson in cls.lessons_x:
			cls._complete_lesson(cls.certified, cls.course_x, lesson)

		for member in (cls.in_progress, cls.stalled, cls.completed, cls.certified):
			cls._sign_in(member)
		cls.certificate = cls._create_certificate(cls.course_x, cls.certified)
		frappe.db.set_value(
			"LMS Certificate",
			cls.certificate.name,
			{"organisation": cls.org, "expiry_date": add_days(nowdate(), 200)},
		)

		cls.nudge_stalled_at = add_days(now_datetime(), -3)
		cls.nudge_never_at = add_days(now_datetime(), -1)
		cls._seed_nudge(cls.stalled, cls.nudge_stalled_at, kind="Stalled")
		cls._seed_nudge(cls.never, cls.nudge_never_at, kind="Never signed in")

	@classmethod
	def _create_organisation(cls, name, **fields):
		doc = frappe.get_doc(
			{
				"doctype": "LMS Organisation",
				"organisation_name": name,
				"contact_email": f"{name.lower()}@example.com",
				"active": 1,
				**fields,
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
	def _learner(cls, tag, first):
		"""A member of the organisation whose full name sorts by the first name given."""
		member = cls._create_user(
			f"od-{tag}-{cls.hash}@example.com", first, tag.title(), ["LMS Student"]
		).name
		cls._add_member(cls.org, member, "Learner")
		return member

	@classmethod
	def _organisation_course(cls, title, lessons=0):
		course = cls._create_course(title=title, instructor=cls.moderator).name
		frappe.db.set_value("LMS Course", course, "organisation", cls.org)
		names = []
		if lessons:
			chapter = cls._create_chapter(f"{title} chapter", course).name
			cls._create_chapter_reference(course, chapter)
			for number in range(lessons):
				lesson = cls._create_lesson(f"{title} lesson {number}", chapter, course).name
				cls._create_lesson_reference(chapter, lesson)
				names.append(lesson)
		return course, names

	@classmethod
	def _course_for(cls, organisation, title):
		course = cls._create_course(title=title, instructor=cls.moderator).name
		frappe.db.set_value("LMS Course", course, "organisation", organisation)
		return course

	@classmethod
	def _sign_in(cls, member):
		frappe.db.set_value("User", member, "last_login", now_datetime(), update_modified=False)

	@classmethod
	def _complete_lesson(cls, member, course, lesson, when=None):
		"""A completed lesson, stored as of `when` so a member can have gone quiet."""
		progress = cls._create_progress(member, course, lesson)
		values = {"status": "Complete"}
		if when:
			values["creation"] = values["modified"] = when
		frappe.db.set_value("LMS Course Progress", progress.name, values, update_modified=False)
		return progress

	@classmethod
	def _seed_nudge(cls, member, sent_on, kind="Stalled"):
		doc = frappe.new_doc("LMS Nudge")
		doc.update({"organisation": cls.org, "member": member, "kind": kind, "sent_on": sent_on})
		doc.insert()
		return doc

	@classmethod
	def _rows_by_member(cls, organisation, **kwargs):
		return {row["member"]: row for row in get_organisation_progress(organisation, **kwargs)["rows"]}

	@staticmethod
	def _names(result):
		return [row["member_name"] for row in result["rows"]]

	# Who may call
	# ------------

	def test_callers_without_a_stake_are_refused(self):
		calls = {
			"get_organisation_dashboard": lambda: get_organisation_dashboard(self.org),
			"get_organisation_progress": lambda: get_organisation_progress(self.org),
			"export_organisation_progress": lambda: export_organisation_progress(self.org),
		}
		for user in (self.outsider, self.other_admin):
			for name, call in calls.items():
				with self.subTest(user=user, endpoint=name), self.assertRaises(frappe.PermissionError):
					frappe.set_user(user)
					call()

	def test_a_missing_or_inactive_organisation_is_a_validation_error(self):
		# A Moderator may ask for any organisation, so the missing name reaches the
		# existence check; an organisation's own Admin reaches the active check on theirs.
		frappe.set_user(self.moderator)
		with self.assertRaises(frappe.ValidationError):
			get_organisation_dashboard(f"Nope-{self.hash}")
		frappe.set_user(self.inactive_admin)
		with self.assertRaises(frappe.ValidationError):
			get_organisation_dashboard(self.org_inactive)

	def test_the_organisations_people_and_the_staff_may_read(self):
		self.addCleanup(
			frappe.response.update, result=None, filename=None, filecontent=None, doctype=None, type=None
		)
		for user in (self.admin, self.supervisor, self.moderator, "Administrator"):
			with self.subTest(user=user):
				frappe.set_user(user)
				self.assertEqual(get_organisation_dashboard(self.org)["members"]["total"], 7)
				self.assertEqual(get_organisation_progress(self.org)["total"], 7)
				export_organisation_progress(self.org)

	# The dashboard counts
	# --------------------

	def test_the_dashboard_counts_the_fixture(self):
		frappe.set_user(self.admin)
		dashboard = get_organisation_dashboard(self.org)
		self.assertEqual(dashboard["organisation"], self.org)
		self.assertEqual(dashboard["organisation_name"], f"OdA-{self.hash}")
		# Five learners plus the Admin and the Supervisor: every role counts as a member,
		# and the Admin and Supervisor, never having signed in, count as never signed in.
		self.assertEqual(
			dashboard["members"],
			{
				"total": 7,
				"signed_in": 4,
				"never_signed_in": 3,
				"active_7d": 3,
				"stalled": 1,
				"completed": 1,
				"certified": 1,
			},
		)
		self.assertEqual(
			dashboard["courses"],
			[
				{
					"name": self.course_x,
					"title": f"OdX {self.hash}",
					"enrolled": 4,
					"started": 4,
					"completed": 2,
					"certified": 1,
					"total_lessons": 2,
				},
				{
					"name": self.course_y,
					"title": f"OdY {self.hash}",
					"enrolled": 2,
					"started": 1,
					"completed": 1,
					"certified": 0,
					"total_lessons": 1,
				},
				{
					"name": self.course_z,
					"title": f"OdZ {self.hash}",
					"enrolled": 0,
					"started": 0,
					"completed": 0,
					"certified": 0,
					"total_lessons": 0,
				},
			],
		)
		self.assertEqual(dashboard["certificates"], {"valid": 1, "expiring_90d": 0, "expired": 0})
		self.assertEqual(
			dashboard["nudges"],
			{
				"never_signed_in": 1,
				"after_days": 2,
				"stalled": 1,
				"interval_days": 7,
				"weekly_digest": 1,
				"expiring_certificates": 0,
			},
		)

	def test_a_members_row_against_every_course(self):
		frappe.set_user(self.admin)
		rows = self._rows_by_member(self.org)
		row = rows[self.in_progress]
		self.assertEqual(row["member_name"], "Bravo Progress")
		self.assertEqual(row["role"], "Learner")
		self.assertEqual(row["stage"], "in_progress")
		self.assertIsNotNone(row["last_login"])
		self.assertIsNotNone(row["last_active"])
		self.assertIsNone(row["last_nudge"])
		self.assertIsNone(row["mobile_no"])
		self.assertEqual(
			row["progress"][self.course_x],
			{
				"enrolled": True,
				"lessons_completed": 1,
				"total_lessons": 2,
				"percent": 50,
				"completed_on": None,
				"certificate": None,
				"certificate_expires": None,
			},
		)
		self.assertEqual(
			row["progress"][self.course_z],
			{
				"enrolled": False,
				"lessons_completed": 0,
				"total_lessons": 0,
				"percent": None,
				"completed_on": None,
				"certificate": None,
				"certificate_expires": None,
			},
		)

	def test_completed_on_is_the_latest_completed_lesson_of_a_finished_course(self):
		frappe.set_user(self.admin)
		row = self._rows_by_member(self.org)[self.completed]
		for course, lessons in ((self.course_x, self.lessons_x), (self.course_y, self.lessons_y)):
			stored = max(
				frappe.get_all(
					"LMS Course Progress",
					filters={"member": self.completed, "course": course, "lesson": ("in", lessons)},
					pluck="creation",
				)
			)
			self.assertEqual(str(row["progress"][course]["completed_on"]), str(stored))
		# A course the member is not enrolled in has nothing finished to date.
		self.assertIsNone(row["progress"][self.course_z]["completed_on"])

	def test_the_certificate_and_the_last_nudge_are_reported(self):
		frappe.set_user(self.admin)
		rows = self._rows_by_member(self.org)
		self.assertEqual(
			rows[self.certified]["progress"][self.course_x]["certificate"], self.certificate.name
		)
		self.assertEqual(
			str(rows[self.certified]["progress"][self.course_x]["certificate_expires"]),
			str(add_days(nowdate(), 200)),
		)
		self.assertEqual(str(rows[self.never]["last_nudge"]), str(self.nudge_never_at))
		self.assertEqual(str(rows[self.stalled]["last_nudge"]), str(self.nudge_stalled_at))
		self.assertIsNone(rows[self.completed]["last_nudge"])

	def test_certificates_are_bucketed_by_their_expiry(self):
		for tag, expiry in (
			("past", add_days(nowdate(), -10)),
			("soon", add_days(nowdate(), 45)),
			("boundary", add_days(nowdate(), 90)),
			("today", nowdate()),
			("none", None),
		):
			member = self._member(f"bucket-{tag}")
			self._create_enrollment(member, self.course_y)
			certificate = self._create_certificate(self.course_y, member)
			frappe.db.set_value(
				"LMS Certificate", certificate.name, {"organisation": self.org, "expiry_date": expiry}
			)
		frappe.set_user(self.admin)
		self.assertEqual(
			get_organisation_dashboard(self.org)["certificates"],
			# The fixture's certificate (valid, far off) and the no-expiry one are the valid two.
			{"valid": 2, "expiring_90d": 3, "expired": 1},
		)

	def _member(self, tag):
		member = self._create_user(
			f"od-{tag}-{self.hash}-{frappe.utils.random_string(4)}@example.com",
			"Org",
			tag.title(),
			["LMS Student"],
		).name
		self._add_member(self.org, member, "Learner")
		return member

	# The seven stages
	# ---------------

	def test_each_stage_on_one_member(self):
		course, lessons = self._organisation_course(f"Stages {self.hash}", lessons=2)
		never = self._member("stage-never")
		stalled = self._member("stage-stalled")
		certified = self._member("stage-certified")
		completed = self._member("stage-completed")
		not_started = self._member("stage-not-started")
		in_progress = self._member("stage-in-progress")
		not_enrolled = self._member("stage-not-enrolled")

		self._create_enrollment(never, course)
		# Signed in, enrolled, and quiet since an enrollment well past the two weeks.
		enrollment = self._create_enrollment(stalled, course)
		frappe.db.set_value(
			"LMS Enrollment",
			enrollment.name,
			"creation",
			add_days(now_datetime(), -20),
			update_modified=False,
		)
		self._create_enrollment(certified, course)
		self._create_enrollment(completed, course)
		for lesson in lessons:
			self._complete_lesson(certified, course, lesson)
		for lesson in lessons:
			self._complete_lesson(completed, course, lesson)
		self._create_certificate(course, certified)
		self._create_enrollment(not_started, course)
		self._create_enrollment(in_progress, course)
		self._complete_lesson(in_progress, course, lessons[0])
		for member in (stalled, certified, completed, not_started, in_progress, not_enrolled):
			self._sign_in(member)

		frappe.set_user(self.admin)
		rows = self._rows_by_member(self.org)
		self.assertEqual(rows[never]["stage"], "never_signed_in")
		self.assertEqual(rows[stalled]["stage"], "stalled")
		self.assertEqual(rows[certified]["stage"], "certified")
		self.assertEqual(rows[completed]["stage"], "completed")
		self.assertEqual(rows[not_started]["stage"], "not_started")
		self.assertEqual(rows[in_progress]["stage"], "in_progress")
		# Signed in and enrolled in none of the organisation's courses: an Admin, or a
		# member still waiting for a course.
		self.assertEqual(rows[not_enrolled]["stage"], "not_enrolled")

	# Ordering and paging
	# -------------------

	def test_sorting_and_paging(self):
		frappe.set_user(self.admin)
		# The base order: by member name, the Admin and the Supervisor among them.
		base = [
			"Alpha Never",
			"Bravo Progress",
			"Charlie Stalled",
			"Delta Done",
			"Echo Cert",
			"Org Admin",
			"Org Super",
		]
		self.assertEqual(self._names(get_organisation_progress(self.org)), base)
		self.assertEqual(self._names(get_organisation_progress(self.org, order="desc")), base[::-1])
		self.assertEqual(
			self._names(get_organisation_progress(self.org, order_by="member_name", order="desc")), base[::-1]
		)

		# Course X percents: Alpha and the staff 0, Bravo and Charlie 50, Delta and Echo 100.
		self.assertEqual(
			self._names(get_organisation_progress(self.org, order_by=f"progress:{self.course_x}")),
			[
				"Alpha Never",
				"Org Admin",
				"Org Super",
				"Bravo Progress",
				"Charlie Stalled",
				"Delta Done",
				"Echo Cert",
			],
		)
		self.assertEqual(
			self._names(
				get_organisation_progress(self.org, order_by=f"progress:{self.course_x}", order="desc")
			),
			[
				"Delta Done",
				"Echo Cert",
				"Bravo Progress",
				"Charlie Stalled",
				"Alpha Never",
				"Org Admin",
				"Org Super",
			],
		)
		# Course Z has no lessons, so every percent is null: nulls last ascending and first
		# descending leave the base order standing either way.
		self.assertEqual(
			self._names(get_organisation_progress(self.org, order_by=f"progress:{self.course_z}")), base
		)
		self.assertEqual(
			self._names(
				get_organisation_progress(self.org, order_by=f"progress:{self.course_z}", order="desc")
			),
			base,
		)

		# Last active: Charlie's is twenty days old, the nulls of the staff and Alpha fall in last.
		self.assertEqual(
			self._names(get_organisation_progress(self.org, order_by="last_active")),
			[
				"Charlie Stalled",
				"Bravo Progress",
				"Delta Done",
				"Echo Cert",
				"Alpha Never",
				"Org Admin",
				"Org Super",
			],
		)
		self.assertEqual(
			self._names(get_organisation_progress(self.org, order_by="last_active", order="desc")),
			[
				"Alpha Never",
				"Org Admin",
				"Org Super",
				"Echo Cert",
				"Delta Done",
				"Bravo Progress",
				"Charlie Stalled",
			],
		)

		# The stage, in the order the stages are judged: the people who need a hand first.
		# The two staff never signed in either, and keep the name order among equals.
		self.assertEqual(
			self._names(get_organisation_progress(self.org, order_by="stage")),
			[
				"Alpha Never",
				"Org Admin",
				"Org Super",
				"Charlie Stalled",
				"Echo Cert",
				"Delta Done",
				"Bravo Progress",
			],
		)
		self.assertEqual(
			self._names(get_organisation_progress(self.org, order_by="role")),
			[
				"Org Admin",
				"Alpha Never",
				"Bravo Progress",
				"Charlie Stalled",
				"Delta Done",
				"Echo Cert",
				"Org Super",
			],
		)

		page = get_organisation_progress(self.org, start=2, page_length=2)
		self.assertEqual(page["total"], 7)
		self.assertEqual(self._names(page), ["Charlie Stalled", "Delta Done"])
		last = get_organisation_progress(self.org, start=6, page_length=5)
		self.assertEqual(last["total"], 7)
		self.assertEqual(self._names(last), ["Org Super"])
		clamped = get_organisation_progress(self.org, page_length=1000)
		self.assertEqual(clamped["total"], 7)
		self.assertEqual(len(clamped["rows"]), 7)

	def test_the_course_filter_keeps_only_members_enrolled_in_it(self):
		frappe.set_user(self.admin)
		result = get_organisation_progress(self.org, course=self.course_y)
		self.assertEqual(result["total"], 2)
		self.assertEqual(self._names(result), ["Charlie Stalled", "Delta Done"])
		self.assertTrue(all(row["progress"][self.course_y]["enrolled"] for row in result["rows"]))

	def test_the_stage_filter_keeps_only_that_stage(self):
		frappe.set_user(self.admin)
		result = get_organisation_progress(self.org, stage="stalled")
		self.assertEqual(result["total"], 1)
		self.assertEqual(self._names(result), ["Charlie Stalled"])

	def test_the_search_filters_on_name_and_email(self):
		frappe.set_user(self.admin)
		self.assertEqual(self._names(get_organisation_progress(self.org, search="delta")), ["Delta Done"])
		self.assertEqual(
			self._names(get_organisation_progress(self.org, search=f"od-stalled-{self.hash}")),
			["Charlie Stalled"],
		)

	def test_bad_arguments_are_refused(self):
		frappe.set_user(self.admin)
		for kwargs in (
			{"course": f"Nope-{self.hash}"},
			{"course": self.course_other},
			{"stage": "finished"},
			{"order_by": "member"},
			{"order_by": f"progress:Nope-{self.hash}"},
			{"order": "descending"},
			{"order": None},
		):
			with self.subTest(**kwargs), self.assertRaises(frappe.ValidationError):
				get_organisation_progress(self.org, **kwargs)
		with self.assertRaises(frappe.ValidationError):
			export_organisation_progress(self.org, file_format="pdf")

	# The export
	# ----------

	def test_the_export_sends_the_grid_as_csv(self):
		self.addCleanup(
			frappe.response.update, result=None, filename=None, filecontent=None, doctype=None, type=None
		)
		frappe.set_user(self.admin)
		export_organisation_progress(self.org, file_format="csv")

		self.assertEqual(frappe.response.type, "csv")
		self.assertEqual(frappe.response.doctype, f"OdA-{self.hash}-progress.csv")
		lines = frappe.response.result[len(EXCEL_MARK) :].splitlines()
		self.assertEqual(len(lines), 8)
		self.assertEqual(
			lines[0],
			(
				'"Member","Email","Role","Stage","Last sign-in","Last active","Last nudged","Phone",'
				f'"OdX {self.hash} (%)","OdX {self.hash} certificate expires",'
				f'"OdY {self.hash} (%)","OdY {self.hash} certificate expires",'
				f'"OdZ {self.hash} (%)","OdZ {self.hash} certificate expires"'
			),
		)

		def stamp(value):
			return get_datetime(value).strftime("%d/%m/%Y %H:%M")

		# Alpha: never signed in nor active, nudged once for it, no percent anywhere
		# except the zeros of the two courses that have lessons.
		never_nudged = frappe.db.get_value(
			"LMS Nudge", {"organisation": self.org, "member": self.never}, "sent_on"
		)
		self.assertEqual(
			lines[1],
			(
				f'"Alpha Never","od-never-{self.hash}@example.com","Learner","Never signed in","","",'
				f'"{stamp(never_nudged)}","",0,"",0,"","",""'
			),
		)
		# Delta: signed in and active today, done with both his courses, never nudged,
		# no certificate, so the expiry columns stay empty.
		sign_in = frappe.db.get_value("User", self.completed, "last_login")
		last_active = max(
			frappe.get_all("LMS Course Progress", filters={"member": self.completed}, pluck="modified")
		)
		self.assertEqual(
			lines[4],
			(
				f'"Delta Done","od-done-{self.hash}@example.com","Learner","Completed",'
				f'"{stamp(sign_in)}","{stamp(last_active)}","","",100,"",100,"","",""'
			),
		)

	def test_the_export_sends_the_grid_as_excel(self):
		self.addCleanup(
			frappe.response.update, result=None, filename=None, filecontent=None, doctype=None, type=None
		)
		frappe.set_user(self.admin)
		export_organisation_progress(self.org)

		self.assertEqual(frappe.response.type, "binary")
		self.assertEqual(frappe.response.filename, f"OdA-{self.hash}-progress.xlsx")
		# An xlsx file is a zip archive.
		self.assertEqual(bytes(frappe.response.filecontent)[:2], b"PK")
