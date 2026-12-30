import frappe

from lms.lms.course_versions import get_version_lessons, get_versions, publish_version, stamp_completion
from lms.lms.test_helpers import BaseTestUtils


class TestCourseVersions(BaseTestUtils):
	def setUp(self):
		super().setUp()
		key = frappe.generate_hash(length=6).lower()
		self.learner = self._create_user(f"ver-{key}@example.com", "Vik", "Shah", ["LMS Student"]).name
		self.course = self._create_course(f"Versions {key}").name
		chapter = self._create_chapter(f"Ch {key}", self.course)
		self.lesson = self._create_lesson(f"Procedure {key}", chapter.name, self.course)
		chapter.append("lessons", {"lesson": self.lesson.name})
		chapter.save(ignore_permissions=True)
		if not frappe.db.exists("Chapter Reference", {"parent": self.course, "chapter": chapter.name}):
			course = frappe.get_doc("LMS Course", self.course)
			course.append("chapters", {"chapter": chapter.name})
			course.save(ignore_permissions=True)
		self.enrollment = frappe.get_doc(
			{"doctype": "LMS Enrollment", "course": self.course, "member": self.learner}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _edit(self, text):
		frappe.db.set_value("Course Lesson", self.lesson.name, "content", text)

	def test_a_completion_keeps_the_version_and_its_lessons(self):
		self._edit("old steps")
		stamp_completion(self.enrollment.name, self.course)
		self._edit("new steps")
		self.assertEqual(publish_version(self.course, "New curing steps")["version"], 2)
		stamp_completion(self.enrollment.name, self.course)

		self.assertEqual(frappe.db.get_value("LMS Enrollment", self.enrollment.name, "completed_version"), 1)
		self.assertEqual(get_version_lessons(self.course, 1)[0]["content"], "old steps")
		self.assertEqual(get_version_lessons(self.course, 2)[0]["content"], "new steps")
		self.assertEqual([row.version for row in get_versions(self.course)["history"]], [2, 1])

	def test_a_new_version_needs_a_reason_and_staff(self):
		self.assertRaises(frappe.ValidationError, publish_version, self.course, "  ")
		frappe.set_user(self.learner)
		self.assertRaises(frappe.PermissionError, publish_version, self.course, "x")
		self.assertRaises(frappe.PermissionError, get_version_lessons, self.course, 1)
