import frappe
from frappe.utils import flt

from lms.lms.api import track_video_watch_duration
from lms.lms.test_helpers import BaseTestUtils
from lms.lms.utils import get_video_details
from lms.patches.v16_0.prune_blob_watch_rows import execute as prune_blob_watch_rows


class TestVideoWatchDuration(BaseTestUtils):
	"""Asset-keyed watch tracking: the protected players report the stable asset
	name as the key, and every row remembers where the learner paused."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.instructor = cls._create_user(
			"frappe@example.com", "Frappe", "Admin", ["Course Creator", "Moderator"]
		)
		cls.student = cls._create_user("student1@example.com", "Ashley", "Smith", ["LMS Student"])
		cls.course = cls._create_course()
		cls.chapter = cls._create_chapter("Chapter 1", cls.course.name)
		cls.lesson = cls._create_lesson("Lesson 1", cls.chapter.name, cls.course.name)
		# track_video_watch_duration requires lesson access, so the student is enrolled.
		cls._create_enrollment(cls.student.email, cls.course.name)

	def setUp(self):
		super().setUp()
		frappe.set_user(self.student.email)

	def _watch_rows(self, source=None):
		filters = {"lesson": self.lesson.name, "member": self.student.email}
		if source:
			filters["source"] = source
		return frappe.get_all(
			"LMS Video Watch Duration",
			filters=filters,
			fields=["name", "source", "watch_time", "last_position"],
		)

	def _track(self, payload):
		track_video_watch_duration(self.lesson.name, [payload])

	def test_track_by_asset_creates_stable_row(self):
		# The player reports the ephemeral blob: src as source but the stable
		# asset name as asset; the stored row must key on the asset.
		self._track({"source": "blob:xyz", "asset": "MA-2026-00042", "watch_time": 30, "last_position": 25})
		rows = self._watch_rows("MA-2026-00042")
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].source, "MA-2026-00042")
		self.assertEqual(flt(rows[0].last_position), 25)

		# A second report for the same asset updates that one row; nothing new appears
		# and no row keeps the blob: key.
		self._track({"source": "blob:xyz", "asset": "MA-2026-00042", "watch_time": 10, "last_position": 10})
		self.assertEqual(len(self._watch_rows("MA-2026-00042")), 1)
		self.assertEqual(len(self._watch_rows("blob:xyz")), 0)

	def test_watch_time_monotonic_last_position_latest(self):
		self._track({"source": "a.mp4", "watch_time": 30, "last_position": 30})
		# The learner reopens the video and rewinds: watch_time keeps its max,
		# last_position follows the newest report.
		self._track({"source": "a.mp4", "watch_time": 10, "last_position": 10})

		rows = self._watch_rows("a.mp4")
		self.assertEqual(len(rows), 1)
		self.assertEqual(flt(rows[0].watch_time), 30)
		self.assertEqual(flt(rows[0].last_position), 10)

	def test_get_video_details_returns_last_position(self):
		self._track({"source": "c.mp4", "watch_time": 45, "last_position": 33.5})

		details = get_video_details(self.lesson.name, self.course.name)
		row = next(video for video in details if video.source == "c.mp4")
		self.assertIn("last_position", row)
		self.assertEqual(flt(row.last_position), 33.5)

	def test_prune_patch_removes_blob_rows(self):
		def make_row(source):
			doc = frappe.new_doc("LMS Video Watch Duration")
			doc.lesson = self.lesson.name
			doc.source = source
			doc.watch_time = 5
			doc.member = self.student.email
			doc.save()
			return doc.name

		blob_row = make_row("blob:abc")
		asset_row = make_row("MA-2026-00042")

		prune_blob_watch_rows()

		self.assertFalse(frappe.db.exists("LMS Video Watch Duration", blob_row))
		self.assertTrue(frappe.db.exists("LMS Video Watch Duration", asset_row))
