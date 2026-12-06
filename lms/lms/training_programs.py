# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

"""Seed ConcreteInfo's twelve training programmes as LMS courses.

The programmes are ConcreteInfo's own offerings (the catalogue on
concreteinfo.in/services/technical-training.html). Each one is a Markdown file
under ``lms/lms/training/`` and, when it carries an assessment, a second file
next to it in the question-paper convention. This module parses those files and
writes the courses, so the catalogue is version-controlled with the app rather
than living only in one site's database.

The parser half (:func:`parse_programme`) is pure Python with no frappe import,
so the source format can be checked without a site. The seeding half runs the
app's own machinery -- ``markdown_to_blocks`` for lesson content,
``parse_question_paper`` for quizzes, ``api.create_lesson`` for the lesson
rows -- so nothing here bypasses a save-time rule.
"""

import json
import os
import time

import frappe
from frappe import _

from lms.lms.api import add_lesson
from lms.lms.api_authoring import _create_question
from lms.lms.content_source import markdown_to_blocks, parse_question_paper
from lms.lms.md import markdown_to_html
from lms.lms.training_source import ProgrammeError, parse_programme
from lms.lms.utils import get_lesson_count

# The Editor.js document version the app's own authoring endpoint writes.
EDITOR_VERSION = "2.29.0"

# Where the programme sources live, relative to the lms package.
PROGRAMMES_DIR = "training"


def programmes_path() -> str:
	"""The directory holding the programme source files."""
	return os.path.join(os.path.dirname(os.path.abspath(__file__)), PROGRAMMES_DIR)


def list_programme_files() -> list[str]:
	"""The programme source files, in catalogue order (TRN-001 first)."""
	directory = programmes_path()
	if not os.path.isdir(directory):
		return []
	files = [name for name in os.listdir(directory) if name.endswith(".md") and ".quiz." not in name]
	return sorted(files)


def read_programme_file(name: str) -> dict:
	"""Parse one programme file by name."""
	path = os.path.join(programmes_path(), name)
	with open(path, encoding="utf-8") as handle:
		return parse_programme(handle.read())


def quiz_file_for(programme_file: str) -> str | None:
	"""The question-paper file for a programme file, if it has one."""
	candidate = programme_file[: -len(".md")] + ".quiz.md"
	if os.path.isfile(os.path.join(programmes_path(), candidate)):
		return candidate
	return None


def seed_programmes(
	programme_files: list[str] | None = None,
	publish: bool = True,
	instructor: str | None = None,
) -> dict:
	"""Create or refresh the programme courses on this site.

	Idempotent: a course is matched on its title, a chapter on its title
	within the course and a lesson on its title within the chapter, so
	re-running refreshes the content in place instead of duplicating it.
	What the source no longer holds - a chapter, a lesson, a question - is
	removed, so the site ends up holding the source and nothing else.

	Returns the programmes written and the number of orphaned questions the
	sweep removed.
	"""
	files = programme_files if programme_files is not None else list_programme_files()
	if not files:
		raise ProgrammeError("No programme files were found.")

	instructor = instructor or _default_instructor()
	category = _ensure_category()

	summary = {}
	for name in files:
		programme = read_programme_file(name)
		course = _seed_programme(programme, publish=publish, instructor=instructor, category=category)
		summary[programme["programme"] or programme["title"]] = {
			"course": course,
			"title": programme["title"],
			"chapters": len(programme["chapters"]),
			"lessons": sum(len(chapter["lessons"]) for chapter in programme["chapters"]),
		}

	# The questions a re-seed replaced are held by no quiz, and the ones a
	# rewritten quiz dropped with it are the same kind of leftover. They go
	# once the programme set is written, so a quiz that is still being
	# seeded is never caught by the sweep.
	return {
		"programmes": summary,
		"orphan_questions_removed": _prune_orphan_questions(),
	}


def _seed_programme(programme: dict, *, publish: bool, instructor: str, category: str) -> str:
	"""Write one programme as a course, with its chapters, lessons and quiz."""
	existing = frappe.db.exists("LMS Course", {"title": programme["title"]})
	course = frappe.get_doc("LMS Course", existing) if existing else frappe.new_doc("LMS Course")

	course.update(
		{
			"title": programme["title"],
			"description": markdown_to_html(programme["description"]),
			"short_introduction": programme["short_introduction"],
			"tags": programme["tags"],
			"category": category,
			"published": 1 if publish else 0,
			# The catalogue sells a certificate on pass, so the course carries
			# the certification that issues one when the learner completes it.
			"enable_certification": 1,
		}
	)
	if not course.get("instructors"):
		course.append("instructors", {"instructor": instructor})
	course.save()

	for chapter_spec in programme["chapters"]:
		chapter = _ensure_chapter(course, chapter_spec["title"])
		_prune_lessons(chapter, chapter_spec)
		for lesson_spec in chapter_spec["lessons"]:
			_ensure_lesson(chapter, lesson_spec)
	_prune_chapters(course, programme)

	quiz_name = _seed_quiz(programme, course.name)
	if quiz_name:
		last_lesson = _last_lesson_of(course.name)
		if last_lesson:
			_attach_quiz(last_lesson, quiz_name, course.name)

	# The card's lesson count is a stored counter the statistics job refreshes;
	# a freshly seeded course would otherwise show a count from part-way
	# through the seed.
	frappe.db.set_value("LMS Course", course.name, {"lessons": get_lesson_count(course.name)})

	return course.name


def _ensure_chapter(course, title: str):
	"""The chapter of this title inside the course, created if it is missing."""
	existing = frappe.db.exists("Course Chapter", {"course": course.name, "title": title})
	if existing:
		return frappe.get_doc("Course Chapter", existing)

	chapter = frappe.new_doc("Course Chapter")
	chapter.update({"title": title, "course": course.name})
	chapter.insert()
	course.reload()
	course.append("chapters", {"chapter": chapter.name})
	course.save()
	return chapter


def _prune_chapters(course, programme: dict):
	"""Drop the chapters the source no longer has.

	A programme that is rewritten can lose a chapter or rename one. The old
	chapter would otherwise stay in the course's outline beside the new one,
	and the course would carry content the source no longer says it has.
	"""
	keep = {chapter_spec["title"] for chapter_spec in programme["chapters"]}
	for row in frappe.get_all(
		"Course Chapter", filters={"course": course.name}, fields=["name", "title"], limit=0
	):
		if row.title not in keep:
			frappe.delete_doc("Course Chapter", row.name, ignore_permissions=True)


def _prune_lessons(chapter, spec: dict):
	"""Drop the lessons of this chapter the source no longer has."""
	keep = {lesson_spec["title"] for lesson_spec in spec["lessons"]}
	for row in frappe.get_all(
		"Course Lesson", filters={"chapter": chapter.name}, fields=["name", "title"], limit=0
	):
		if row.title in keep:
			continue
		# The outline row links to the lesson, so it goes first - a lesson
		# that a row still points at cannot be deleted.
		frappe.db.delete("Lesson Reference", {"parent": chapter.name, "lesson": row.name})
		frappe.delete_doc("Course Lesson", row.name, ignore_permissions=True)

	# The remaining lessons are renumbered, so the outline has no gap where
	# the dropped lesson stood.
	remaining = frappe.get_all(
		"Lesson Reference", filters={"parent": chapter.name}, pluck="lesson", order_by="idx asc"
	)
	for idx, lesson in enumerate(remaining, start=1):
		frappe.db.set_value("Lesson Reference", {"lesson": lesson, "parent": chapter.name}, "idx", idx)


def _ensure_lesson(chapter, spec: dict):
	"""The lesson of this title inside the chapter, created if it is missing."""
	existing = frappe.db.exists("Course Lesson", {"chapter": chapter.name, "title": spec["title"]})
	if existing:
		lesson = frappe.get_doc("Course Lesson", existing)
	else:
		# add_lesson writes the Course Lesson and its Lesson Reference row in one
		# request, so the lesson is in the chapter's outline and not orphaned.
		idx = frappe.db.count("Lesson Reference", {"parent": chapter.name}) + 1
		name = add_lesson(spec["title"], chapter.name, chapter.course, idx)
		lesson = frappe.get_doc("Course Lesson", name)

	blocks = markdown_to_blocks(spec["body"])
	lesson.update(
		{
			"body": spec["body"],
			"content": json.dumps(
				{"time": int(time.time() * 1000), "version": EDITOR_VERSION, "blocks": blocks}
			),
		}
	)
	lesson.save()
	return lesson


def _seed_quiz(programme: dict, course_name: str) -> str | None:
	"""Create the programme's quiz from its question paper, if it has one."""
	programme_file = _programme_file_for(programme)
	if not programme_file:
		return None
	quiz_file = quiz_file_for(programme_file)
	if not quiz_file:
		return None

	with open(os.path.join(programmes_path(), quiz_file), encoding="utf-8") as handle:
		paper = handle.read()

	quiz_data = parse_question_paper(paper)
	if not quiz_data["title"]:
		raise ProgrammeError(f"{quiz_file} sets no quiz title.")
	if not quiz_data["questions"]:
		raise ProgrammeError(f"{quiz_file} has no questions.")

	existing = frappe.db.exists("LMS Quiz", {"title": quiz_data["title"], "course": course_name})
	superseded = []
	if existing:
		quiz = frappe.get_doc("LMS Quiz", existing)
		superseded = [row.question for row in quiz.questions]
		quiz.set("questions", [])
	else:
		quiz = frappe.new_doc("LMS Quiz")

	quiz.update(
		{
			"title": quiz_data["title"],
			"course": course_name,
			"passing_percentage": quiz_data["passing_percentage"] or 0,
			"total_marks": sum(question["marks"] for question in quiz_data["questions"]),
			"max_attempts": 0,
			"shuffle_questions": 1,
		}
	)
	for question in quiz_data["questions"]:
		name = _create_question(question)
		quiz.append("questions", {"question": name, "marks": question["marks"]})
	quiz.save()

	# The questions the new set replaces are removed, so a re-seed does not
	# leave the previous set behind as unreferenced rows. A question a
	# learner has already answered stays: their result points at it.
	in_use = _questions_in_use()
	for name in superseded:
		if name and name not in in_use and frappe.db.exists("LMS Question", name):
			frappe.delete_doc("LMS Question", name, ignore_permissions=True)
	return quiz.name


def _questions_in_use() -> set[str]:
	"""The questions a quiz holds, or a learner's result points at.

	A question a learner has answered is kept whatever the source says
	afterwards: the result names it, and dropping the question would take
	the record of that attempt with it.
	"""
	held = set(frappe.get_all("LMS Quiz Question", filters={"parenttype": "LMS Quiz"}, pluck="question"))
	held |= set(frappe.get_all("LMS Quiz Result", pluck="question_name"))
	return {name for name in held if name}


def _prune_orphan_questions() -> int:
	"""Delete the LMS Question rows no quiz holds any more.

	A question belongs to a quiz. One that no LMS Quiz Question row points at
	is left over from a re-seed, and it counts towards the inventory of
	questions on the site without belonging to anything.
	"""
	held = _questions_in_use()
	orphans = [
		row.name for row in frappe.get_all("LMS Question", fields=["name"], limit=0) if row.name not in held
	]
	for name in orphans:
		frappe.delete_doc("LMS Question", name, ignore_permissions=True)
	return len(orphans)


def _programme_file_for(programme: dict) -> str | None:
	"""The source file a parsed programme came from."""
	for name in list_programme_files():
		if read_programme_file(name)["title"] == programme["title"]:
			return name
	return None


def _last_lesson_of(course_name: str) -> str | None:
	"""The name of the course's last lesson, the one the quiz hangs off.

	Ordered by the chapter outline's own index, not by creation, so the quiz
	follows the learner through the programme as the outline presents it.
	"""
	chapters = frappe.get_all("Course Chapter", filters={"course": course_name}, pluck="name")
	if not chapters:
		return None
	references = frappe.get_all(
		"Lesson Reference",
		filters={"parent": ("in", chapters), "parenttype": "Course Chapter"},
		fields=["lesson", "parent", "idx"],
		order_by="parent asc, idx asc",
	)
	return references[-1].lesson if references else None


def _attach_quiz(lesson_name: str, quiz_name: str, course_name: str) -> None:
	"""Hang the programme's quiz off its last lesson.

	The learner meets the assessment through the lesson's own content: the
	app renders a quiz out of the lesson's editor blocks, and the lesson's
	placement rows are derived from that content when the lesson is saved.
	So the quiz goes into the content as a quiz block, the way the editor
	writes it. The legacy quiz_id field is set as well - it is what the
	permission rules read for a quiz placed on a lesson.
	"""
	frappe.db.set_value("LMS Quiz", quiz_name, {"course": course_name, "lesson": lesson_name})
	lesson = frappe.get_doc("Course Lesson", lesson_name)
	lesson.quiz_id = quiz_name

	content = _lesson_content(lesson)
	blocks = content.setdefault("blocks", [])
	if not _names_quiz(blocks, quiz_name):
		blocks.append({"type": "quiz", "data": {"quiz": quiz_name}})
	lesson.content = json.dumps(content)
	lesson.save()


def _lesson_content(lesson) -> dict:
	"""The lesson's editor document, as a dict."""
	try:
		content = json.loads(lesson.content) if lesson.content else {}
	except (TypeError, ValueError):
		content = {}
	if not isinstance(content, dict):
		content = {}
	if not isinstance(content.get("blocks"), list):
		content["blocks"] = []
	return content


def _names_quiz(blocks: list, quiz_name: str) -> bool:
	"""Whether the blocks already name this quiz."""
	return any(
		isinstance(block, dict)
		and block.get("type") == "quiz"
		and isinstance(block.get("data"), dict)
		and block["data"].get("quiz") == quiz_name
		for block in blocks
	)


def _default_instructor() -> str:
	"""Who the seeded courses are instructed by.

	The site's superadmin first, so the courses carry a real name on the card
	rather than "Administrator"; Administrator itself when the site has no other
	superadmin.
	"""
	for email in ("amit@concreteinfo.in", "content@concreteinfo.co.in"):
		if frappe.db.exists("User", email):
			return email
	for user in frappe.get_all("User", filters={"enabled": 1}, pluck="name"):
		if "System Manager" in frappe.get_roles(user):
			return user
	return "Administrator"


def _ensure_category() -> str:
	"""The category the programme courses sit under."""
	name = "Training"
	if not frappe.db.exists("LMS Category", name):
		frappe.get_doc({"doctype": "LMS Category", "category": name}).insert(ignore_permissions=True)
	return name
