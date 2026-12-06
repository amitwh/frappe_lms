# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Whitelisted authoring endpoints over the content-source converters.

Turns Markdown or HTML source into lesson content and a Markdown question
paper into an LMS Quiz with its LMS Question rows. The app's own machinery does
the real work: `api.create_lesson` for new lessons, `can_modify_course` for the
course gate, and the doctype controllers' validate hooks for cleaning and
assessment checks, so nothing here bypasses a save-time rule.
"""

import json
import re
import time
from html import escape

import frappe
from frappe import _
from frappe.utils import cint

from lms.lms.api import _clean_lesson_title, can_modify_course, create_lesson, has_moderator_role
from lms.lms.content_source import html_to_blocks, markdown_to_blocks, parse_question_paper

EDITOR_VERSION = "2.29.0"
SOURCE_FORMATS = {"markdown": markdown_to_blocks, "html": html_to_blocks}
_ANY_TAG = re.compile(r"</?[A-Za-z][^>]*>")


@frappe.whitelist(methods=["POST"])
def upsert_lesson_from_source(
	chapter: str,
	title: str,
	source_format: str,
	source: str,
	lesson: str | None = None,
) -> str:
	"""Create a lesson (or replace an existing lesson's content) from source text.

	`source_format` picks the converter; `source` is the raw Markdown or HTML.
	Without `lesson` (or given an empty one), a new lesson is appended to `chapter`
	via `api.create_lesson`. With `lesson`, the lesson must already sit in
	`chapter` and only its content is replaced, saved through the lesson so the
	usual cleaning runs.
	"""
	convert = SOURCE_FORMATS.get(source_format)
	if convert is None:
		frappe.throw(_('source_format must be one of "markdown" or "html".'), frappe.ValidationError)

	try:
		blocks = convert(source)
	except ValueError as error:
		# The converters validate as they parse (e.g. a table wider than
		# MAX_TABLE_COLUMNS) and already word the message; surface it as the
		# same 422-shaped ValidationError a bad question paper gets.
		frappe.throw(str(error), frappe.ValidationError)

	editor_doc = {
		"time": int(time.time() * 1000),
		"version": EDITOR_VERSION,
		"blocks": blocks,
	}
	content = json.dumps(editor_doc)

	if not lesson:
		course = frappe.db.get_value("Course Chapter", chapter, "course")
		if not course:
			frappe.throw(_("Invalid chapter."))
		if not can_modify_course(course):
			frappe.throw(_("You do not have permission to add a lesson."), frappe.PermissionError)
		return create_lesson(chapter=chapter, title=_clean_lesson_title(title), content=content)

	lesson_doc = frappe.get_doc("Course Lesson", lesson)
	if lesson_doc.chapter != chapter:
		frappe.throw(_("This lesson is not in that chapter."))
	if not can_modify_course(lesson_doc.course):
		frappe.throw(_("You do not have permission to modify this lesson."), frappe.PermissionError)
	lesson_doc.content = content
	lesson_doc.save()
	return lesson


@frappe.whitelist(methods=["POST"])
def create_quiz_from_paper(
	paper: str,
	course: str | None = None,
	max_attempts: int = 1,
	shuffle: bool = False,
) -> str:
	"""Create an LMS Quiz, questions first, from a Markdown question paper.

	Scoped to `course` for anyone who may modify it, or to Moderators when no
	course is given. A malformed paper raises a ValidationError naming the
	offending `Q<n>` before anything is inserted.
	"""
	try:
		quiz_data = parse_question_paper(paper)
	except ValueError as error:
		# The parser already names the offending question with its Q<n> numbering.
		frappe.throw(str(error), frappe.ValidationError)

	if course:
		if not can_modify_course(course):
			frappe.throw(_("You do not have permission to create a quiz."), frappe.PermissionError)
	elif not has_moderator_role():
		frappe.throw(_("You do not have permission to create a quiz."), frappe.PermissionError)

	title = quiz_data["title"]
	if not title:
		frappe.throw(_('The paper must set a title with a "# Quiz: <title>" line.'), frappe.ValidationError)

	question_names = [_create_question(question) for question in quiz_data["questions"]]

	quiz = frappe.new_doc("LMS Quiz")
	quiz.update(
		{
			"title": title,
			"passing_percentage": quiz_data["passing_percentage"] or 0,
			"course": course or None,
			"max_attempts": cint(max_attempts),
			"shuffle_questions": cint(shuffle),
		}
	)
	for name, question in zip(question_names, quiz_data["questions"], strict=True):
		quiz.append("questions", {"question": name, "marks": question["marks"]})
	quiz.save()
	return quiz.name


def _create_question(question: dict) -> str:
	"""Insert one LMS Question from a parsed paper question.

	Options map onto `option_N`/`is_correct_N`, accepted answers onto
	`possibility_N`. Marks are not set here; they live on the quiz's question
	row. Count and duplicate limits are already refused by the parser, with the
	paper's own `Q<n>` numbering, before anything is inserted.
	"""
	doc = frappe.new_doc("LMS Question")
	doc.update(
		{
			"question": _question_html(question["question"]),
			"type": question["type"],
			"multiple": 1 if question["multiple"] else 0,
		}
	)
	explanation = question["explanation"]

	if question["type"] == "Choices":
		options = question["options"]
		for slot, option in enumerate(options, start=1):
			doc.set(f"option_{slot}", option)
			doc.set(f"is_correct_{slot}", 1 if slot in question["correct"] else 0)
			# LMS Question has no question-level explanation column; the paper's
			# explanation is answer-key text, so it rides the correct option rows.
			if explanation and slot in question["correct"]:
				doc.set(f"explanation_{slot}", explanation)
	elif question["type"] == "User Input":
		answers = question["answers"]
		for slot, answer in enumerate(answers, start=1):
			doc.set(f"possibility_{slot}", answer)
		if explanation:
			doc.set("explanation_1", explanation)
	elif explanation:
		doc.set("explanation_1", explanation)

	doc.save()
	return doc.name


def _question_html(text: str) -> str:
	"""LMS Question stores HTML: plain paper text is escaped and wrapped in a
	paragraph; text that already carries a tag is kept as authored."""
	if _ANY_TAG.search(text):
		return text
	return f"<p>{escape(text, quote=False)}</p>"


ASSIGNMENT_TYPES = {"Document", "PDF", "URL", "Image", "Text", "Audio", "Video"}


@frappe.whitelist(methods=["POST"])
def create_course(
	title: str,
	short_introduction: str | None = None,
	description: str | None = None,
	category: str | None = None,
	image: str | None = None,
	video_link: str | None = None,
	instructor: str | None = None,
	published: int | str = 0,
) -> str:
	"""Create an LMS Course. Moderator-only: the content bot authors courses on
	behalf of the named `instructor`, whose name the learners see — the bot
	account itself never appears on a course page."""
	if not has_moderator_role():
		frappe.throw(_("You do not have permission to create a course."), frappe.PermissionError)
	if not isinstance(title, str) or not title.strip():
		frappe.throw(_("title must be a non-empty string."), frappe.ValidationError)
	if instructor and not frappe.db.exists("User", instructor):
		frappe.throw(_("User {0} does not exist.").format(instructor), frappe.DoesNotExistError)

	course = frappe.new_doc("LMS Course")
	course.update(
		{
			"title": title,
			"short_introduction": short_introduction,
			"description": description,
			"category": category,
			"image": image,
			"video_link": video_link,
			"published": cint(published),
		}
	)
	if instructor:
		course.append("instructors", {"instructor": instructor})
	course.insert()
	return course.name


@frappe.whitelist(methods=["POST"])
def create_assignment_from_source(
	title: str,
	source_format: str,
	source: str,
	type: str = "Document",
	course: str | None = None,
	show_answer: int | str = 0,
	answer: str | None = None,
) -> str:
	"""Create an LMS Assignment whose body is the given HTML source.

	Assignments are Rich Text, not EditorJS documents, so markdown has no
	converter here: `source_format` is html only, and the app's save-time
	cleaning runs on the field as usual.
	"""
	if source_format != "html":
		frappe.throw(_('source_format must be "html" for assignments.'), frappe.ValidationError)
	if type not in ASSIGNMENT_TYPES:
		frappe.throw(
			_("type must be one of {0}.").format(", ".join(sorted(ASSIGNMENT_TYPES))),
			frappe.ValidationError,
		)
	if course:
		if not frappe.db.exists("LMS Course", course):
			frappe.throw(_("Course {0} does not exist.").format(course), frappe.DoesNotExistError)
		if not can_modify_course(course):
			frappe.throw(_("You do not have permission to add an assignment."), frappe.PermissionError)
	elif not has_moderator_role():
		frappe.throw(_("You do not have permission to create an assignment."), frappe.PermissionError)

	assignment = frappe.new_doc("LMS Assignment")
	assignment.update(
		{
			"title": title,
			"question": source,
			"type": type,
			"course": course or None,
			"show_answer": cint(show_answer),
			"answer": answer,
		}
	)
	assignment.insert()
	return assignment.name
