# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Whitelisted API for protected documents — Task D1: the upload wrap half.

``create_document_asset`` wraps a frappe ``File`` (uploaded through the
standard upload endpoint) into an ``LMS Document Asset``:

1. the permission gate is the media pipeline's ``can_upload_media`` — a
   Moderator or the instructor of any course (the author-style bar);
2. the file's first bytes are magic-sniffed (``sniff_document_magic`` /
   ``office_type_of`` / ``looks_like_html`` — pure/stdlib, importable and
   testable without a site, see lms/lms/test_document_convert.py) and
   classified pdf / image / office (docx, pptx, xlsx) / html; anything
   else is rejected without touching the upload;
3. the file is MOVED out of the uploads tree into
   ``<site>/private/documents/<asset>/original.<ext>`` — the pinned
   originals convention (lms.lms.document_paths): originals live only
   there and frappe has no route into that tree, so the URL the upload
   endpoint handed out stops working the moment the move lands. The File
   row is re-pointed at the new location so it never dangles;
4. office kinds stay ``Converting`` and enqueue the soffice job
   (lms.lms.document_convert.convert_document) after commit; pdf, image
   and html kinds are ``Ready`` immediately — there is nothing to convert.

The serving half (Task D2) is one GET endpoint, ``get_protected_document``:
``can_view_document`` makes the entitlement decision (fail closed, never
cached, the same enrollment-join shape as ``can_play_media`` in
lms/lms/api_media.py), then the member's STAMPED derivative goes out —
PDFs (the original, or an office derivative) and images alike, stamped per
member by lms.lms.pdf_watermark into a cache under the asset's ``stamped``
dir, invalidated by the source file's mtime. An image keeps its own format
(png stays png, jpeg stays jpeg); a gif/webp original is transcoded to a
stamped png because those formats cannot carry a stamp and the original may
never be served unstamped. An html original serves as ``text/html`` with
the member's identity banner injected (``inject_stamp`` — string insertion
only, no parser, no new dependency), cached under the same stamped pattern;
it is the branch that lets branded standalone .html pages ship as protected
training material. ``download=1`` adds only the ``allow_download`` gate,
an ``LMS Download Log`` row and attachment disposition — it serves the
same stamped bytes, so no path anywhere serves the original.
``documents_cache_sweep`` is the daily scheduler entry that prunes that
cache. Nothing here ever returns an asset's path.

The module keeps the import contract of lms/lms/test_document_convert.py:
beyond ``frappe`` itself only stdlib, werkzeug and the pure lms.lms
document/pdf modules are imported at top level, so the frappe-free test
environment can still import it. Anything ``frappe.<submodule>`` resolves
inside the functions.
"""

import hashlib
import io
import os
import shutil
import time
import uuid
from pathlib import Path

import frappe
from frappe import _
from werkzeug.wrappers import Response

from lms.lms.api_media import content_disposition_header
from lms.lms.document_paths import asset_dir, derivative_path, original_path, original_url
from lms.lms.pdf_watermark import build_stamp_pdf, inject_stamp, stamp_image, stamp_pdf

SNIFF_WINDOW = 64 * 1024
HTML_SNIFF_WINDOW = 1024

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


def looks_like_html(head: bytes) -> bool:
	"""Does ``head`` open like an HTML document (``<!doctype html`` / ``<html``)?

	HTML has no magic bytes — it is text — so the sniff is a case-insensitive
	search for either signature within the first KB (a long preamble of
	comments or metadata before the root element stays html; a marker further
	than 1 KB in does not). Pure function: no frappe, no I/O. The binary
	checks in ``sniff_document_magic`` always win: this only ever runs on
	what they rejected, so a pdf/png/zip never reaches it.
	"""
	sample = head[:HTML_SNIFF_WINDOW].decode("utf-8", errors="replace").lower()
	return "<!doctype html" in sample or "<html" in sample


def _require_upload_permission() -> None:
	"""The media pipeline's author-style gate: can_upload_media."""
	from lms.lms.api_media import can_upload_media

	if not can_upload_media():
		frappe.throw(_("You do not have permission to upload documents."), frappe.PermissionError)


def _file_for_url(file_url: str):
	"""The frappe File row the standard upload endpoint created for this URL.

	Only the file's owner or a Moderator may wrap it (``_require_asset_access``
	in lms/lms/api_media.py is the pattern): the upload gate says who may
	upload at all, but a File URL is guessable, and without this check one
	author could wrap — and thereby move — a file another author uploaded.
	"""
	from lms.lms.utils import has_moderator_role

	if not file_url or not isinstance(file_url, str):
		frappe.throw(_("A file_url is required."), frappe.ValidationError)
	name = frappe.db.get_value("File", {"file_url": file_url})
	if name is None:
		frappe.throw(_("No uploaded file matches {0}.").format(file_url), frappe.DoesNotExistError)
	file_doc = frappe.get_doc("File", name)
	if not (file_doc.owner == frappe.session.user or has_moderator_role()):
		frappe.throw(
			_("Only the file's owner or a Moderator may wrap a file into an asset."),
			frappe.PermissionError,
		)
	if file_doc.attached_to_doctype == "LMS Document Asset":
		# A URL that already points under the pinned originals tree belongs to
		# a live asset: wrapping it again would re-find this row and move that
		# asset's original out from under it. Upload the file again instead.
		frappe.throw(
			_("This file is already wrapped by a document asset; upload the file again."),
			frappe.ValidationError,
		)
	return file_doc


def _refuse_encrypted_pdf(full_path: Path) -> None:
	"""Refuse a password-protected or unreadable PDF at upload, not per view.

	An encrypted original cannot be stamped without its password, and one
	whose structure pypdf cannot even parse (the magic is there, the file is
	not) would fail every later serve: either way the upload is refused
	before any row or move. Lazy import: keeps the module's import contract
	(pypdf is a serving-time dependency, not an upload-sniffing one).
	"""
	from pypdf import PdfReader
	from pypdf.errors import PdfReadError

	try:
		encrypted = PdfReader(full_path).is_encrypted
	except PdfReadError:
		# Corrupt bytes read exactly like an encrypted one from here: an
		# original that cannot be opened cannot be stamped either.
		encrypted = True
	if encrypted:
		frappe.throw(
			_("Password-protected or unreadable PDFs are not supported; upload an intact, unencrypted PDF."),
			frappe.ValidationError,
		)


def _classify(full_path: Path) -> tuple[str, str, str]:
	"""(kind, office_type, original suffix) decided by content, never by name."""
	with open(full_path, "rb") as source:
		head = source.read(SNIFF_WINDOW)

	mime = sniff_document_magic(head)
	if mime is None:
		if looks_like_html(head):
			return "html", "", ".html"
		frappe.throw(
			_(
				"The uploaded file is not a supported document (PDF, PNG, JPEG, GIF, WebP, HTML, DOCX, PPTX or XLSX)."
			),
			frappe.ValidationError,
		)
	if mime == "application/pdf":
		_refuse_encrypted_pdf(full_path)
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
def create_document_asset(file_url: str, allow_download: int | str = 0) -> str:
	"""Wrap an uploaded frappe File into a protected document asset; return its name.

	`allow_download` is annotated as an int OR a string on purpose. Frappe
	validates a whitelisted function's arguments against its annotations before
	the body runs, so an `int` annotation turned a stray "banana" into a raw
	type error at the boundary — and the friendly check below it, the one that
	explains what to send instead, could never run. The union lets the value
	through to that check.
	"""
	_require_upload_permission()
	file_doc = _file_for_url(file_url)
	full_path = Path(file_doc.get_full_path())
	if not full_path.is_file():
		frappe.throw(
			_("The file behind {0} is not stored on this site.").format(file_url), frappe.ValidationError
		)

	kind, office_type, suffix = _classify(full_path)

	try:
		allow_download_flag = 1 if int(allow_download or 0) else 0
	except (TypeError, ValueError):
		frappe.throw(_("Allow download must be 0 or 1."), frappe.ValidationError)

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
			"allow_download": allow_download_flag,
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
	# content_hash is cleared with the re-point. The pinned tree is not one of
	# the directories frappe's file machinery may read back (is_safe_path
	# refuses it), and a row that keeps its hash poisons frappe's upload
	# deduplication: a later upload of the same bytes hash-matches this row,
	# adopts the pinned url into the new File doc, and upload_file dies with
	# "Cannot access file path" before create_document_asset can speak. A
	# url-only row is exactly the class Frappe itself keeps hash-free.
	frappe.db.set_value(
		"File",
		file_doc.name,
		{
			"file_url": new_url,
			"is_private": 1,
			"attached_to_doctype": "LMS Document Asset",
			"attached_to_name": asset.name,
			"content_hash": None,
		},
	)
	if kind == "office":
		_enqueue_conversion(asset.name)
	return asset.name


# --- protected serving (entitlement-gated, watermarked) ---

STAMPED_DIR_NAME = "stamped"
STAMPED_CACHE_DAYS = 30
"""Default age at which the daily sweep prunes a cached stamped PDF;
``STAMPED_CACHE_DAYS`` in the site config overrides it (any positive number
of days; a non-positive or missing value falls back to this default)."""

SECONDS_PER_DAY = 24 * 60 * 60

STAMP_BUILD_LOCK_TTL = 120
"""Seconds a stamp build may hold its single-flight lock, and how long a
concurrent first-view waits for that build before building unlocked. No
stamp of one file takes anywhere near this long; the TTL only bounds a
wedged builder so a cohort is never queued behind a dead worker."""

# What an image asset's stamped derivative is served as, per stampable
# format: a png stays png, a jpeg stays jpeg (gif/webp originals are
# transcoded to png -- stamp_image stamps png/jpeg only, and no unstampable
# original may ever be served).
STAMPED_IMAGE_MIME = {"png": "image/png", "jpeg": "image/jpeg"}
STAMPED_IMAGE_SUFFIX = {"png": ".png", "jpeg": ".jpg"}


def can_view_document(asset_name: str, user: str) -> bool:
	"""May `user` open `asset_name`? Fail closed; never cached.

	Mirrors ``can_play_media`` (lms/lms/api_media.py) over the document
	fields: the asset must exist and be ``Ready`` — an office asset still
	Converting serves nothing to anyone — and then one of: the user owns the
	row (its ``owner`` is the uploading user; the doctype has no separate
	owner field), the user is a Moderator, the user instructs a course with a
	lesson whose content references the asset, or the user is enrolled in a
	*published* course with such a lesson. Everything else — missing asset,
	non-Ready status, guests (there is no preview flag to grant them),
	unenrolled, revoked enrollment, unpublished course, an instructor of no
	referencing course, a lesson that has not been released yet — is False.

	The instructor and enrollment branches are api_media's own helpers,
	imported rather than copied so the two gates cannot drift apart (the
	Phase B fix wave rewrote this join once already).
	"""
	# Lazy for the module's import contract (see the docstring up top).
	from lms.lms.api_media import _authorized_courses, _instructor_of_any
	from lms.lms.permissions import asset_is_released
	from lms.lms.utils import has_moderator_role

	row = frappe.db.get_value("LMS Document Asset", asset_name, ["status", "owner"], as_dict=True)
	if row is None or row.status != "Ready":
		return False
	if not user or user == "Guest":
		return False
	if row.owner == user or has_moderator_role(user):
		return True
	courses = _courses_referencing(asset_name)
	if not courses:
		return False
	if _instructor_of_any(user, courses):
		return True
	# The enrolment gate: a current enrolment in a published course, and the
	# courses it grants. An empty set is a refused request.
	authorized = _authorized_courses(user, courses)
	if not authorized:
		return False
	# The enrollment opens the asset, so a lesson that has not been released yet must
	# not hand over its bytes. The release is judged on the courses the enrollment
	# actually opened, so a sibling course that shares the file cannot open this
	# one early.
	return asset_is_released(asset_name, user=user, courses=authorized)


def _courses_referencing(asset_name: str) -> set[str]:
	"""Courses with a lesson whose content names the asset as a quoted JSON token.

	Same join and same quoted-LIKE form as the media pipeline's version
	(lms/lms/api_media.py): the lesson block stores the asset name as a JSON
	string value, so the stored content carries it inside double quotes, and
	matching the quotes makes the LIKE a whole-token match — a bare
	``%DA-2026-00001%`` would also hit ``DA-2026-000010`` and every longer
	sibling, granting the shorter asset to a learner enrolled through the
	longer one. A legacy ``body`` lesson names the asset inside the
	``{{ ProtectedDocument("DA-2026-00001") }}`` macro, where the same quoted
	token appears — so the join reads both columns.
	"""
	return set(
		frappe.get_all(
			"Course Lesson",
			or_filters=[
				["content", "like", f'%"{asset_name}"%'],
				["body", "like", f'%"{asset_name}"%'],
			],
			pluck="course",
		)
	)


def _original_file(asset_name: str, source_file: str) -> Path:
	"""The moved original's path, composed from the pinned URL on the row.

	``source_file`` is written by ``create_document_asset`` in the pinned
	``/private/documents/<asset>/original.<ext>`` form; a row edited into any
	other shape has no servable original and fails closed instead of 500ing.
	"""
	try:
		return original_path(asset_name, Path(source_file or "").suffix)
	except ValueError:
		frappe.throw(_("Document asset {0} has no servable original."), frappe.DoesNotExistError)


def _member_hash(member: str) -> str:
	"""A stable, non-reversible cache key for one viewer."""
	return hashlib.sha256(member.encode("utf-8")).hexdigest()


def stamped_path(asset_name: str, member: str, ext: str = ".pdf") -> Path:
	"""The member's cached stamped derivative under the asset's ``stamped`` dir.

	The filename is the member's hash — never the email itself — so the cache
	tree cannot be read as a member list. One file per (asset, member, ext);
	``_cached_derivative`` decides whether it is still fresh.
	"""
	return asset_dir(asset_name) / STAMPED_DIR_NAME / f"{_member_hash(member)}{ext}"


def _member_identity(member: str) -> tuple[str, str]:
	"""The (full_name, email) the member's stamp draws."""
	return frappe.db.get_value("User", member, ["full_name", "email"]) or ("", "")


def _cached_derivative(asset_name: str, source: Path, member: str, ext: str, build) -> bytes:
	"""A stamped derivative served from the ``stamped/<hash><ext>`` cache.

	Freshness is the source file's mtime: when the original (or an office
	derivative) is rewritten, the cached stamp for it is older than its
	source and is rebuilt by calling ``build``. The write is tmp+replace
	with a per-write tmp name, so a concurrent viewer never reads a
	half-written cache file — nor can two racing first-views replace each
	other's tmp file out from under them (the loser would see its
	``replace`` source vanish mid-flight).

	The build itself is single-flight per cache file: a redis lock (one key
	per asset and member hash) is held across the build, so a cohort opening
	the same large manual together runs ONE pypdf/Pillow pass while the
	waiters block and then read the file the winner wrote — instead of every
	worker building its own copy in parallel and multiplying the memory
	peak. The lock carries its own TTL: a worker that dies mid-build cannot
	wedge the cohort. A waiter that outlives ``blocking_timeout`` builds
	unlocked — the tmp+replace write is what keeps the cache correct, the
	lock only keeps it cheap.
	"""

	def _fresh() -> bool:
		return cache.is_file() and cache.stat().st_mtime >= source.stat().st_mtime

	cache = stamped_path(asset_name, member, ext)
	if _fresh():
		return cache.read_bytes()

	# The key is unprefixed by a site on purpose: make_key reads thread-local
	# conf, and a cross-site collision only over-serializes two builds for
	# the TTL, it never mixes files (the cache tree is per site).
	lock = frappe.cache.lock(
		f"lms:document-stamp:{asset_name}:{cache.name}",
		timeout=STAMP_BUILD_LOCK_TTL,
		blocking_timeout=STAMP_BUILD_LOCK_TTL,
		raise_on_release_error=False,
	)
	acquired = lock.acquire()
	try:
		# The winner of the race may have written the cache while this request
		# waited on the lock; look again before building.
		if acquired and _fresh():
			return cache.read_bytes()
		stamped = build()
		cache.parent.mkdir(parents=True, exist_ok=True)
		temporary = cache.with_name(f"{cache.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
		temporary.write_bytes(stamped)
		temporary.replace(cache)
		return stamped
	finally:
		if acquired:
			lock.release()


def _stamped_pdf(asset_name: str, source: Path, member: str) -> bytes:
	"""The source PDF stamped for `member` (freshness: _cached_derivative)."""

	def build() -> bytes:
		full_name, email = _member_identity(member)
		return stamp_pdf(source.read_bytes(), build_stamp_pdf(full_name, email))

	return _cached_derivative(asset_name, source, member, ".pdf", build)


def _transcoded_png(source: Path) -> bytes:
	"""A gif/webp original re-encoded as PNG so stamp_image can stamp it.

	The PNG is only an intermediate: it is stamped, and the STAMPED png
	derivative is what gets served, so the unstampable original still never
	leaves the server (an animated gif serves its first frame — attribution
	beats animation).
	"""
	from PIL import Image  # lazy: keeps the module's import contract

	with Image.open(source) as image:
		out = io.BytesIO()
		image.convert("RGBA").save(out, format="PNG")
	return out.getvalue()


def _stamped_image(asset_name: str, source: Path, member: str) -> tuple[bytes, str]:
	"""(stamped image bytes, format token) for an image original, via the cache.

	``stamp_image`` stamps PNG and JPEG only, so a gif/webp original goes
	through ``_transcoded_png`` first; any other sniff result means the asset
	holds no stampable image and fails closed. The cache entry is keyed on
	the served format's suffix and mtime-checked against the source, exactly
	like the PDF cache.
	"""
	with source.open("rb") as stream:
		mime = sniff_document_magic(stream.read(SNIFF_WINDOW))
	if mime == "image/png":
		fmt = "png"
	elif mime == "image/jpeg":
		fmt = "jpeg"
	elif mime in ("image/gif", "image/webp"):
		fmt = "png"  # transcoded by build(); the derivative is a png
	else:
		frappe.throw(
			_("Document asset {0} has no servable image.").format(asset_name), frappe.DoesNotExistError
		)

	def build() -> bytes:
		payload = _transcoded_png(source) if mime in ("image/gif", "image/webp") else source.read_bytes()
		stamped, _ = stamp_image(payload, *_member_identity(member))
		return stamped

	return _cached_derivative(asset_name, source, member, STAMPED_IMAGE_SUFFIX[fmt], build), fmt


def _stamped_html(asset_name: str, source: Path, member: str) -> bytes:
	"""The source HTML with the member's banner injected, via the same cache.

	No conversion, no parser: the original's bytes are decoded (utf-8 with
	``errors="replace"`` so a stray invalid byte still serves), the identity
	banner is inserted by string surgery (lms.lms.pdf_watermark.inject_stamp)
	and the result is cached as ``.html`` under the same stamped-dir
	pattern — mtime-invalidated, single-flight built — as the PDF and image
	derivatives. The unstamped original never leaves the server here either.
	"""

	def build() -> bytes:
		full_name, email = _member_identity(member)
		text = source.read_bytes().decode("utf-8", errors="replace")
		return inject_stamp(full_name, email, text).encode("utf-8")

	return _cached_derivative(asset_name, source, member, ".html", build)


def _document_response(body: bytes, content_type: str, filename: str, *, inline: bool) -> Response:
	"""A werkzeug Response returned straight to the wire by frappe's handler.

	``nosniff`` plus an honest content type (sniffed or mapped, never guessed
	from the file name) and ``private, no-cache, no-store`` — a stamped view
	is per member, so neither a shared cache nor the browser's own may keep
	it and hand one viewer another's stamp later.
	"""
	response = Response(body, content_type=content_type)
	disposition = "inline" if inline else "attachment"
	response.headers["Content-Disposition"] = content_disposition_header(disposition, filename)
	response.headers["X-Content-Type-Options"] = "nosniff"
	response.headers["Cache-Control"] = "private, no-cache, no-store"
	return response


def _log_download(asset_name: str, member: str) -> None:
	"""Append the audit row for a served download (insert-only doctype)."""
	frappe.get_doc(
		{
			"doctype": "LMS Download Log",
			"member": member,
			"document_asset": asset_name,
			"ip_address": getattr(frappe.local, "request_ip", None) or "",
		}
	).insert(ignore_permissions=True)


def _stamped_pdf_name(original_name: str, asset: str) -> str:
	"""The filename offered for a stamped PDF serve (office originals gain .pdf)."""
	name = original_name or f"{asset}.pdf"
	if Path(name).suffix.lower() != ".pdf":
		name = f"{Path(name).stem}.pdf"
	return name


def _stamped_image_name(original_name: str, asset: str, fmt: str) -> str:
	"""The filename offered for a stamped image serve.

	The extension must describe the bytes actually served: a transcoded gif
	or webp original is served as png, and the name follows the derivative.
	"""
	suffix = STAMPED_IMAGE_SUFFIX[fmt]
	name = original_name or f"{asset}{suffix}"
	if Path(name).suffix.lower() != suffix:
		name = f"{Path(name).stem}{suffix}"
	return name


def _stamped_html_name(original_name: str, asset: str) -> str:
	"""The filename offered for a stamped html serve (never the raw original name)."""
	name = original_name or f"{asset}.html"
	if Path(name).suffix.lower() != ".html":
		name = f"{Path(name).stem}.html"
	return name


@frappe.whitelist(methods=["GET"])
def get_protected_document(asset: str = "", download: int = 0) -> Response:
	"""Serve one protected document to an entitled viewer.

	The entitlement decision is ``can_view_document`` — fail closed, never
	cached — and it runs on every fetch, so a revoked enrollment blocks the
	very next request. Every path serves the member's STAMPED derivative:
	PDFs the stamped original, office kinds the stamped PDF derivative,
	images a stamped png/jpeg (transcoded to png when the original is a
	gif/webp), html kinds the original with the member's banner injected,
	served as ``text/html``. The original bytes never leave the server.
	``download=1`` only adds the ``allow_download`` gate, an ``LMS Download
	Log`` row and attachment disposition — it serves the same stamped bytes
	as the view.
	"""
	from frappe.utils import cint

	user = frappe.session.user
	if not can_view_document(asset, user):
		frappe.throw(
			_("You do not have permission to open document {0}.").format(asset), frappe.PermissionError
		)

	asset_row = frappe.db.get_value(
		"LMS Document Asset",
		asset,
		["kind", "office_type", "allow_download", "source_file", "original_name"],
		as_dict=True,
	)
	original = _original_file(asset, asset_row.source_file)
	if not original.is_file():
		frappe.throw(_("Document asset {0} has no stored original.").format(asset), frappe.DoesNotExistError)

	if cint(download) and not cint(asset_row.allow_download):
		# The flag is the instructor's decision, not the viewer's; an
		# unflagged asset has no download path at all, only the stamped view.
		frappe.throw(_("Document {0} is not downloadable.").format(asset), frappe.PermissionError)

	if asset_row.kind == "image":
		body, fmt = _stamped_image(asset, original, user)
		content_type = STAMPED_IMAGE_MIME[fmt]
		filename = _stamped_image_name(asset_row.original_name, asset, fmt)
	elif asset_row.kind == "html":
		# An html original serves inline as text/html — the viewer renders it
		# in an iframe — with the member's banner already in the bytes.
		body = _stamped_html(asset, original, user)
		content_type = "text/html; charset=utf-8"
		filename = _stamped_html_name(asset_row.original_name, asset)
	else:
		stamp_source = derivative_path(asset) if asset_row.kind == "office" else original
		if not stamp_source.is_file():
			frappe.throw(
				_("Document asset {0} has no viewable PDF yet.").format(asset), frappe.DoesNotExistError
			)
		body = _stamped_pdf(asset, stamp_source, user)
		content_type = "application/pdf"
		filename = _stamped_pdf_name(asset_row.original_name, asset)

	if cint(download):
		# Logged after the stamped bytes exist: a stamp failure must not
		# append a row for a download that never happened.
		_log_download(asset, user)
		return _document_response(body, content_type, filename, inline=False)
	return _document_response(body, content_type, filename, inline=True)


def documents_cache_sweep() -> None:
	"""Daily scheduler entry: prune stale stamped caches (never the originals).

	Walks ``<site>/private/documents/<asset>/stamped/`` and unlinks cached
	derivatives (pdf, png, jpg, html — and any ``.tmp`` a crashed serve
	left behind) older than ``STAMPED_CACHE_DAYS`` site-config days
	(default 30), then drops a ``stamped`` dir the sweep left empty.
	Originals and office derivatives are rebuild sources, never cache, and
	are not touched; a swept stamp rebuilds on that member's next view. A
	missing root is a site with no documents — nothing to do.
	"""
	from frappe.utils import cint

	days = cint(frappe.conf.get("STAMPED_CACHE_DAYS")) or STAMPED_CACHE_DAYS
	cutoff = time.time() - days * SECONDS_PER_DAY
	root = Path(frappe.get_site_path("private", "documents"))
	if not root.is_dir():
		return
	for cache in root.glob(f"*/{STAMPED_DIR_NAME}/*"):
		if not cache.name.endswith((".pdf", ".png", ".jpg", ".html", ".tmp")):
			continue
		try:
			stale = cache.stat().st_mtime < cutoff
		except FileNotFoundError:
			continue  # a concurrent serve replaced it mid-walk; nothing to prune
		if stale:
			cache.unlink(missing_ok=True)
	for stamped_dir in root.glob(f"*/{STAMPED_DIR_NAME}"):
		try:
			stamped_dir.rmdir()  # only lands when the sweep emptied it
		except OSError:
			pass
