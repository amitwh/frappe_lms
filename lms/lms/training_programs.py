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
	return summary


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
		}
	)
	if not course.get("instructors"):
		course.append("instructors", {"instructor": instructor})
	course.save()

	for chapter_spec in programme["chapters"]:
		chapter = _ensure_chapter(course, chapter_spec["title"])
		for lesson_spec in chapter_spec["lessons"]:
			_ensure_lesson(chapter, lesson_spec)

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
	if existing:
		quiz = frappe.get_doc("LMS Quiz", existing)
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
	return quiz.name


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
	"""Hang the programme's quiz off its last lesson."""
	frappe.db.set_value("LMS Quiz", quiz_name, {"course": course_name, "lesson": lesson_name})
	lesson = frappe.get_doc("Course Lesson", lesson_name)
	lesson.quiz_id = quiz_name
	lesson.save()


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


@frappe.whitelist()
def programme_catalogue() -> list[dict]:
	"""The seeded programmes, for a caller that wants to list them."""
	rows = frappe.get_all(
		"LMS Course",
		filters={"category": "Training"},
		fields=["name", "title", "short_introduction", "published", "course"],
		order_by="creation asc",
	)
	return [dict(row) for row in rows]
