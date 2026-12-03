# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Whitelisted chunked-upload API for protected video media (playback lands in task B5).

Three POST endpoints, all gated: ``init_media_upload`` by ``can_upload_media``
(a Moderator or the instructor of any course — the ``can_modify_course`` bar
without its per-course argument), ``put_media_chunk`` and
``complete_media_upload`` additionally by asset ownership. The protocol:

1. ``init_media_upload`` — validate the claimed MIME and total size, create the
   ``LMS Media Asset`` row (status ``Uploading``), return its name.
2. ``put_media_chunk`` — append one ≤ 6 MiB part as
   ``<asset>/parts/part-<seq:05d>``, never past the declared total; the
   response lists every part already on disk so an interrupted upload can
   resume where it stopped.
3. ``complete_media_upload`` — claim the completion with a conditional
   ``Uploading → Uploaded`` UPDATE (exactly one of two racing requests wins,
   the same compare-and-set the email queue's ``claim()`` runs), then
   stream-concatenate the parts, verify the assembled size and magic bytes
   against the claimed MIME, move the file to ``<asset>/original.<ext>``
   (never URL-routable) and enqueue the transcode. A call that finds the
   asset already claimed returns its name without redoing any of that.

The module imports only ``frappe`` and the frappe-free ``lms.lms.media_paths``
at top level, so ``sniff_video_magic`` is importable and testable without a
frappe site (see ``lms/lms/test_media_magic.py``). The heavier app imports
(``lms.lms.utils``, ``lms.lms.permissions``) are resolved inside the functions.
"""

import re
import shutil

import frappe
from frappe import _

from lms.lms.media_paths import original_path, parts_dir

# Boundaries of one upload: the 4 GiB ceiling on the declared total and the
# largest part a single request may carry.
MAX_TOTAL_BYTES = 4_294_967_296
MAX_CHUNK_BYTES = 6 * 1024 * 1024
MAX_SEQ = 100_000
SNIFF_WINDOW = 64 * 1024

# Every MIME the LMS Media Asset accepts, with the suffix the assembled
# original gets. The whitelist mirrors the doctype's Select options.
MIME_TO_SUFFIX = {
	"video/mp4": ".mp4",
	"video/quicktime": ".mov",
	"video/x-matroska": ".mkv",
}

PART_NAME = re.compile(r"part-(\d{5,})")
MATROSKA_MAGIC = b"\x1a\x45\xdf\xa3"
QUICKTIME_BRAND = b"qt  "


def sniff_video_magic(head: bytes) -> str | None:
	"""Canonical MIME of the container whose first bytes are ``head``, else None.

	Both MP4 and QuickTime carry an ``ftyp`` box at offset 4; the major brand at
	offset 8 tells them apart (``qt␠␠`` is QuickTime, every other brand is
	treated as MP4). Matroska starts with the EBML magic ``\\x1a\\x45\\xdf\\xa3``.
	A head shorter than the 12 bytes an ``ftyp`` box needs yields no verdict.
	Pure function: no frappe, no I/O.
	"""
	if head[:4] == MATROSKA_MAGIC:
		return "video/x-matroska"
	if len(head) >= 12 and head[4:8] == b"ftyp":
		return "video/quicktime" if head[8:12] == QUICKTIME_BRAND else "video/mp4"
	return None


def can_upload_media() -> bool:
	"""Who may upload media: a Moderator, or the instructor of any course.

	Mirrors ``can_modify_course`` (lms/lms/utils.py) without the course
	argument: an asset is not bound to one course at upload time, so "authors
	of any course" is the same bar that gates modifying course content.
	"""
	from lms.lms.utils import has_moderator_role

	if has_moderator_role():
		return True
	return bool(
		frappe.db.exists(
			"Course Instructor",
			{"instructor": frappe.session.user, "parenttype": "LMS Course"},
		)
	)


def _require_upload_permission():
	if not can_upload_media():
		frappe.throw(_("You do not have permission to upload media."), frappe.PermissionError)


def _require_asset_access(asset: str) -> dict:
	"""Load the asset row; only its owner, a Moderator or a site admin proceeds."""
	from lms.lms.permissions import is_site_administrator
	from lms.lms.utils import has_moderator_role

	asset_row = frappe.db.get_value(
		"LMS Media Asset", asset, ["owner_user", "status", "total_size_bytes", "mime_type"], as_dict=True
	)
	if asset_row is None:
		frappe.throw(_("Media asset {0} does not exist.").format(asset), frappe.DoesNotExistError)

	if not (asset_row.owner_user == frappe.session.user or has_moderator_role() or is_site_administrator()):
		frappe.throw(
			_("You do not have permission to modify media asset {0}.").format(asset),
			frappe.PermissionError,
		)
	return asset_row


def _read_chunk_body() -> bytes:
	"""The chunk bytes: the multipart ``file`` field when present, else the raw body."""
	request = getattr(frappe.local, "request", None)
	if request is None:
		frappe.throw(_("No request was sent with this chunk."), frappe.ValidationError)

	upload = None
	if getattr(request, "files", None):
		upload = request.files.get("file")
	if upload is not None:
		return upload.read()
	return request.get_data()


def _received_seqs(asset: str) -> list[int]:
	"""Part numbers already on disk, sorted — the client's resume map."""
	seqs = []
	for path in parts_dir(asset).iterdir():
		match = PART_NAME.fullmatch(path.name)
		if match:
			seqs.append(int(match.group(1)))
	return sorted(seqs)


def _coerce_seq(seq) -> int:
	try:
		return int(seq)
	except (TypeError, ValueError):
		frappe.throw(_("Chunk sequence number must be an integer."), frappe.ValidationError)


@frappe.whitelist(methods=["POST"])
def init_media_upload(file_name: str, total_size: int, content_type: str) -> str:
	"""Create the ``LMS Media Asset`` row for an upload and return its name."""
	_require_upload_permission()

	if content_type not in MIME_TO_SUFFIX:
		frappe.throw(
			_("Content type {0} is not a supported video type. Supported: {1}.").format(
				content_type, ", ".join(MIME_TO_SUFFIX)
			),
			frappe.ValidationError,
		)

	try:
		total_size = int(total_size)
	except (TypeError, ValueError):
		frappe.throw(_("Total size must be a whole number of bytes."), frappe.ValidationError)
	if not 0 < total_size <= MAX_TOTAL_BYTES:
		frappe.throw(
			_("Total size must be between 1 byte and {0} bytes.").format(MAX_TOTAL_BYTES),
			frappe.ValidationError,
		)

	asset = frappe.new_doc("LMS Media Asset")
	asset.update(
		{
			"original_name": file_name,
			"mime_type": content_type,
			"status": "Uploading",
			"total_size_bytes": total_size,
			"owner_user": frappe.session.user,
		}
	)
	# can_upload_media() above authorizes the whole lifecycle of this row; the
	# doctype's create perm is Moderator-only, which would otherwise lock
	# course authors (Course Instructor, not Moderator) out of uploading.
	# nosemgrep: lms-unjustified-ignore-permissions - the API-layer gate above is the authorization; mirrors add_member precedent
	asset.insert(ignore_permissions=True)
	return asset.name


@frappe.whitelist(methods=["POST"])
def put_media_chunk(asset: str, seq: int) -> dict:
	"""Write one upload part; return the part numbers on disk so uploads resume."""
	_require_upload_permission()
	asset_row = _require_asset_access(asset)
	if asset_row.status != "Uploading":
		frappe.throw(
			_("Media asset {0} is not accepting chunks (status: {1}).").format(asset, asset_row.status),
			frappe.ValidationError,
		)

	seq = _coerce_seq(seq)
	if not 0 <= seq <= MAX_SEQ:
		frappe.throw(
			_("Chunk sequence number must be between 0 and {0}.").format(MAX_SEQ),
			frappe.ValidationError,
		)

	data = _read_chunk_body()
	if not data:
		frappe.throw(_("The chunk body is empty."), frappe.ValidationError)
	if len(data) > MAX_CHUNK_BYTES:
		frappe.throw(
			_("A chunk may be at most {0} bytes.").format(MAX_CHUNK_BYTES),
			frappe.ValidationError,
		)

	part = parts_dir(asset) / f"part-{seq:05d}"
	# A re-sent part replaces the old bytes, so its previous size leaves the
	# received_bytes total the same way the new size enters it.
	previous = part.stat().st_size if part.exists() else 0
	received = frappe.db.get_value("LMS Media Asset", asset, "received_bytes") or 0
	# The declaration is a ceiling on the bytes that may land under private/media,
	# not just a promise checked once complete assembles: without this, an asset
	# initialized as 4 GiB could carry unlimited re-sent and extra parts.
	if received - previous + len(data) > asset_row.total_size_bytes:
		frappe.throw(
			_("This chunk would push media asset {0} past its declared {1} bytes.").format(
				asset, asset_row.total_size_bytes
			),
			frappe.ValidationError,
		)
	temporary = part.with_name(part.name + ".tmp")
	with open(temporary, "wb") as target:
		target.write(data)
	temporary.replace(part)  # a crash mid-write never leaves a half-written part

	frappe.db.set_value("LMS Media Asset", asset, "received_bytes", received - previous + len(data))

	return {"received_seqs": _received_seqs(asset)}


@frappe.whitelist(methods=["POST"])
def complete_media_upload(asset: str) -> str:
	"""Assemble the parts into the asset's original file and enqueue the transcode.

	Idempotent: a call that finds the asset already Uploaded — or loses the
	claim to a concurrent call — returns its name without re-assembling.
	"""
	_require_upload_permission()
	asset_row = _require_asset_access(asset)
	if asset_row.status == "Uploaded":
		# A repeated complete (double-click, retried POST) must not re-assemble
		# or re-enqueue; the first one already did both.
		return asset
	if asset_row.status != "Uploading":
		frappe.throw(
			_("Media asset {0} has already left the upload stage (status: {1}).").format(
				asset, asset_row.status
			),
			frappe.ValidationError,
		)

	seqs = _received_seqs(asset)
	if not seqs:
		frappe.throw(_("No chunks were received for media asset {0}.").format(asset), frappe.ValidationError)
	if seqs != list(range(len(seqs))):
		frappe.throw(
			_("The chunks of media asset {0} must be numbered 0 through {1} without gaps.").format(
				asset, len(seqs) - 1
			),
			frappe.ValidationError,
		)

	# Claim the completion before touching the filesystem. The conditional
	# UPDATE is a compare-and-set — the email queue's claim() runs the same
	# shape (frappe/email/doctype/email_queue/email_queue.py) — so of two
	# requests that both read status Uploading only the one whose UPDATE flips
	# it assembles; the loser returns instead of deleting parts under the
	# winner or enqueueing a second transcode.
	from frappe.utils import now

	media_asset = frappe.qb.DocType("LMS Media Asset")
	(
		frappe.qb.update(media_asset)
		.set(media_asset.status, "Uploaded")
		.set(media_asset.modified, now())
		.where(media_asset.name == asset)
		.where(media_asset.status == "Uploading")
	).run()
	# rowcount is the DB-API cursor's count of rows the claim changed, read the
	# same way the email queue reads it. Anything but 1 means another request
	# claimed the completion first.
	if frappe.db._cursor.rowcount != 1:
		return asset

	destination = original_path(asset, MIME_TO_SUFFIX[asset_row.mime_type])
	assembled = destination.with_name(".assembling")
	with open(assembled, "wb") as target:
		for seq in seqs:
			with open(parts_dir(asset) / f"part-{seq:05d}", "rb") as source:
				shutil.copyfileobj(source, target)  # streamed; never the whole file in memory
		assembled_size = target.tell()

	if assembled_size != asset_row.total_size_bytes:
		assembled.unlink(missing_ok=True)
		# A request rolls the claim back with everything else on throw; restore
		# the status explicitly so the mismatch leaves the upload resumable for
		# any caller, not only ones wrapped in a request transaction.
		frappe.db.set_value("LMS Media Asset", asset, "status", "Uploading")
		frappe.throw(
			_("Media asset {0} received {1} bytes but {2} were declared.").format(
				asset, assembled_size, asset_row.total_size_bytes
			),
			frappe.ValidationError,
		)

	with open(assembled, "rb") as source:
		sniffed = sniff_video_magic(source.read(SNIFF_WINDOW))
	if sniffed != asset_row.mime_type:
		assembled.unlink(missing_ok=True)
		frappe.db.set_value(
			"LMS Media Asset",
			asset,
			{
				"status": "Failed",
				"error": _("Magic-byte validation failed: expected {0}, detected {1}.").format(
					asset_row.mime_type, sniffed or "no known video container"
				),
			},
		)
		# frappe rolls the request transaction back on every exception
		# (frappe/app.py), so the failure marker must outlive the throw below.
		frappe.db.commit()
		frappe.throw(
			_("The uploaded file of media asset {0} is not a valid {1} video.").format(
				asset, asset_row.mime_type
			),
			frappe.ValidationError,
		)

	assembled.replace(destination)
	# The parts duplicate the assembled original on disk; failing to remove
	# them only leaks space, never correctness, so the cleanup is best-effort.
	shutil.rmtree(parts_dir(asset), ignore_errors=True)
	frappe.enqueue(
		"lms.lms.media_transcode.transcode_asset",
		queue="long",
		enqueue_after_commit=True,
		asset_name=asset,
	)
	return asset
