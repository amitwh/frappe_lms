"""Repeatable site seed for the 360px Playwright acceptance spec.

Feeds ``e2e/lesson-mobile-360.spec.ts`` with the real state it needs: a
published course (one video lesson, one plain lesson, one protected-video
lesson), an enrolled learner with a password, a Ready media asset for the
captions scenario, and a dwell time high enough that the lesson never
completes itself while the spec drives the video.

Run it on the docker bench (``apps/lms`` is the bind-mounted repo, so the
``e2e`` package is importable as a top-level module; ``frappe.get_attr``
refuses non-app first segments, so the seed goes through the ``__import__``
form ``bench execute`` falls back to)::

    docker exec lms-test-bench bench --site lms.test execute "__import__('importlib').import_module('e2e.seed_phase1').seed"

The mp4 and the HLS segments it references must exist first (they are test
fixtures, generated once by ffmpeg and copied into the site's public files;
see the harness notes in the task run). Re-running is safe: every run first
deletes the previous seed's documents, so names, progress and watch rows come
back to a known state.
"""

import json

import frappe

LEARNER_EMAIL = "phase1-learner@example.com"
LEARNER_PASSWORD = "phase1-learner"
COURSE_TITLE = "Phase 1 Gate Course"
CHAPTER_ONE_TITLE = "Phase 1 Gate Chapter One"
CHAPTER_TWO_TITLE = "Phase 1 Gate Chapter Two"
LESSON_VIDEO_TITLE = "Continuity Video Lesson"
LESSON_PLAIN_TITLE = "After the Video Lesson"
LESSON_CAPTION_TITLE = "Captions Lesson"
VIDEO_URL = "/files/phase1/clip.mp4"
ASSET_ORIGINAL_NAME = "phase1-acceptance.mp4"

# EditorJS payload of a lesson saved by the course editor: an upload block
# (VideoBlock on the read path) plus a markdown block. Same shape the
# lesson editor writes, so the learner page renders the real components.
VIDEO_LESSON_CONTENT = json.dumps(
	{
		"time": 1766400000000,
		"blocks": [
			{
				"id": "phase1Video",
				"type": "upload",
				"data": {"file_url": VIDEO_URL, "file_type": "mp4", "quizzes": []},
			},
			{
				"id": "phase1VideoNote",
				"type": "markdown",
				"data": {"text": "Play the video to continue."},
			},
		],
		"version": "2.29.0",
	}
)


# The `protected_video` block: the learner render is the token-gated
# ProtectedVideoPlayer; the spec intercepts its token endpoints, so only the
# asset name has to be real.
def _caption_lesson_content(asset_name):
	return json.dumps(
		{
			"time": 1766400100000,
			"blocks": [
				{
					"id": "phase1Protected",
					"type": "protected_video",
					"data": {"asset": asset_name},
				},
				{
					"id": "phase1CaptionNote",
					"type": "markdown",
					"data": {"text": "Turn on subtitles from the CC menu."},
				},
			],
			"version": "2.29.0",
		}
	)


PLAIN_LESSON_CONTENT = json.dumps(
	{
		"time": 1766400200000,
		"blocks": [
			{
				"id": "phase1NextNote",
				"type": "markdown",
				"data": {"text": "You reached the next lesson."},
			}
		],
		"version": "2.29.0",
	}
)


def _course_name():
	return frappe.db.get_value("LMS Course", {"title": COURSE_TITLE})


def clean():
	"""Delete the previous seed's documents. force=1 skips the link checks
	(lesson -> chapter -> course point at each other), since every doc here is
	seed-owned and nothing outside the seed links to any of them."""
	course = _course_name()
	if course:
		for name in frappe.get_all("Course Lesson", {"course": course}, pluck="name"):
			frappe.delete_doc("Course Lesson", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Course Chapter", {"course": course}, pluck="name"):
			frappe.delete_doc("Course Chapter", name, force=True, ignore_permissions=True)
		frappe.delete_doc("LMS Course", course, force=True, ignore_permissions=True)
	frappe.db.delete("LMS Video Watch Duration", {"member": LEARNER_EMAIL})
	frappe.db.delete("LMS Enrollment", {"member": LEARNER_EMAIL})
	if frappe.db.exists("LMS Profile", LEARNER_EMAIL):
		frappe.delete_doc("LMS Profile", LEARNER_EMAIL, force=True, ignore_permissions=True)
	if frappe.db.exists("User", LEARNER_EMAIL):
		frappe.delete_doc("User", LEARNER_EMAIL, force=True, ignore_permissions=True)
	for asset in frappe.get_all("LMS Media Asset", {"original_name": ASSET_ORIGINAL_NAME}, pluck="name"):
		frappe.db.delete("LMS Media Caption", {"parent": asset})
		frappe.delete_doc("LMS Media Asset", asset, force=True, ignore_permissions=True)


def _create_lesson(title, chapter, course, content):
	lesson = frappe.new_doc("Course Lesson")
	lesson.update(
		{
			"course": course,
			"chapter": chapter,
			"title": title,
			"content": content,
		}
	)
	lesson.save(ignore_permissions=True)
	return lesson


def _create_lesson_reference(chapter, lesson, idx):
	frappe.get_doc(
		{
			"doctype": "Lesson Reference",
			"lesson": lesson,
			"parent": chapter,
			"parenttype": "Course Chapter",
			"parentfield": "lessons",
			"idx": idx,
		}
	).insert(ignore_permissions=True)


def seed():
	frappe.set_user("Administrator")
	clean()

	# The learner the spec signs in as; a fresh password every run so a stale
	# row from an earlier experiment can never log in with old credentials.
	learner = frappe.new_doc("User")
	learner.update(
		{
			"email": LEARNER_EMAIL,
			"first_name": "Phase1",
			"last_name": "Learner",
			"user_type": "Website User",
			"send_welcome_email": False,
			"new_password": LEARNER_PASSWORD,
		}
	)
	learner.append("roles", {"role": "LMS Student"})
	learner.insert(ignore_permissions=True)

	course = frappe.new_doc("LMS Course")
	course.update(
		{
			"title": COURSE_TITLE,
			"short_introduction": "Seed course for the 360px acceptance spec.",
			"description": "Covers resume, completion card, captions and the quiz-in-video overlay.",
			"published": 1,
			"instructors": [{"instructor": "Administrator"}],
		}
	)
	course.insert(ignore_permissions=True)

	chapter_one = frappe.new_doc("Course Chapter")
	chapter_one.update({"course": course.name, "title": CHAPTER_ONE_TITLE})
	chapter_one.insert(ignore_permissions=True)

	chapter_two = frappe.new_doc("Course Chapter")
	chapter_two.update({"course": course.name, "title": CHAPTER_TWO_TITLE})
	chapter_two.insert(ignore_permissions=True)

	asset = frappe.new_doc("LMS Media Asset")
	asset.update(
		{
			"original_name": ASSET_ORIGINAL_NAME,
			"status": "Ready",
			"mime_type": "video/mp4",
		}
	)
	asset.insert(ignore_permissions=True)

	video_lesson = _create_lesson(LESSON_VIDEO_TITLE, chapter_one.name, course.name, VIDEO_LESSON_CONTENT)
	plain_lesson = _create_lesson(LESSON_PLAIN_TITLE, chapter_one.name, course.name, PLAIN_LESSON_CONTENT)
	caption_lesson = _create_lesson(
		LESSON_CAPTION_TITLE,
		chapter_two.name,
		course.name,
		_caption_lesson_content(asset.name),
	)

	_create_lesson_reference(chapter_one.name, video_lesson.name, 1)
	_create_lesson_reference(chapter_one.name, plain_lesson.name, 2)
	_create_lesson_reference(chapter_two.name, caption_lesson.name, 1)

	frappe.get_doc(
		{
			"doctype": "Chapter Reference",
			"chapter": chapter_one.name,
			"parent": course.name,
			"parenttype": "LMS Course",
			"parentfield": "chapters",
			"idx": 1,
		}
	).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "Chapter Reference",
			"chapter": chapter_two.name,
			"parent": course.name,
			"parenttype": "LMS Course",
			"parentfield": "chapters",
			"idx": 2,
		}
	).insert(ignore_permissions=True)

	enrollment = frappe.new_doc("LMS Enrollment")
	enrollment.update({"member": LEARNER_EMAIL, "course": course.name})
	enrollment.insert(ignore_permissions=True)

	# The dwell timer would complete lessons on its own after the default
	# 30 s and race the spec's video-driven completions; push it far out.
	settings = frappe.get_doc("LMS Settings")
	settings.lesson_dwell_time = 3600
	settings.save(ignore_permissions=True)

	frappe.db.commit()
	return {
		"course": course.name,
		"asset": asset.name,
		"learner": LEARNER_EMAIL,
		"lessons": [video_lesson.name, plain_lesson.name, caption_lesson.name],
	}
