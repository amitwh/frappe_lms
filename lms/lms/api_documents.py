# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Whitelisted API for protected documents — Task D1: the upload wrap half.

``create_document_asset`` wraps a frappe ``File`` (uploaded through the
standard upload endpoint) into an ``LMS Document Asset``:

1. the permission gate is the media pipeline's ``can_upload_media`` — a
   Moderator or the instructor of any course (the author-style bar);
2. the file's first bytes are magic-sniffed (``sniff_document_magic`` /
   ``office_type_of`` — pure/stdlib, importable and testable without a
   site, see lms/lms/test_document_convert.py) and classified
   pdf / image / office (docx, pptx, xlsx); anything else is rejected
   without touching the upload;
3. the file is MOVED out of the uploads tree into
   ``<site>/private/documents/<asset>/original.<ext>`` — the pinned
   originals convention (lms.lms.document_paths): originals live only
   there and frappe has no route into that tree, so the URL the upload
   endpoint handed out stops working the moment the move lands. The File
   row is re-pointed at the new location so it never dangles;
4. office kinds stay ``Converting`` and enqueue the soffice job
   (lms.lms.document_convert.convert_document) after commit; pdf and
   image kinds are ``Ready`` immediately — there is nothing to convert.

The serving half (entitlement-gated, watermarked) arrives with Task D2;
until then no endpoint returns any asset's path.
"""

import shutil
from pathlib import Path

import frappe
from frappe import _

from lms.lms.document_paths import original_path, original_url

SNIFF_WINDOW = 64 * 1024

CONVERT_JOB_TIMEOUT = 300
"""RQ job timeout: the job's own soffice cap is 120 s; the rest is move
and bookkeeping headroom, still small enough to bound a wedged job."""

PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"
WEBP_RIFF = b"RIFF"
WEBP_FORMAT = b"WEBP"

# Magic bytes of the image kinds the protected viewer renders; each maps
# to its MIME and to the suffix the moved original gets.
IMAGE_MAGIC = [
	(b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
	(b"\xff\xd8\xff", "image/jpeg", ".jpg"),
	(b"GIF87a", "image/gif", ".gif"),
	(b"GIF89a", "image/gif", ".gif"),
]
IMAGE_TO_SUFFIX = {mime: suffix for _magic, mime, suffix in IMAGE_MAGIC}
IMAGE_TO_SUFFIX["image/webp"] = ".webp"

# The zip entry that identifies each OOXML flavour; a zip with none of
# them (plain archive, ODF, anything else) is not a supported office
# document, whatever its name claims.
OFFICE_ENTRY_MARKER = {
	"word/document.xml": "docx",
	"ppt/presentation.xml": "pptx",
	"xl/workbook.xml": "xlsx",
}


def sniff_document_magic(head: bytes) -> str | None:
	"""Canonical MIME of the format whose first bytes are ``head``, else None.

	PDF files start with ``%PDF-``; the image kinds carry their registered
	magic; WebP is ``RIFF`` with ``WEBP`` at offset 8 (a bare RIFF check
	would also claim WAV); the OOXML flavours all share the ZIP
	local-file-header magic — the flavour is told apart by
	``office_type_of``, never by these bytes. Pure function: no frappe,
	no I/O.
	"""
	if head.startswith(PDF_MAGIC):
		return "application/pdf"
	for magic, mime, _suffix in IMAGE_MAGIC:
		if head.startswith(magic):
			return mime
	if head[:4] == WEBP_RIFF and head[8:12] == WEBP_FORMAT:
		return "image/webp"
	if head.startswith(ZIP_MAGIC):
		return "application/zip"
	return None


def office_type_of(path: Path) -> str | None:
	"""Which OOXML flavour ``path`` is (docx/pptx/xlsx), else None.

	Reads the archive's central directory and looks for the entry that
	identifies the flavour — a zip renamed ``.docx`` without
	``word/document.xml`` is rejected. Only :mod:`zipfile` (stdlib), so it
	runs without a frappe site; a damaged or missing archive yields None.
	"""
	from zipfile import BadZipFile, ZipFile

	try:
		with ZipFile(path) as archive:
			names = set(archive.namelist())
	except (BadZipFile, OSError, ValueError):
		return None
	for marker, office_type in OFFICE_ENTRY_MARKER.items():
		if marker in names:
			return office_type
	return None


def _require_upload_permission() -> None:
	"""The media pipeline's author-style gate: can_upload_media."""
	from lms.lms.api_media import can_upload_media

	if not can_upload_media():
		frappe.throw(_("You do not have permission to upload documents."), frappe.PermissionError)


def _file_for_url(file_url: str):
	"""The frappe File row the standard upload endpoint created for this URL."""
	if not file_url or not isinstance(file_url, str):
		frappe.throw(_("A file_url is required."), frappe.ValidationError)
	name = frappe.db.get_value("File", {"file_url": file_url})
	if name is None:
		frappe.throw(_("No uploaded file matches {0}.").format(file_url), frappe.DoesNotExistError)
	return frappe.get_doc("File", name)


def _classify(full_path: Path) -> tuple[str, str, str]:
	"""(kind, office_type, original suffix) decided by content, never by name."""
	with open(full_path, "rb") as source:
		head = source.read(SNIFF_WINDOW)

	mime = sniff_document_magic(head)
	if mime is None:
		frappe.throw(
			_(
				"The uploaded file is not a supported document (PDF, PNG, JPEG, GIF, WebP, DOCX, PPTX or XLSX)."
			),
			frappe.ValidationError,
		)
	if mime == "application/pdf":
		return "pdf", "", ".pdf"
	if mime.startswith("image/"):
		return "image", "", IMAGE_TO_SUFFIX[mime]

	office_type = office_type_of(full_path)
	if office_type is None:
		frappe.throw(
			_("The uploaded archive is not a supported office document (DOCX, PPTX or XLSX)."),
			frappe.ValidationError,
		)
	return "office", office_type, f".{office_type}"


def _enqueue_conversion(asset_name: str) -> None:
	"""Enqueue the soffice job after the wrapping request commits."""
	frappe.enqueue(
		"lms.lms.document_convert.convert_document",
		queue="long",
		enqueue_after_commit=True,
		timeout=CONVERT_JOB_TIMEOUT,
		asset_name=asset_name,
	)


@frappe.whitelist(methods=["POST"])
def create_document_asset(file_url: str, allow_download: int = 0) -> str:
	"""Wrap an uploaded frappe File into a protected document asset; return its name."""
	_require_upload_permission()
	file_doc = _file_for_url(file_url)
	full_path = Path(file_doc.get_full_path())
	if not full_path.is_file():
		frappe.throw(
			_("The file behind {0} is not stored on this site.").format(file_url), frappe.ValidationError
		)

	kind, office_type, suffix = _classify(full_path)

	# The row is inserted before the move because the asset dir is keyed by
	# the row's name; a move that throws rolls the request (and with it this
	# insert) back, and the except below clears whatever landed on disk.
	asset = frappe.new_doc("LMS Document Asset")
	asset.update(
		{
			"source_file": file_url,
			"original_name": file_doc.file_name or full_path.name,
			"kind": kind,
			"office_type": office_type,
			"status": "Converting" if kind == "office" else "Ready",
			"allow_download": 1 if int(allow_download or 0) else 0,
		}
	)
	# _require_upload_permission above authorizes the whole lifecycle of
	# this row; the doctype's create perm is Moderator-only, which would
	# otherwise lock course authors (Course Instructor, not Moderator) out.
	# nosemgrep: lms-unjustified-ignore-permissions - the API-layer gate above is the authorization; mirrors init_media_upload precedent
	asset.insert(ignore_permissions=True)

	destination = original_path(asset.name, suffix)
	try:
		destination.parent.mkdir(parents=True, exist_ok=True)  # the asset's dir under private/documents
		shutil.move(str(full_path), destination)
	except Exception:
		shutil.rmtree(destination.parent, ignore_errors=True)
		raise

	new_url = original_url(asset.name, suffix)
	frappe.db.set_value("LMS Document Asset", asset.name, "source_file", new_url)
	frappe.db.set_value(
		"File",
		file_doc.name,
		{
			"file_url": new_url,
			"is_private": 1,
			"attached_to_doctype": "LMS Document Asset",
			"attached_to_name": asset.name,
		},
	)
	if kind == "office":
		_enqueue_conversion(asset.name)
	return asset.name
