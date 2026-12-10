# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

import json
import re

import frappe
from bs4 import BeautifulSoup
from frappe import _
from frappe.utils.html_utils import sanitize_html
from lxml import etree

# Mirrors FORBID_TAGS of the `rich` profile in frontend/src/directives/safeHtmlLevels.ts;
# keep the two in sync. Frappe's write-time allowlist keeps every form control, so a
# phishing form survives storage and only the SPA drops it -- email and exports do not.
FORM_CONTROL_TAGS = (
	"form",
	"input",
	"button",
	"textarea",
	"select",
	"option",
	"label",
	"fieldset",
)


def sanitize_rich_text(value: str | None) -> str | None:
	"""Strip form controls from stored rich text, keeping the text they wrapped: nh3
	unwraps them, so `<button>Login</button>` leaves `Login` and `<input>` leaves nothing.
	Text/Small Text/Text Editor only; always_sanitize stops released frappe skipping JSON-shaped HTML."""
	# Not a parser's view of whether there is a tag: html.parser drops a tag left unclosed
	# at the end of the text, so such text looked tag-free and was stored as written.
	if not isinstance(value, str) or "<" not in value:
		return value

	return sanitize_html(value, always_sanitize=True, disallowed_tags=FORM_CONTROL_TAGS)


MAX_PLAIN_TEXT_PASSES = 10


def to_plain_text(value: str | None) -> str | None:
	"""Text with every tag removed and the rest kept as typed, for fields shown as plain text.
	An HTML cleaner would store `a & b` as `a &amp; b`. Repeated because get_text turns the
	text `&lt;b&gt;` into `<b>`, which the next pass removes. Each pass reads the whole text,
	so the passes are bounded."""
	if not isinstance(value, str):
		return value

	for _pass in range(MAX_PLAIN_TEXT_PASSES):
		text = BeautifulSoup(value, "html.parser").get_text()
		if text == value:
			return value
		value = text
	# Still decoding after that many layers, which no one types: drop every `<` so nothing
	# left can open a tag.
	return value.replace("<", "")


SVG_TAGS = (
	"svg",
	"g",
	"path",
	"rect",
	"circle",
	"ellipse",
	"line",
	"polyline",
	"polygon",
	"text",
	"tspan",
	"defs",
	"linearGradient",
	"radialGradient",
	"stop",
	"title",
	"desc",
	"symbol",
	"use",
	"marker",
	"clipPath",
	"mask",
	"pattern",
	"filter",
	"feGaussianBlur",
	"feOffset",
	"feBlend",
	"feFlood",
	"feComposite",
	"feMerge",
	"feMergeNode",
)

# The elements that run or fetch code, dropped by name even if someone later adds
# them to SVG_TAGS.
HARD_DROP_TAGS = (
	"script",
	"foreignObject",
	"animate",
	"animateTransform",
	"animateMotion",
	"set",
)

SVG_MAX_CHARS = 1_000_000

SVG_XML_PARSER = etree.XMLParser(resolve_entities=False, no_network=True)

# The target of a `url(...)` reference, after the whitespace a browser tolerates
# is folded away: `url(#g)` captures `#g`, `url('http://x')` captures `http://x`.
URL_REFERENCE = re.compile(r"url\s*\(\s*[\"']?\s*([^\"'\s)]+)", re.IGNORECASE)


def _local_name(name: str) -> str:
	"""The tag or attribute name without its namespace: `{ns}clipPath` -> `clipPath`."""
	return name.rsplit("}", 1)[-1]


def _attribute_is_unsafe(name: str, value: str) -> bool:
	"""Event handlers, URIs that leave the drawing and `javascript:` anywhere all go.

	The value is read with its whitespace and control characters folded away and
	in lower case, so `j a v a s c r i p t :` and `JaVaScRiPt:` are caught too.
	"""
	name = _local_name(name)
	plain = re.sub(r"[\s\x00-\x1f]", "", value).lower()
	if name.startswith("on"):
		return True
	if name in ("href", "xlink:href") and not plain.startswith("#"):
		return True
	if "javascript:" in plain:
		return True
	references = URL_REFERENCE.findall(plain)
	return bool(references) and any(not reference.startswith("#") for reference in references)


def _clean_svg_element(element) -> None:
	"""Strip `element`'s own unsafe attributes, then keep only allowlisted children.

	A comment, a processing instruction or an unresolved entity is not a string
	tag name, so it is not in the allowlist and goes with the rest.
	"""
	for name in list(element.attrib):
		if _attribute_is_unsafe(name, element.attrib[name]):
			del element.attrib[name]

	for child in list(element):
		tag = child.tag
		name = _local_name(tag) if isinstance(tag, str) else ""
		if name in HARD_DROP_TAGS or name not in SVG_TAGS:
			element.remove(child)
		else:
			_clean_svg_element(child)


def sanitize_svg(markup: str) -> str:
	"""Reduce an SVG a lesson stores to the drawing vocabulary, minus every script
	execution vector.

	The markup is parsed as XML with entities left unresolved and no network, so a
	DOCTYPE cannot fetch or expand anything. The tree then keeps only SVG_TAGS
	elements (script, foreignObject and the animation elements go even if they are
	added to the allowlist later), drops `on*` attributes, keeps `href` only when
	it points at an `#id` in the same drawing, and keeps `url()` references only
	when they are `url(#id)`. Markup over SVG_MAX_CHARS is refused through
	`frappe.throw`; markup that is empty, unparsable or not an SVG returns "".
	The serialized drawing is returned with its `<svg>` root and namespace.
	"""
	if not markup:
		return ""
	if len(markup) > SVG_MAX_CHARS:
		frappe.throw(_("SVG markup is larger than the allowed {0} characters").format(SVG_MAX_CHARS))

	try:
		root = etree.fromstring(markup.encode("utf-8"), SVG_XML_PARSER)
	except etree.XMLSyntaxError:
		return ""
	if not isinstance(root.tag, str) or _local_name(root.tag) != "svg":
		return ""

	_clean_svg_element(root)
	return etree.tostring(root, encoding="unicode")


def _sanitize_svg_blocks(data: dict) -> None:
	"""Clean every svgBlock's markup in `data`'s block list, in place. A block that
	isn't a dict, or whose `data` isn't, is left as it came: not this function's
	shape to fix."""
	blocks = data.get("blocks")
	if not isinstance(blocks, list):
		return
	for block in blocks:
		if not isinstance(block, dict) or block.get("type") != "svgBlock":
			continue
		block_data = block.get("data")
		if not isinstance(block_data, dict):
			continue
		markup = block_data.get("markup")
		if not isinstance(markup, str) or not markup:
			continue
		clean = sanitize_svg(markup)
		if clean:
			block_data["markup"] = clean
		else:
			del block_data["markup"]


def sanitize_lesson_svg_blocks(content: dict | str | None) -> dict | str | None:
	"""Run every svgBlock a lesson stores through `sanitize_svg`, in place.

	Lesson content reaches validate both as the dict the SPA posts and as the JSON
	string the field stores, so the input type is kept. A block whose markup cleans
	to nothing (not SVG, unparsable) keeps its place with the `markup` key gone, so
	it renders nothing rather than failing the save. Content that is not EditorJS
	JSON -- a legacy HTML body with `{{ Macro }}` text -- is returned untouched, and
	a string that does not parse never breaks a save.
	"""
	if isinstance(content, dict):
		_sanitize_svg_blocks(content)
		return content
	if isinstance(content, str):
		try:
			data = json.loads(content)
		except (TypeError, ValueError, RecursionError):
			return content
		if isinstance(data, dict) and isinstance(data.get("blocks"), list):
			_sanitize_svg_blocks(data)
			return json.dumps(data, separators=(",", ":"), ensure_ascii=False)
		return content
	return content
