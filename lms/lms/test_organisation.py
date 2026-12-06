import frappe

from lms.lms.doctype.lms_batch.lms_batch import get_permission_query_conditions as batch_query_conditions
from lms.lms.permissions import (
	can_manage_organisation,
	course_query_conditions,
	is_organisation_admin,
	is_organisation_supervisor,
	organisation_member_filter,
	organisation_of_batch,
	organisation_of_course,
	user_organisations,
)
from lms.lms.test_helpers import BaseTestUtils


class TestOrganisation(BaseTestUtils):
	"""An organisation is a client of ConcreteInfo.

	People belong to one through a membership row that carries a role, so one
	person can be the Admin of one organisation and a Supervisor of another. The
	single `lms_organisation` link on User follows that table.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6)
		cls.hash = hash

		cls.admin = cls._create_user(
			f"org-admin-{hash}@example.com", "Org", "Admin", ["LMS Organisation Admin"]
		).name
		cls.supervisor = cls._create_user(
			f"org-super-{hash}@example.com", "Org", "Super", ["LMS Organisation Supervisor"]
		).name
		cls.other_admin = cls._create_user(
			f"org-other-{hash}@example.com", "Org", "Other", ["LMS Organisation Admin"]
		).name
		cls.unrelated = cls._create_user(f"org-none-{hash}@example.com", "Org", "None", ["LMS Student"]).name
		cls.moderator = cls._create_user(f"org-mod-{hash}@example.com", "Org", "Mod", ["Moderator"]).name

		cls.org_a = cls._create_organisation(f"OrgA-{hash}")
		cls.org_b = cls._create_organisation(f"OrgB-{hash}")

		cls._add_member(cls.org_a, cls.admin, "Admin")
		cls._add_member(cls.org_a, cls.supervisor, "Supervisor")
		cls._add_member(cls.org_b, cls.other_admin, "Admin")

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
	def _add_member(cls, organisation, member, role="Supervisor", **kwargs):
		doc = frappe.get_doc(
			{
				"doctype": "LMS Organisation Member",
				"organisation": organisation,
				"member": member,
				"role": role,
				**kwargs,
			}
		)
		doc.insert()
		return doc

	@classmethod
	def _temp_user(cls, label, roles=("LMS Student",)):
		"""A user of this test's own, so two tests never share one."""
		cls._temp_users = getattr(cls, "_temp_users", 0) + 1
		email = f"org-{label}-{cls.hash}-{cls._temp_users}@example.com"
		return cls._create_user(email, "Org", label.title(), list(roles)).name

	@classmethod
	def _organisation_course(cls, title, organisation=None, published=0):
		course = cls._create_course(title=title, instructor=cls.moderator)
		frappe.db.set_value("LMS Course", course.name, {"published": published, "organisation": organisation})
		return course.name

	@classmethod
	def _organisation_batch(cls, title, course, organisation=None, published=0):
		evaluator = cls._create_evaluator(evaluator_email=cls.moderator).name
		batch = cls._create_batch(course, instructor=cls.moderator, title=title, evaluator=evaluator)
		frappe.db.set_value("LMS Batch", batch.name, {"published": published, "organisation": organisation})
		return batch.name

	def _list_rows(self, doctype, condition):
		"""The rows a list query returns for this condition, the way the framework
		applies it: an empty condition narrows nothing."""
		if not condition:
			return frappe.get_all(doctype, pluck="name")
		return frappe.db.sql(f"select name from `tab{doctype}` where {condition}", pluck=True)

	def test_a_membership_sets_the_members_organisation(self):
		user = self._temp_user("temp")

		self._add_member(self.org_a, user, "Supervisor")

		self.assertEqual(frappe.db.get_value("User", user, "lms_organisation"), self.org_a)

	def test_removing_the_membership_clears_the_users_organisation(self):
		user = self._temp_user("temp")
		membership = self._add_member(self.org_a, user, "Supervisor")

		membership.delete()

		self.assertIsNone(frappe.db.get_value("User", user, "lms_organisation"))

	def test_deactivating_the_membership_clears_the_users_organisation(self):
		user = self._temp_user("temp")
		membership = self._add_member(self.org_a, user, "Supervisor")

		membership.active = 0
		membership.save()

		self.assertIsNone(frappe.db.get_value("User", user, "lms_organisation"))

	def test_moving_a_membership_leaves_the_old_member_in_step(self):
		"""A row moved to another person takes the new member's organisation and
		gives the old one theirs back."""
		user = self._temp_user("moved")
		other = self._temp_user("stayed")
		membership = self._add_member(self.org_a, user, "Supervisor")
		self.assertEqual(frappe.db.get_value("User", user, "lms_organisation"), self.org_a)

		membership.member = other
		membership.save()

		self.assertIsNone(frappe.db.get_value("User", user, "lms_organisation"))
		self.assertEqual(frappe.db.get_value("User", other, "lms_organisation"), self.org_a)

	def test_the_admin_organisation_wins_for_a_member_of_two(self):
		"""The rule for a person who belongs to two organisations: the one they
		administer, whichever row was written first."""
		first = self._temp_user("two")
		self._add_member(self.org_a, first, "Admin")
		self._add_member(self.org_b, first, "Supervisor")

		second = self._temp_user("two")
		self._add_member(self.org_b, second, "Supervisor")
		self._add_member(self.org_a, second, "Admin")

		self.assertEqual(frappe.db.get_value("User", first, "lms_organisation"), self.org_a)
		self.assertEqual(frappe.db.get_value("User", second, "lms_organisation"), self.org_a)

	def test_without_an_admin_row_the_newest_membership_wins(self):
		user = self._temp_user("two")

		self._add_member(self.org_a, user, "Supervisor")
		self._add_member(self.org_b, user, "Supervisor")

		self.assertEqual(frappe.db.get_value("User", user, "lms_organisation"), self.org_b)

	def test_user_organisations_lists_the_memberships(self):
		self.assertEqual(user_organisations(self.admin), [self.org_a])
		self.assertEqual(user_organisations(self.supervisor), [self.org_a])
		self.assertEqual(user_organisations(self.other_admin), [self.org_b])
		self.assertEqual(user_organisations(self.unrelated), [])
		self.assertEqual(user_organisations("Guest"), [])

	def test_the_role_checks_need_a_membership(self):
		self.assertTrue(is_organisation_admin(self.admin))
		self.assertTrue(is_organisation_supervisor(self.supervisor))
		self.assertFalse(is_organisation_admin(self.supervisor))
		self.assertFalse(is_organisation_supervisor(self.admin))

		for user in (self.unrelated, "Guest"):
			with self.subTest(user=user):
				self.assertFalse(is_organisation_admin(user))
				self.assertFalse(is_organisation_supervisor(user))

	def test_can_manage_organisation_is_the_admin_of_the_owning_organisation(self):
		course = self._organisation_course(f"Org Course {self.hash}", organisation=self.org_a)
		batch = self._organisation_batch(f"Org Batch {self.hash}", course, organisation=self.org_a)

		self.assertTrue(can_manage_organisation(course, user=self.admin))
		self.assertTrue(can_manage_organisation(batch, user=self.admin))

		# A Supervisor observes; another organisation's Admin manages nothing here.
		self.assertFalse(can_manage_organisation(course, user=self.supervisor))
		self.assertFalse(can_manage_organisation(batch, user=self.supervisor))
		self.assertFalse(can_manage_organisation(course, user=self.other_admin))
		self.assertFalse(can_manage_organisation(batch, user=self.other_admin))
		self.assertFalse(can_manage_organisation(course, user=self.unrelated))

	def test_a_course_of_no_organisation_is_nobody_s_to_manage(self):
		course = self._organisation_course(f"Public Course {self.hash}")

		self.assertIsNone(organisation_of_course(course))
		self.assertFalse(can_manage_organisation(course, user=self.admin))

	def test_a_batch_inherits_the_organisation_of_its_courses(self):
		course = self._organisation_course(f"Inherited Course {self.hash}", organisation=self.org_a)
		batch = self._organisation_batch(f"Inherited Batch {self.hash}", course, organisation=None)
		# The batch names no organisation of its own, so it takes the one of its course.
		frappe.db.set_value("LMS Batch", batch, "organisation", None)

		self.assertEqual(organisation_of_batch(batch), self.org_a)
		self.assertTrue(can_manage_organisation(batch, user=self.admin))
		self.assertFalse(can_manage_organisation(batch, user=self.other_admin))

	def test_the_course_list_is_scoped_to_the_organisation(self):
		mine = self._organisation_course(f"Scoped Course {self.hash}", organisation=self.org_a)
		theirs = self._organisation_course(f"Other Course {self.hash}", organisation=self.org_b)
		public = self._organisation_course(f"Public Course {self.hash}", published=1)

		rows = self._list_rows("LMS Course", course_query_conditions(self.admin))
		self.assertIn(mine, rows)
		self.assertNotIn(theirs, rows)

		moderator_rows = self._list_rows("LMS Course", course_query_conditions(self.moderator))
		self.assertIn(mine, moderator_rows)
		self.assertIn(theirs, moderator_rows)
		self.assertIn(public, moderator_rows)

	def test_the_batch_list_is_scoped_to_the_organisation(self):
		course_a = self._organisation_course(f"Scoped Course {self.hash}", organisation=self.org_a)
		course_b = self._organisation_course(f"Other Course {self.hash}", organisation=self.org_b)
		mine = self._organisation_batch(f"Scoped Batch {self.hash}", course_a, organisation=self.org_a)
		# A batch that names no organisation of its own takes the one of its course.
		inherited = self._organisation_batch(f"Inherited Batch {self.hash}", course_a, organisation=None)
		theirs = self._organisation_batch(f"Other Batch {self.hash}", course_b, organisation=self.org_b)

		rows = self._list_rows("LMS Batch", batch_query_conditions(self.admin))
		self.assertIn(mine, rows)
		self.assertIn(inherited, rows)
		self.assertNotIn(theirs, rows)

		other_rows = self._list_rows("LMS Batch", batch_query_conditions(self.other_admin))
		self.assertIn(theirs, other_rows)
		self.assertNotIn(mine, other_rows)
		self.assertNotIn(inherited, other_rows)

		moderator_rows = self._list_rows("LMS Batch", batch_query_conditions(self.moderator))
		self.assertIn(mine, moderator_rows)
		self.assertIn(inherited, moderator_rows)
		self.assertIn(theirs, moderator_rows)

	def test_the_member_list_is_scoped_to_the_organisation(self):
		filter = organisation_member_filter(self.admin)
		self.assertEqual(filter, {"organisation": ("in", [self.org_a])})

		rows = frappe.get_all("LMS Organisation Member", filters=filter, pluck="organisation")
		self.assertEqual(set(rows), {self.org_a})

	def test_the_member_rows_are_read_only_across_organisations(self):
		"""The single-document rule: the people of an organisation read its member
		rows, and only its Admins change them."""
		from lms.lms.permissions import organisation_member_has_permission

		row = frappe.get_doc(
			"LMS Organisation Member", {"organisation": self.org_a, "member": self.supervisor}
		)

		self.assertTrue(organisation_member_has_permission(row, "read", user=self.supervisor))
		self.assertFalse(organisation_member_has_permission(row, "write", user=self.supervisor))
		self.assertTrue(organisation_member_has_permission(row, "write", user=self.admin))
		self.assertFalse(organisation_member_has_permission(row, "read", user=self.other_admin))
		self.assertFalse(organisation_member_has_permission(row, "read", user=self.unrelated))

	def test_the_users_organisation_is_not_in_the_member_projection(self):
		"""The member list projects a fixed set of fields. The tenant key is not
		among them, so a caller who may pick a user learns nothing about it."""
		from lms.lms.api import get_member

		frappe.set_user(self.moderator)

		row = get_member(self.admin)

		self.assertNotIn("lms_organisation", row)
		self.assertNotIn("lms_organisation", get_member(self.unrelated))

	def test_a_second_membership_of_the_same_organisation_is_refused(self):
		"""One active row per member per organisation: a second one would make
		"which organisation is this person in?" answerable two ways."""
		with self.assertRaises(frappe.ValidationError):
			self._add_member(self.org_a, self.supervisor, "Admin")

	def test_the_organisation_roles_are_created_and_invitable(self):
		from lms import hooks
		from lms.install import create_lms_roles

		frappe.db.delete(
			"Role", {"role_name": ("in", ("LMS Organisation Admin", "LMS Organisation Supervisor"))}
		)
		self.assertFalse(frappe.db.exists("Role", "LMS Organisation Admin"))

		create_lms_roles()

		self.assertTrue(frappe.db.exists("Role", "LMS Organisation Admin"))
		self.assertTrue(frappe.db.exists("Role", "LMS Organisation Supervisor"))
		self.assertEqual(frappe.db.get_value("Role", "LMS Organisation Admin", "desk_access"), 0)
		self.assertEqual(frappe.db.get_value("Role", "LMS Organisation Supervisor", "desk_access"), 0)

		for role in ("LMS Organisation Admin", "LMS Organisation Supervisor"):
			with self.subTest(role=role):
				self.assertIn(role, hooks.user_invitation["allowed_roles"]["System Manager"])
				self.assertIn(role, hooks.user_invitation["allowed_roles"]["Moderator"])


class TestOrganisationScoping(BaseTestUtils):
	"""An organisation is a client of ConcreteInfo.

	Its contact details and its notes are not every other client's business, so
	an organisation staff member reads their own organisation only.
	"""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		hash = frappe.generate_hash(length=6)
		cls.hash = hash

		cls.admin = cls._create_user(
			f"org-scope-admin-{hash}@example.com", "Scope", "Admin", ["LMS Organisation Admin"]
		).name
		cls.other_admin = cls._create_user(
			f"org-scope-other-{hash}@example.com", "Scope", "Other", ["LMS Organisation Admin"]
		).name
		cls.moderator = cls._create_user(
			f"org-scope-mod-{hash}@example.com", "Scope", "Mod", ["Moderator"]
		).name

		cls.org_a = cls._create_organisation(f"ScopeA-{hash}")
		cls.org_b = cls._create_organisation(f"ScopeB-{hash}")

		frappe.get_doc(
			{
				"doctype": "LMS Organisation Member",
				"organisation": cls.org_a,
				"member": cls.admin,
				"role": "Admin",
				"active": 1,
			}
		).insert()

	@classmethod
	def _create_user(cls, email, first, last, roles):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first,
				"last_name": last,
				"roles": [{"role": role} for role in roles],
			}
		).insert()
		return user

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

	def test_the_organisation_list_is_scoped(self):
		"""An organisation Admin sees their own organisation and no other.

		`frappe.get_list` is the read path the framework applies the query
		conditions to; `frappe.get_all` ignores permissions and would show
		every client's record.
		"""
		frappe.set_user(self.admin)
		names = frappe.get_list("LMS Organisation", pluck="name")
		self.assertIn(self.org_a, names)
		self.assertNotIn(self.org_b, names)

	def test_another_organisation_is_not_readable(self):
		frappe.set_user(self.admin)
		self.assertFalse(frappe.has_permission("LMS Organisation", "read", doc=self.org_b))

	def test_their_own_organisation_is_readable(self):
		frappe.set_user(self.admin)
		self.assertTrue(frappe.has_permission("LMS Organisation", "read", doc=self.org_a))

	def test_another_admins_organisation_is_not_readable(self):
		frappe.set_user(self.other_admin)
		self.assertFalse(frappe.has_permission("LMS Organisation", "read", doc=self.org_a))

	def test_a_moderator_sees_every_organisation(self):
		"""The staff who run the site see all of them."""
		frappe.set_user(self.moderator)
		names = frappe.get_list("LMS Organisation", pluck="name")
		self.assertIn(self.org_a, names)
		self.assertIn(self.org_b, names)

	def test_the_organisation_record_is_read_only_for_its_staff(self):
		"""The record is ours to keep, not the organisation's to edit."""
		frappe.set_user(self.admin)
		self.assertFalse(frappe.has_permission("LMS Organisation", "write", doc=self.org_a))
		self.assertFalse(frappe.has_permission("LMS Organisation", "delete", doc=self.org_a))

	def test_a_user_with_no_organisation_sees_none(self):
		"""An Admin of no organisation has the role but no membership, so the
		list is empty for them."""
		frappe.set_user(self.other_admin)
		self.assertEqual(frappe.get_list("LMS Organisation", pluck="name"), [])

	def test_the_site_staff_read_the_client_records_but_cannot_change_them(self):
		"""A Moderator runs the courses of every client, so they read the client
		list. Who our clients are is the superadmin's record, so they hold no
		write right over it."""
		frappe.set_user(self.moderator)
		self.assertTrue(frappe.has_permission("LMS Organisation", "read", doc=self.org_a))
		self.assertFalse(frappe.has_permission("LMS Organisation", "write", doc=self.org_a))
		self.assertFalse(frappe.has_permission("LMS Organisation", "delete", doc=self.org_a))

		member = frappe.get_doc("LMS Organisation Member", {"organisation": self.org_a})
		self.assertTrue(frappe.has_permission("LMS Organisation Member", "read", doc=member))
		self.assertFalse(frappe.has_permission("LMS Organisation Member", "write", doc=member))
		self.assertFalse(frappe.has_permission("LMS Organisation Member", "delete", doc=member))

	def test_the_organisation_admin_can_change_their_own_membership(self):
		"""The people of an organisation keep their own member rows; the
		superadmin's registry is not theirs to rewrite."""
		frappe.set_user(self.admin)
		member = frappe.get_doc("LMS Organisation Member", {"organisation": self.org_a})
		self.assertTrue(frappe.has_permission("LMS Organisation Member", "write", doc=member))
		self.assertFalse(frappe.has_permission("LMS Organisation", "write", doc=self.org_a))

	def test_a_member_row_carries_the_person_s_name(self):
		"""The row is named by a hash, so the name is what the list shows."""
		row = frappe.get_doc("LMS Organisation Member", {"organisation": self.org_a})
		self.assertEqual(row.member_name, frappe.db.get_value("User", self.admin, "full_name"))

	def test_a_guest_cannot_list_the_organisations(self):
		"""The list is not a public one."""
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			frappe.get_list("LMS Organisation", pluck="name")
