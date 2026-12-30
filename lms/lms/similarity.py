"""How much of an assignment answer also appears in other learners' answers to the
same assignment. It points a grader at what to read side by side; it judges
nothing. Everything is compared on this server.

Text is compared as runs of five words. Attached files match only when identical:
their contents are not read.
"""

import re

import frappe
from frappe import _
from frappe.utils import strip_html

from lms.lms.people import ADMIN_SITE_ROLES, can_grade
from lms.lms.permissions import can_review_submission

RUN = 5
MIN_WORDS = 20
# Below this share, common phrasing alone explains the overlap.
REPORT_FROM = 20
MAX_MATCHES = 5
MAX_COMPARED = 1000
FIELDS = ["name", "member", "member_name", "type", "answer", "assignment_attachment"]


def _words(html: str | None) -> list[str]:
	return re.findall(r"\w+", strip_html((html or "").replace("<", " <")).lower())


def _runs(words: list[str]) -> set[tuple[str, ...]]:
	return {tuple(words[i : i + RUN]) for i in range(len(words) - RUN + 1)}


def _file_hash(url: str | None) -> str | None:
	return frappe.db.get_value("File", {"file_url": url}, "content_hash") if url else None


@frappe.whitelist(methods=["POST"])
def check_similarity(submission: str) -> dict:
	mine = frappe.db.get_value("LMS Assignment Submission", submission, [*FIELDS, "assignment"], as_dict=True)
	grader = can_grade() or bool(ADMIN_SITE_ROLES & set(frappe.get_roles()))
	if not (mine and grader and can_review_submission("LMS Assignment", mine.assignment, mine.member)):
		frappe.throw(_("You cannot check this submission."), frappe.PermissionError)

	others = frappe.get_all(
		"LMS Assignment Submission",
		{"assignment": mine.assignment, "member": ("!=", mine.member)},
		FIELDS,
		order_by="creation desc",
		limit=MAX_COMPARED,
	)

	if mine.assignment_attachment:
		method, compare = "file", _same_file(mine)
	elif mine.type == "URL":
		method, compare = "link", _same_link(mine)
	else:
		# Quoting the brief back is not copying from a classmate.
		brief = frappe.db.get_value("LMS Assignment", mine.assignment, "question")
		words = _words(mine.answer)
		runs = _runs(words) - _runs(_words(brief))
		if len(words) < MIN_WORDS or not runs:
			return {"method": "text", "too_short": True, "compared": 0, "matches": []}
		method, compare = (
			"text",
			lambda other: round(100 * len(runs & _runs(_words(other.answer))) / len(runs)),
		)

	matches = []
	for other in others:
		percent = compare(other)
		if percent >= REPORT_FROM:
			matches.append((percent, other))
	matches.sort(key=lambda match: match[0], reverse=True)

	return {
		"method": method,
		"too_short": False,
		"compared": len(others),
		"matches": [_describe(mine.assignment, percent, other) for percent, other in matches[:MAX_MATCHES]],
	}


def _same_file(mine):
	digest = _file_hash(mine.assignment_attachment)

	def compare(other) -> int:
		if not other.assignment_attachment:
			return 0
		same = other.assignment_attachment == mine.assignment_attachment or (
			digest and _file_hash(other.assignment_attachment) == digest
		)
		return 100 if same else 0

	return compare


def _same_link(mine):
	link = (mine.answer or "").strip().rstrip("/").lower()

	def compare(other) -> int:
		return 100 if link and (other.answer or "").strip().rstrip("/").lower() == link else 0

	return compare


def _describe(assignment: str, percent: int, other) -> dict:
	"""Name the other learner only to someone who may read their work anyway."""
	if not can_review_submission("LMS Assignment", assignment, other.member):
		return {"percent": percent, "submission": None, "member_name": None}
	return {"percent": percent, "submission": other.name, "member_name": other.member_name}
