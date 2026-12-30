# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Whitelisted authoring endpoints over the content-source converters.

Turns Markdown or HTML source into lesson content, an uploaded .docx (or its
pasted HTML) into lesson content, and a Markdown question paper into an LMS
Quiz with its LMS Question rows — the paper can also be parsed alone for a
preview, or appended to an existing quiz. The app's own machinery does the real
work: `api.create_lesson` for new lessons, `can_author_course` for the course
gate, and the doctype controllers' validate hooks for cleaning and assessment
checks, so nothing here bypasses a save-time rule.
"""

import io
import json
import re
import time
import zipfile
from html import escape
from pathlib import Path

import frappe
from frappe import _
from frappe.utils import cint

from lms.lms.api import _clean_lesson_title, create_lesson, has_moderator_role
from lms.lms.content_source import html_to_blocks, markdown_to_blocks, parse_question_paper
from lms.lms.content_source_docx import DOCX_MARKER, MAX_DOCX_BYTES, _cid_to_urls, docx_to_html
from lms.lms.permissions import can_author_course

EDITOR_VERSION = "2.29.0"
SOURCE_FORMATS = {"markdown": markdown_to_blocks, "html": html_to_blocks}
_ANY_TAG = re.compile(r"</?[A-Za-z][^>]*>")
MAX_HTML_SOURCE_CHARS = 2_000_000
# Files have no content_type column; the extension on file_name is the
# persisted type, and frappe serves the stored bytes with the matching MIME.
IMPORT_IMAGE_SUFFIXES = {
	"image/png": ".png",
	"image/jpeg": ".jpg",
	"image/gif": ".gif",
	"image/webp": ".webp",
	"image/bmp": ".bmp",
	"image/tiff": ".tiff",
	"image/svg+xml": ".svg",
	# legacy Word drawings: legacy .docx drawings ride the VML path this
	# import converts, so these arrive here in the wild
	"image/x-emf": ".emf",
	"image/x-wmf": ".wmf",
}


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

	content = _editor_envelope(blocks)

	if not lesson:
		course = frappe.db.get_value("Course Chapter", chapter, "course")
		if not course:
			frappe.throw(_("Invalid chapter."))
		if not can_author_course(course):
			frappe.throw(_("You do not have permission to add a lesson."), frappe.PermissionError)
		return create_lesson(chapter=chapter, title=_clean_lesson_title(title), content=content)

	lesson_doc = frappe.get_doc("Course Lesson", lesson)
	if lesson_doc.chapter != chapter:
		frappe.throw(_("This lesson is not in that chapter."))
	if not can_author_course(lesson_doc.course):
		frappe.throw(_("You do not have permission to modify this lesson."), frappe.PermissionError)
	lesson_doc.content = content
	lesson_doc.save()
	return lesson


def _editor_envelope(blocks: list[dict]) -> str:
	"""The EditorJS document the lesson content field stores: the blocks wrapped
	with the editor's time and version."""
	return json.dumps(
		{
			"time": int(time.time() * 1000),
			"version": EDITOR_VERSION,
			"blocks": blocks,
		}
	)


@frappe.whitelist(methods=["POST"])
def document_to_blocks(
	chapter: str,
	source_format: str,
	source: str | None = None,
	file_url: str | None = None,
	lesson: str | None = None,
) -> dict:
	"""Turn an imported document into lesson content, without saving any lesson.

	`source_format` html takes the pasted `source`; docx takes the `file_url` of
	an uploaded File (the docx's images are stored as private Files attached to
	`lesson`, or to `chapter` without one, and the html's `cid:<n>` placeholders
	are rewritten to their URLs). The caller puts the returned `content` on the
	lesson itself, so the usual save-time cleaning still runs.
	"""
	course = frappe.db.get_value("Course Chapter", chapter, "course")
	if not course:
		frappe.throw(_("Invalid chapter."))
	if not can_author_course(course):
		frappe.throw(_("You do not have permission to add a lesson."), frappe.PermissionError)

	if source_format == "html":
		html = _html_source(source)
	elif source_format == "docx":
		html = _docx_source(file_url, chapter, lesson)
	else:
		frappe.throw(_('source_format must be one of "html" or "docx".'), frappe.ValidationError)

	try:
		blocks = html_to_blocks(html)
	except ValueError as error:
		# The converters validate as they parse and already word the message.
		frappe.throw(str(error), frappe.ValidationError)
	return {"content": _editor_envelope(blocks)}


def _html_source(source: str | None) -> str:
	if not source or not isinstance(source, str):
		frappe.throw(_("source is required for html source_format."), frappe.ValidationError)
	if len(source) > MAX_HTML_SOURCE_CHARS:
		frappe.throw(
			_("The source is {0} characters, over the {1} character import cap.").format(
				len(source), MAX_HTML_SOURCE_CHARS
			),
			frappe.ValidationError,
		)
	return source


def _docx_source(file_url: str | None, chapter: str, lesson: str | None) -> str:
	"""The html of an uploaded docx File, its images stored and re-pointed."""
	from lms.lms.api_documents import _file_for_url, _require_upload_permission

	if not file_url:
		frappe.throw(_("file_url is required for docx source_format."), frappe.ValidationError)
	if lesson and frappe.db.get_value("Course Lesson", lesson, "chapter") != chapter:
		frappe.throw(_("This lesson is not in that chapter."))

	_require_upload_permission()
	file_doc = _file_for_url(file_url)
	full_path = Path(file_doc.get_full_path())
	if not full_path.is_file():
		frappe.throw(
			_("The file behind {0} is not stored on this site.").format(file_url), frappe.ValidationError
		)
	data = full_path.read_bytes()
	if len(data) > MAX_DOCX_BYTES:
		frappe.throw(
			_("This file is {0} bytes, over the {1} byte import cap.").format(len(data), MAX_DOCX_BYTES),
			frappe.ValidationError,
		)
	if not _is_docx_archive(data):
		frappe.throw(
			_("This file is not a docx document (a Word .docx carries word/document.xml)."),
			frappe.ValidationError,
		)

	try:
		raw_html, images = docx_to_html(data)
	except Exception as error:
		# A bad upload is a 422-shaped answer, never a traceback: mammoth's
		# parse failures and its ValueErrors all land here, worded for the user.
		frappe.throw(
			_("This file could not be read as a docx document: {0}").format(error),
			frappe.ValidationError,
		)

	attached_to = (
		{"attached_to_doctype": "Course Lesson", "attached_to_name": lesson}
		if lesson
		else {"attached_to_doctype": "Course Chapter", "attached_to_name": chapter}
	)
	url_by_cid = {
		cid: _save_import_image(number, content_type, blob, attached_to)
		for number, (cid, content_type, blob) in enumerate(images, start=1)
	}
	return _cid_to_urls(raw_html, url_by_cid)


def _is_docx_archive(data: bytes) -> bool:
	"""Is ``data`` a zip carrying the docx marker part? Mirrors
	``office_type_of``'s central-directory sniff (api_documents) for bytes."""
	try:
		with zipfile.ZipFile(io.BytesIO(data)) as archive:
			names = set(archive.namelist())
	except (zipfile.BadZipFile, OSError, ValueError):
		return False
	return DOCX_MARKER in names


def _save_import_image(number: int, content_type: str, blob: bytes, attached_to: dict) -> str:
	"""Store one docx image as a private File like a lesson image upload:
	private, attached to the lesson (or the chapter), extension carrying the
	type. Returns the file_url the html's placeholder is rewritten to. The
	authorisation is the course gate at the top of `document_to_blocks`, so the
	insert itself skips DocPerms."""
	suffix = IMPORT_IMAGE_SUFFIXES.get((content_type or "").lower(), ".bin")
	# nosemgrep: lms-unjustified-ignore-permissions - the course-authority gate at the top of document_to_blocks (can_author_course, the lesson-in-chapter check and _require_upload_permission) is the authorization; a course author holds no DocPerm write on a lesson another user created, which File.validate_attachment_references checks
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"document-import-{number}{suffix}",
			"is_private": 1,
			"content": blob,
			**attached_to,
		}
	).insert(ignore_permissions=True)
	return file.file_url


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
		if not can_author_course(course):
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


MAX_PAPER_SOURCE_CHARS = 100_000


def _validated_paper(paper: str) -> dict:
	"""The paper checks both quiz-paper endpoints share: `paper` required and
	under the cap, then the parse, with the parser's own `Q<n>`-worded
	ValueErrors surfaced as the same 422-shaped ValidationError."""
	if not paper or not isinstance(paper, str):
		frappe.throw(_("paper is required."), frappe.ValidationError)
	if len(paper) > MAX_PAPER_SOURCE_CHARS:
		frappe.throw(
			_("The paper is {0} characters, over the {1} character import cap.").format(
				len(paper), MAX_PAPER_SOURCE_CHARS
			),
			frappe.ValidationError,
		)
	try:
		return parse_question_paper(paper)
	except ValueError as error:
		# The parser already names the offending question with its Q<n> numbering.
		frappe.throw(str(error), frappe.ValidationError)


@frappe.whitelist(methods=["POST"])
def parse_question_paper_preview(paper: str) -> dict:
	"""Parse a Markdown question paper and return the quiz it describes without
	creating anything: title, passing percentage and the questions with their
	types, marks, options and answers. Moderator-only; the frontend shows the
	preview before an import is attempted."""
	if not has_moderator_role():
		frappe.throw(_("You do not have permission to import a question paper."), frappe.PermissionError)
	return _validated_paper(paper)


@frappe.whitelist(methods=["POST"])
def import_paper_into_quiz(quiz: str, paper: str) -> dict:
	"""Append a Markdown question paper's questions to an existing LMS Quiz as
	new question rows. Allowed for Moderators and for anyone who may modify the
	quiz's course. The quiz's own validate stays the authority: a paper mixing
	Open Ended with other questions (or otherwise tripping a quiz rule) fails
	the save with the quiz's wording, untouched."""
	if not quiz or not frappe.db.exists("LMS Quiz", quiz):
		frappe.throw(_("Invalid quiz."), frappe.ValidationError)
	quiz_doc = frappe.get_doc("LMS Quiz", quiz)
	if not (can_author_course(quiz_doc.course) or has_moderator_role()):
		frappe.throw(_("You do not have permission to modify this quiz."), frappe.PermissionError)

	quiz_data = _validated_paper(paper)
	question_names = [_create_question(question) for question in quiz_data["questions"]]
	for name, question in zip(question_names, quiz_data["questions"], strict=True):
		quiz_doc.append("questions", {"question": name, "marks": question["marks"]})
	quiz_doc.save()
	return {"quiz": quiz_doc.name, "added": len(question_names)}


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
		if not can_author_course(course):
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
