# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

"""The source format of ConcreteInfo's training programmes.

A programme file is Markdown: a header of ``key: value`` lines closed by a
``---`` line, then a description, then the chapters and their lessons. The
format is parsed here, with no frappe import, so a programme file can be
checked without a site -- the same discipline ``content_source.py`` follows.

The section prefixes are deliberately unambiguous: a lesson body may use any
Markdown heading, but it must not open a line with ``# Chapter:`` or
``## Lesson:``, because those two prefixes are what split the file.
"""

# The header keys a programme file may set.
HEADER_KEYS = ("programme", "title", "hours", "domain", "tags", "short_introduction")

# The section prefixes.
CHAPTER_PREFIX = "# Chapter: "
LESSON_PREFIX = "## Lesson: "

# The line that closes the header block.
HEADER_END = "---"


class ProgrammeError(ValueError):
	"""A programme file does not follow the source format."""


def parse_programme(text: str) -> dict:
	"""Split a programme source file into its header, description and chapters.

	Returns a dict with the header fields, the description, and the chapters,
	each with its lessons and their Markdown bodies.

	Raises :class:`ProgrammeError` naming what is wrong, so a bad file is
	reported before anything is written to the site.
	"""
	lines = text.splitlines()

	header_lines = None
	body_lines = lines
	for index, line in enumerate(lines):
		if line.strip() == HEADER_END:
			header_lines = lines[:index]
			body_lines = lines[index + 1 :]
			break
	if header_lines is None:
		raise ProgrammeError("The programme file has no '---' line closing its header.")

	header = parse_header(header_lines)
	description_lines = []
	chapters = []
	current_chapter = None
	current_lesson = None

	for line in body_lines:
		if line.startswith(CHAPTER_PREFIX):
			current_chapter = {"title": line[len(CHAPTER_PREFIX) :].strip(), "lessons": []}
			chapters.append(current_chapter)
			current_lesson = None
			continue
		if line.startswith(LESSON_PREFIX):
			if current_chapter is None:
				raise ProgrammeError(
					f"A lesson appears before any chapter: {line[len(LESSON_PREFIX) :].strip()!r}"
				)
			current_lesson = {"title": line[len(LESSON_PREFIX) :].strip(), "body": []}
			current_chapter["lessons"].append(current_lesson)
			continue
		if current_lesson is not None:
			current_lesson["body"].append(line)
		elif current_chapter is not None:
			# The blank lines between a chapter heading and its first lesson.
			if line.strip():
				raise ProgrammeError(f"Text outside a lesson, under chapter {current_chapter['title']!r}.")
		else:
			description_lines.append(line)

	for chapter in chapters:
		if not chapter["title"]:
			raise ProgrammeError("A chapter has no title.")
		if not chapter["lessons"]:
			raise ProgrammeError(f"Chapter {chapter['title']!r} has no lessons.")
		for lesson in chapter["lessons"]:
			if not lesson["title"]:
				raise ProgrammeError(f"A lesson in chapter {chapter['title']!r} has no title.")
			lesson["body"] = "\n".join(lesson["body"]).strip()

	if not header["title"]:
		raise ProgrammeError("The programme file sets no title.")
	if not chapters:
		raise ProgrammeError("The programme file has no chapters.")

	return {
		"programme": header["programme"],
		"title": header["title"],
		"hours": header["hours"],
		"domain": header["domain"],
		"tags": header["tags"],
		"short_introduction": header["short_introduction"],
		"description": "\n".join(description_lines).strip(),
		"chapters": chapters,
	}


def parse_header(lines: list[str]) -> dict:
	"""Read the ``key: value`` header block into a dict, with defaults."""
	header = {key: "" for key in HEADER_KEYS}
	for raw in lines:
		line = raw.strip()
		if not line:
			continue
		if ":" not in line:
			raise ProgrammeError(f"The header line {line!r} has no ':'.")
		key, _, value = line.partition(":")
		key = key.strip().lower()
		if key not in HEADER_KEYS:
			raise ProgrammeError(f"Unknown header key {key!r}. Allowed: {', '.join(HEADER_KEYS)}.")
		header[key] = value.strip()
	return header
