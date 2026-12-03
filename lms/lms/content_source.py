"""Frappe-free converters for authoring LMS content from source text.

Turns Markdown, HTML and a Markdown question-paper convention into Editor.js
block dicts and quiz question dicts. Pure stdlib: no frappe import, so it can
run standalone and be unit-tested without a site.

Block shapes follow the Editor.js blocks stored in ``Course Lesson.content``:
paragraph ``{"text"}``, header ``{"text", "level"}`` (2-4), list
``{"style", "items": [{"content", "items": []}]}``, table ``{"content"}``,
image ``{"url", "caption"}``, codeBox ``{"code", "language"}``.
"""

import re
from html import escape as _escape_attr
from html.parser import HTMLParser

EDITOR_BLOCK_TYPES = frozenset(
	{
		"paragraph",
		"header",
		"list",
		"table",
		"image",
		"upload",
		"embed",
		"markdown",
		"codeBox",
		"quiz",
		"assignment",
		"program",
	}
)

_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
_MD_IMAGE_LINE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)$")
_MD_FENCE = re.compile(r"^```(\S*)\s*$")
_MD_BULLET = re.compile(r"^(\s*)[-*]\s+(.*)$")
_MD_ORDERED = re.compile(r"^(\s*)\d+\.\s+(.*)$")
_MD_BOLD = re.compile(r"\*\*(.+?)\*\*")
_MD_ITALIC = re.compile(r"\*([^*]+)\*")
_MD_CODE = re.compile(r"`([^`]+)`")
_MD_LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)]+)\)")
# Private-use characters mark a stashed code span. A NUL sentinel could collide
# with a literal NUL in the source and crash the restore with an IndexError.
_CODE_SLOT_START = "\ue000"
_CODE_SLOT_END = "\ue001"
_MD_CODE_SLOT = re.compile(_CODE_SLOT_START + r"(\d+)" + _CODE_SLOT_END)

_PAPER_TITLE = re.compile(r"^#\s+Quiz:\s*(.+?)\s*$")
_PAPER_PASSING = re.compile(r"^passing:\s*(\d+)\s*$")
_PAPER_QUESTION = re.compile(r"^##\s+Q(\d+)\.\s*(.*)$")
_PAPER_QUESTION_PLAIN = re.compile(r"^##\s+(.+?)\s*$")
_PAPER_META = re.compile(r"^(.*)\s*\(([^()]*)\)\s*$")
_PAPER_MARKS = re.compile(r"marks:\s*(\d+)")
_PAPER_TYPE = re.compile(r"type:\s*(\w+)")
_PAPER_CORRECT = re.compile(r"^- \[x\]\s*(.*)$")
_PAPER_WRONG = re.compile(r"^- \[ \]\s*(.*)$")
_PAPER_ANSWER = re.compile(r"^ans:\s*(.*)$")
_PAPER_EXPLANATION = re.compile(r"^>\s*(?:Explanation:\s*)?(.*)$")

QUESTION_TYPES = {"choices": "Choices", "input": "User Input", "open": "Open Ended"}
MAX_PAPER_OPTIONS = 10


def _escape_text(text):
	"""Escape text-node characters; ampersand first so entities stay intact.

	Code and table-cell text is STORED in this escaped form, the same convention
	the editor writes (frontend escapeForStorage): the lesson save sanitizes any
	string holding a raw "<" or ">" and truncates it at a tag-like "<".
	"""
	return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _inline_md(text):
	"""Escape raw Markdown text, then apply the inline formatting subset."""
	code_spans = []

	def _stash(match):
		code_spans.append(match.group(1))
		return f"{_CODE_SLOT_START}{len(code_spans) - 1}{_CODE_SLOT_END}"

	out = _escape_text(text)
	out = _MD_CODE.sub(_stash, out)
	out = _MD_BOLD.sub(r"<b>\1</b>", out)
	out = _MD_ITALIC.sub(r"<i>\1</i>", out)
	out = _MD_LINK.sub(_render_link, out)
	return _MD_CODE_SLOT.sub(lambda m: f"<code>{code_spans[int(m.group(1))]}</code>", out)


def _render_link(match):
	"""Build an anchor; the URL may not break out of the quoted attribute."""
	url = match.group(2).replace('"', "&quot;")
	return f'<a href="{url}">{match.group(1)}</a>'


def markdown_to_blocks(md_text):
	"""Convert a Markdown subset to Editor.js block dicts."""
	blocks = []
	lines = md_text.splitlines()
	i = 0
	while i < len(lines):
		line = lines[i]
		stripped = line.strip()
		if not stripped:
			i += 1
			continue
		fence = _MD_FENCE.match(stripped)
		if fence:
			code, i = _md_collect_code(lines, i + 1)
			blocks.append(
				{"type": "codeBox", "data": {"code": _escape_text(code), "language": fence.group(1)}}
			)
			continue
		heading = _MD_HEADING.match(line)
		if heading:
			level = min(max(len(heading.group(1)), 2), 4)
			blocks.append({"type": "header", "data": {"text": _inline_md(heading.group(2)), "level": level}})
			i += 1
			continue
		image = _MD_IMAGE_LINE.match(stripped)
		if image:
			blocks.append({"type": "image", "data": {"url": image.group(2), "caption": image.group(1)}})
			i += 1
			continue
		if _MD_BULLET.match(line) or _MD_ORDERED.match(line):
			style = "unordered" if _MD_BULLET.match(line) else "ordered"
			items, i = _md_collect_list(lines, i, style)
			blocks.append({"type": "list", "data": {"style": style, "items": items}})
			continue
		paragraph, i = _md_collect_paragraph(lines, i)
		blocks.append({"type": "paragraph", "data": {"text": _inline_md(" ".join(paragraph))}})
	return blocks


def _md_collect_code(lines, i):
	code_lines = []
	while i < len(lines) and not _MD_FENCE.match(lines[i].strip()):
		code_lines.append(lines[i])
		i += 1
	return "\n".join(code_lines), i + 1


def _md_collect_list(lines, i, style):
	items = []
	current_top = None
	while i < len(lines):
		bullet = _MD_BULLET.match(lines[i])
		ordered = _MD_ORDERED.match(lines[i])
		if style == "unordered" and not bullet:
			break
		if style == "ordered" and not ordered:
			break
		indent = len((bullet or ordered).group(1))
		content = (bullet or ordered).group(2)
		if indent >= 2 and current_top is not None:
			current_top["items"].append({"content": _inline_md(content), "items": []})
		else:
			current_top = {"content": _inline_md(content), "items": []}
			items.append(current_top)
		i += 1
	return items, i


def _md_collect_paragraph(lines, i):
	paragraph = [lines[i].strip()]
	i += 1
	while i < len(lines):
		line = lines[i]
		stripped = line.strip()
		if (
			not stripped
			or _MD_HEADING.match(line)
			or _MD_FENCE.match(stripped)
			or _MD_IMAGE_LINE.match(stripped)
			or _MD_BULLET.match(line)
			or _MD_ORDERED.match(line)
		):
			break
		paragraph.append(stripped)
		i += 1
	return paragraph, i


# --- HTML conversion ---------------------------------------------------------

_HEADER_LEVELS = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
_DROP_TAGS = frozenset(
	{
		"script",
		"style",
		"head",
		"title",
		"meta",
		"link",
		"base",
		"noscript",
		"template",
		"iframe",
		"object",
		"embed",
		"form",
		"input",
		"select",
		"option",
		"optgroup",
		"textarea",
		"button",
		"label",
		"fieldset",
		"legend",
		"datalist",
		"output",
	}
)
_VOID_TAGS = frozenset(
	{
		"area",
		"base",
		"br",
		"col",
		"embed",
		"hr",
		"img",
		"input",
		"link",
		"meta",
		"param",
		"source",
		"track",
		"wbr",
	}
)
_INLINE_TAGS = frozenset(
	{
		"a",
		"abbr",
		"b",
		"bdi",
		"bdo",
		"br",
		"cite",
		"code",
		"data",
		"dfn",
		"em",
		"i",
		"img",
		"kbd",
		"mark",
		"q",
		"s",
		"samp",
		"small",
		"span",
		"strike",
		"strong",
		"sub",
		"sup",
		"time",
		"u",
		"var",
		"wbr",
	}
)


def _render_tag(tag, attrs):
	"""Rebuild a start tag, dropping on* event attributes."""
	rendered = []
	for name, value in attrs:
		if name.startswith("on"):
			continue
		rendered.append(name if value is None else f'{name}="{_escape_attr(value, quote=True)}"')
	attributes = f" {' '.join(rendered)}" if rendered else ""
	return f"<{tag}{attributes}>"


def _collapse(text):
	return " ".join(text.split())


class _DropFrame:
	"""Inside a stripped element (script, form controls, ...): ignore content."""

	def __init__(self, tag):
		self.tag = tag

	def close(self):
		pass


class _ContainerFrame:
	"""Transparent wrapper (html, body, div, ...): children become blocks."""

	def __init__(self, tag, out):
		self.tag = tag
		self.out = out

	def close(self):
		pass


class _InlineScope:
	"""Collects filtered inline HTML: a paragraph, a header, or bare text."""

	def __init__(self, tag, on_close):
		self.tag = tag
		self.on_close = on_close
		self.parts = []

	def append(self, chunk):
		self.parts.append(chunk)

	def close(self):
		self.on_close(_collapse("".join(self.parts)))


class _LIScope(_InlineScope):
	"""One list item; a nested list fills the item's ``items`` list."""

	def __init__(self, item, depth, sibling_target):
		super().__init__("li", None)
		self.item = item
		self.depth = depth
		self.sibling_target = sibling_target

	def close(self):
		self.item["content"] = _collapse("".join(self.parts))


class _InlineTagFrame:
	"""An open inline tag inside a scope, so end tags stay balanced."""

	def __init__(self, tag, scope):
		self.tag = tag
		self.scope = scope

	def close(self):
		self.scope.append(f"</{self.tag}>")


class _ListFrame:
	def __init__(self, tag, target, depth):
		self.tag = tag
		self.target = target
		self.depth = depth

	def close(self):
		pass


class _PreFrame:
	def __init__(self, out):
		self.tag = "pre"
		self.out = out
		self.parts = []

	def close(self):
		code = _escape_text("".join(self.parts).strip("\n"))
		if code:
			self.out.append({"type": "codeBox", "data": {"code": code, "language": ""}})


class _BlockquoteFrame:
	def __init__(self, out):
		self.tag = "blockquote"
		self.out = out
		self.parts = []

	def close(self):
		text = _collapse("".join(self.parts))
		if text:
			self.out.append({"type": "paragraph", "data": {"text": _escape_text(text)}})


class _TableFrame:
	def __init__(self, out):
		self.tag = "table"
		self.out = out
		self.rows = []

	def close(self):
		if self.rows:
			self.out.append({"type": "table", "data": {"content": self.rows}})


class _RowFrame:
	def __init__(self, table):
		self.tag = "tr"
		self.table = table
		self.cells = []

	def close(self):
		if self.cells:
			self.table.rows.append(self.cells)


class _CellFrame:
	def __init__(self, tag, row):
		self.tag = tag
		self.row = row
		self.parts = []

	def close(self):
		self.row.cells.append(_escape_text(_collapse("".join(self.parts))))


class _BlockParser(HTMLParser):
	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.blocks = []
		self.stack = [_ContainerFrame(None, self.blocks)]

	@staticmethod
	def _paragraph_emitter(out):
		return lambda text: out.append({"type": "paragraph", "data": {"text": text}}) if text else None

	def _emit_image(self, out, attrs):
		attr_map = dict(attrs)
		url = attr_map.get("src") or ""
		if url:
			out.append({"type": "image", "data": {"url": url, "caption": attr_map.get("alt") or ""}})

	def _append_inline_tag(self, scope, tag, attrs):
		scope.append(_render_tag(tag, attrs))
		if tag not in _VOID_TAGS:
			self.stack.append(_InlineTagFrame(tag, scope))

	def handle_starttag(self, tag, attrs):
		if tag in _DROP_TAGS:
			if tag not in _VOID_TAGS:
				self.stack.append(_DropFrame(tag))
			return
		while True:
			frame = self.stack[-1]
			if isinstance(frame, _DropFrame):
				if tag in _DROP_TAGS and tag not in _VOID_TAGS:
					self.stack.append(_DropFrame(tag))
				return
			if isinstance(frame, _PreFrame | _CellFrame | _BlockquoteFrame):
				return
			if isinstance(frame, _TableFrame):
				if tag == "tr":
					self.stack.append(_RowFrame(frame))
				return
			if isinstance(frame, _RowFrame):
				if tag in ("td", "th"):
					self.stack.append(_CellFrame(tag, frame))
				return
			if isinstance(frame, _ListFrame):
				if tag == "li":
					item = {"content": "", "items": []}
					frame.target.append(item)
					self.stack.append(_LIScope(item, frame.depth, frame.target))
				elif tag in ("ul", "ol"):
					self.stack.append(_ListFrame(tag, frame.target, frame.depth))
				return
			if isinstance(frame, _InlineTagFrame):
				if tag in _INLINE_TAGS:
					self._append_inline_tag(frame.scope, tag, attrs)
				else:
					self.stack.pop().close()
					continue
				return
			if isinstance(frame, _LIScope):
				if tag in ("ul", "ol"):
					if frame.depth >= 2:
						target, depth = frame.sibling_target, 2
					else:
						target, depth = frame.item["items"], frame.depth + 1
					self.stack.append(_ListFrame(tag, target, depth))
				elif tag in _INLINE_TAGS:
					self._append_inline_tag(frame, tag, attrs)
				elif tag == "li":
					self.stack.pop().close()
					continue
				else:
					self.stack.append(
						_InlineScope(tag, lambda text, s=frame: s.append(text + " ") if text else None)
					)
				return
			if isinstance(frame, _InlineScope):
				if tag in _INLINE_TAGS:
					self._append_inline_tag(frame, tag, attrs)
					return
				self.stack.pop().close()
				continue
			if tag == "p":
				self.stack.append(_InlineScope("p", self._paragraph_emitter(frame.out)))
			elif tag in _HEADER_LEVELS:
				level = min(max(_HEADER_LEVELS[tag], 2), 4)
				self.stack.append(
					_InlineScope(
						tag,
						lambda text, out=frame.out, lvl=level: (
							out.append({"type": "header", "data": {"text": text, "level": lvl}})
							if text
							else None
						),
					)
				)
			elif tag in ("ul", "ol"):
				items = []
				style = "ordered" if tag == "ol" else "unordered"
				frame.out.append({"type": "list", "data": {"style": style, "items": items}})
				self.stack.append(_ListFrame(tag, items, 1))
			elif tag == "pre":
				self.stack.append(_PreFrame(frame.out))
			elif tag == "blockquote":
				self.stack.append(_BlockquoteFrame(frame.out))
			elif tag == "table":
				self.stack.append(_TableFrame(frame.out))
			elif tag == "img":
				self._emit_image(frame.out, attrs)
			elif tag in _INLINE_TAGS:
				scope = _InlineScope(None, self._paragraph_emitter(frame.out))
				self.stack.append(scope)
				self._append_inline_tag(scope, tag, attrs)
			else:
				self.stack.append(_ContainerFrame(tag, frame.out))
			return

	def handle_endtag(self, tag):
		frame = self.stack[-1]
		if isinstance(frame, _DropFrame):
			if tag in _DROP_TAGS:
				self.stack.pop()
			return
		for i in range(len(self.stack) - 1, 0, -1):
			if self.stack[i].tag == tag:
				while len(self.stack) > i:
					self.stack.pop().close()
				return

	def handle_data(self, data):
		frame = self.stack[-1]
		if isinstance(frame, _PreFrame | _CellFrame | _BlockquoteFrame):
			frame.parts.append(data)
		elif isinstance(frame, _DropFrame | _TableFrame | _RowFrame | _ListFrame):
			pass
		elif isinstance(frame, _InlineTagFrame):
			frame.scope.append(_escape_text(data))
		elif isinstance(frame, _ContainerFrame):
			if data.strip():
				scope = _InlineScope(None, self._paragraph_emitter(frame.out))
				self.stack.append(scope)
				scope.append(_escape_text(data))
		else:
			frame.append(_escape_text(data))


def html_to_blocks(html_text):
	"""Convert HTML to Editor.js block dicts, stripping unsafe content."""
	parser = _BlockParser()
	parser.feed(html_text)
	parser.close()
	while len(parser.stack) > 1:
		parser.stack.pop().close()
	return parser.blocks


# --- Question paper ----------------------------------------------------------


def parse_question_paper(paper_md):
	"""Parse the Markdown question-paper convention into a quiz dict.

	Lines: ``# Quiz: <title>``, ``passing: <n>``, ``## Q3. <text> (marks: 2,
	type: input)``, ``- [x]`` / ``- [ ]`` options, ``ans:`` accepted answers
	and ``> Explanation:`` blocks.
	"""
	title = None
	passing_percentage = None
	questions = []
	current = None
	for raw_line in paper_md.splitlines():
		line = raw_line.strip()
		if current is None:
			title_match = _PAPER_TITLE.match(line)
			if title_match and title is None:
				title = title_match.group(1)
				continue
			passing_match = _PAPER_PASSING.match(line)
			if passing_match and passing_percentage is None:
				passing_percentage = int(passing_match.group(1))
				if passing_percentage > 100:
					raise ValueError(f"passing: {passing_percentage} is above 100")
				continue
		question_match = _PAPER_QUESTION.match(line)
		plain_match = None if question_match else _PAPER_QUESTION_PLAIN.match(line)
		if question_match or plain_match:
			if current is not None:
				_finalize_question(current, questions)
			match = question_match or plain_match
			number = int(question_match.group(1)) if question_match else len(questions) + 1
			current = _new_question(number, match.group(2 if question_match else 1))
			continue
		if current is not None:
			_feed_question_line(current, line)
	if current is not None:
		_finalize_question(current, questions)
	if title and not questions:
		raise ValueError("The paper has a title but no questions")
	return {"title": title, "passing_percentage": passing_percentage, "questions": questions}


def _new_question(number, rest):
	meta_match = _PAPER_META.match(rest)
	if meta_match:
		question_text, meta = meta_match.group(1), meta_match.group(2)
	else:
		question_text, meta = rest, ""
	marks_match = _PAPER_MARKS.search(meta)
	type_match = _PAPER_TYPE.search(meta)
	if type_match and type_match.group(1) not in QUESTION_TYPES:
		raise ValueError(f'Q{number}: unknown question type "{type_match.group(1)}"')
	question_type = QUESTION_TYPES[type_match.group(1)] if type_match else QUESTION_TYPES["choices"]
	marks = int(marks_match.group(1)) if marks_match else 1
	if marks < 1:
		raise ValueError(f"Q{number}: marks must be at least 1")
	return {
		"number": number,
		"question": question_text.strip(),
		"type": question_type,
		"marks": marks,
		"options": [],
		"correct": [],
		"answers": [],
		"explanation": None,
	}


def _feed_question_line(question, line):
	correct = _PAPER_CORRECT.match(line)
	wrong = _PAPER_WRONG.match(line)
	answer = _PAPER_ANSWER.match(line)
	explanation = _PAPER_EXPLANATION.match(line)
	if correct:
		question["options"].append(correct.group(1).strip())
		question["correct"].append(len(question["options"]))
	elif wrong:
		question["options"].append(wrong.group(1).strip())
	elif answer:
		question["answers"].append(answer.group(1).strip())
	elif explanation:
		text = explanation.group(1).strip()
		if question["explanation"]:
			question["explanation"] += f" {text}"
		else:
			question["explanation"] = text
	elif line:
		question["question"] = f"{question['question']} {line}".strip()


def _finalize_question(question, questions):
	number = question.pop("number")
	question_type = question["type"]
	if question_type == "Choices":
		if not question["correct"]:
			raise ValueError(f'Q{number}: no option is marked correct with "- [x]"')
		if len(question["options"]) < 2:
			raise ValueError(f"Q{number}: Choices questions need at least two options")
		if len(question["options"]) > MAX_PAPER_OPTIONS:
			raise ValueError(f"Q{number}: a question takes at most {MAX_PAPER_OPTIONS} options")
		if len(set(question["options"])) != len(question["options"]):
			raise ValueError(f"Q{number}: Choices question has duplicate options")
	elif question_type == "User Input":
		if question["options"]:
			raise ValueError(f'Q{number}: User Input questions take "ans:" lines, not options')
		if not question["answers"]:
			raise ValueError(f'Q{number}: User Input question has no "ans:" line')
		if len(question["answers"]) > MAX_PAPER_OPTIONS:
			raise ValueError(f"Q{number}: a question takes at most {MAX_PAPER_OPTIONS} accepted answers")
	elif question["options"]:
		raise ValueError(f"Q{number}: Open Ended questions must not have options")
	questions.append(
		{
			"question": question["question"],
			"type": question_type,
			"multiple": len(question["correct"]) > 1,
			"marks": question["marks"],
			"options": question["options"] if question_type == "Choices" else [],
			"correct": question["correct"] if question_type == "Choices" else [],
			"answers": question["answers"] if question_type == "User Input" else [],
			"explanation": question["explanation"],
		}
	)
