# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Whitelisted API for protected video media: chunked upload + token-gated playback.

The upload half is four POST endpoints, all gated: ``init_media_upload`` by
``can_upload_media`` (a Moderator or the instructor of any course — the
``can_modify_course`` bar without its per-course argument), ``put_media_chunk``,
``complete_media_upload`` and ``retry_transcode`` additionally by asset
ownership. The protocol:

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
4. ``retry_transcode`` — re-run the enqueue half for an asset whose transcode
   failed: the asset's owner or a Moderator flips ``Failed → Uploaded`` with
   the same compare-and-set (exactly one racing retry enqueues) and the job
   proceeds as it would for a fresh upload.

The playback half is four GET endpoints that serve the transcoded HLS tree
without ever exposing a directory: ``get_media_playlist`` makes the one
entitlement decision (``can_play_media``, fail closed, never cached), mints an
HMAC playback token (``lms.lms.playback_token``) and returns the master
playlist with every URI rewritten (``lms.lms.media_playlist``) to a
token-gated endpoint; ``get_media_playlist_file`` (variant ``.m3u8``),
``get_media_segment`` (``.ts``) and ``get_media_key`` (the AES key) then gate
purely on the token, whose 300 s TTL bounds how long a minted decision lives.
Captions ride the same gate: ``get_media_captions`` makes the one entitlement
decision and mints the token every listed ``get_media_caption`` URL carries, so
the WebVTT tracks of a multi-language asset expire with the segments they
subtitle.
The endpoints return a werkzeug ``Response``, which frappe's handler passes
straight to the wire (frappe/handler.py ``handle``), so they control their
content types and the key's ``Cache-Control: no-store`` directly.

The module imports only ``frappe`` (plus werkzeug, a frappe dependency) and
the frappe-free ``lms.lms.media_paths`` / ``media_playlist`` /
``playback_token`` at top level, so ``sniff_video_magic`` is importable and
testable without a frappe site (see ``lms/lms/test_media_magic.py``). The
heavier app imports (``lms.lms.utils``, ``lms.lms.permissions``) are resolved
inside the functions.
"""

import json
import re
import shutil
import uuid
from pathlib import Path
from urllib.parse import quote

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils.file_manager import get_file_path
from werkzeug.wrappers import Response

from lms.lms.media_paths import hls_dir, key_path, master_path, original_path, parts_dir
from lms.lms.media_playlist import FILE_NAME_PATTERN, rewrite_playlist
from lms.lms.playback_token import PLAYBACK_TOKEN_TTL, TokenError, sign_token, verify_token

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
	_enqueue_transcode(asset)
	return asset


def _enqueue_transcode(asset: str) -> None:
	"""Enqueue the transcode job with a timeout the job can actually outlive.

	RQ's default job timeout (1500 s) would kill every transcode of a source
	past ~25 minutes — a 45-min lecture needs 25-50 min of real three-rung
	veryfast encoding — and the duration-scaled subprocess cap the job itself
	applies (``max(600 s, 20 x duration)``, lms.lms.ffmpeg_ladder) cannot be
	mirrored here because the duration is probed inside the job. Four hours is
	generous over real encode time while still bounding a wedged ffmpeg.
	"""
	frappe.enqueue(
		"lms.lms.media_transcode.transcode_asset",
		queue="long",
		enqueue_after_commit=True,
		timeout=14400,
		asset_name=asset,
	)


@frappe.whitelist(methods=["POST"])
def retry_transcode(asset: str) -> str:
	"""Re-enqueue the transcode of a ``Failed`` asset; return its name.

	A Failed asset is otherwise stuck: the upload endpoints refuse it (it has
	left the upload stage), so only a bench-side enqueue could recover it. The
	claim is the same compare-and-set ``complete_media_upload`` runs — of two
	racing retries only the one whose conditional UPDATE flips ``Failed`` to
	``Uploaded`` enqueues — and the job then proceeds from ``Uploaded``
	exactly as a fresh upload's would.
	"""
	_require_upload_permission()
	asset_row = _require_asset_access(asset)
	if asset_row.status != "Failed":
		frappe.throw(
			_("Media asset {0} is not Failed (status: {1}); only a failed transcode can be retried.").format(
				asset, asset_row.status
			),
			frappe.ValidationError,
		)

	from frappe.utils import now

	media_asset = frappe.qb.DocType("LMS Media Asset")
	(
		frappe.qb.update(media_asset)
		.set(media_asset.status, "Uploaded")
		.set(media_asset.modified, now())
		.where(media_asset.name == asset)
		.where(media_asset.status == "Failed")
	).run()
	# The loser of a racing retry returns here: the winner already enqueued.
	if frappe.db._cursor.rowcount != 1:
		return asset
	_enqueue_transcode(asset)
	return asset


# --- playback serving (token-gated HLS) ---

HLS_MIME = "application/vnd.apple.mpegurl"
SEGMENT_MIME = "video/mp2t"
KEY_MIME = "application/octet-stream"
JSON_MIME = "application/json"
VTT_MIME = "text/vtt"

# Rate limits sized for playback, not for a human UI — and keyed per viewer:
# ``user_based=True`` makes frappe key every logged-in viewer by session user,
# with guests falling back to the request IP (the default ``ip_based=True``).
# IP-keyed budgets are NAT-hostile: training rooms and corporate proxies put a
# whole cohort behind one address, and a tripped 429 fails closed onto all of
# them at once. Sizing target: 100 concurrent viewers per identity, 6 s
# segments (~600 segment fetches per continuous stream-hour per rendition).
#
# - SEGMENT 60 000/h: 100 streams' worth for one identity. For a logged-in
#   viewer that is pure adaptive-bitrate/retry headroom; for a NAT of guests
#   (preview assets, IP-keyed) it still admits 100 concurrent viewers.
# - VARIANT and KEY 3 600/h: fetched on player boot, rendition switch and seek
#   — a handful per minute at worst, so one per second sustained absorbs
#   aggressive ABR switching without being a free-for-all.
# - CAPTION 3 600/h: fetched on listing and on every language switch, a
#   handful per viewer per session — the same budget as the variant playlists.
# - MASTER 60/h: the entitlement gate — every mint re-runs can_play_media, and
#   guests share their IP's bucket here deliberately. A mint a minute per user
#   is generous for real viewing; tokens live 300 s, so a tighter gate would
#   only break legitimate boots, not shorten exposure.
#
# Tuning: SEGMENT_RATE ≈ (concurrent viewers per identity) × 600; keep the
# master mint the tightest of the four — it alone stands before token mints.
PLAYLIST_RATE = {"limit": 60, "seconds": 60 * 60, "user_based": True}
PLAYLIST_FILE_RATE = {"limit": 3_600, "seconds": 60 * 60, "user_based": True}
SEGMENT_RATE = {"limit": 60_000, "seconds": 60 * 60, "user_based": True}
KEY_RATE = {"limit": 3_600, "seconds": 60 * 60, "user_based": True}
CAPTION_RATE = {"limit": 3_600, "seconds": 60 * 60, "user_based": True}


def playback_hmac_key() -> bytes:
	"""The site's ``encryption_key`` (site config) as the token-signing key.

	Fails closed when the site has none: no key means no tokens, never a
	fallback key a second site could share. ``bench --site <site> execute
	frappe.utils.password.get_encryption_key`` creates and persists one.
	"""
	key = frappe.conf.get("encryption_key")
	if not key:
		frappe.throw(
			_(
				"This site has no encryption_key in its site config, so playback"
				" tokens cannot be signed. Create one (bench --site <site> execute"
				" frappe.utils.password.get_encryption_key) and retry."
			),
			frappe.ValidationError,
		)
	return key.encode("utf-8")


def can_play_media(asset_name: str, user: str) -> bool:
	"""May `user` open `asset_name`'s playlist? Fail closed; never cached.

	True only when the asset exists, is ``Ready``, and one of: the asset is a
	preview (anyone, anonymous included), the user owns it, the user is a
	Moderator, the user instructs a course with a lesson whose content
	references the asset, or the user is enrolled in a *published* course with
	a lesson whose content references the asset and whose release time has
	arrived. Everything else — missing asset, non-Ready status, anonymous
	non-preview, unenrolled, revoked enrollment, unpublished course, an
	instructor of no referencing course, a lesson that has not been released
	yet — is False.
	"""
	from frappe.utils import cint

	from lms.lms.utils import has_moderator_role

	row = frappe.db.get_value(
		"LMS Media Asset", asset_name, ["status", "owner_user", "is_preview_asset"], as_dict=True
	)
	if row is None or row.status != "Ready":
		return False
	if cint(row.is_preview_asset):
		return True
	if not user or user == "Guest":
		return False
	if row.owner_user == user or has_moderator_role(user):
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
	from lms.lms.permissions import asset_is_released

	return asset_is_released(asset_name, user=user, courses=authorized)


def _courses_referencing(asset_name: str) -> set[str]:
	"""Courses with a lesson whose content names the asset.

	The block stores the asset name as a JSON string value, so the stored
	content carries it inside double quotes (``{"asset": "MA-2026-00001"}``).
	Matching the quotes makes the LIKE a whole-token match: a bare
	``%MA-2026-00001%`` would also hit ``MA-2026-000010`` and every longer
	sibling, granting the shorter asset to a learner enrolled through the
	longer one. A legacy ``body`` lesson names the asset inside the
	``{{ ProtectedVideo("MA-2026-00001") }}`` macro, where the same quoted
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


def _instructor_of_any(user: str, courses) -> bool:
	"""The instructor-side grant of ``can_modify_course`` (lms/lms/utils.py).

	``can_modify_course`` answers only for ``frappe.session.user``; this judges
	the requesting user directly — the same Course Instructor existence check
	per course, run once over the set the way ``courses_authored_by``
	(lms/lms/permissions.py) does. An instructor of a referencing course plays
	its videos whether the course is published yet or not, mirroring how
	``can_access_lesson`` grants instructors before publication. Without this
	branch, the bot-uploader workflow (the bot owns every asset) would lock
	every human instructor out of their own course's videos.
	"""
	return bool(
		frappe.db.exists(
			"Course Instructor",
			{"instructor": user, "parent": ["in", list(courses)], "parenttype": "LMS Course"},
		)
	)


def _enrolled_in_published_course(user: str, courses) -> bool:
	"""The enrollment branch of ``can_play_media``.

	Course Lesson has no published flag, so the lessons are only the join from
	asset to their courses — the published check belongs to the course, and
	the enrollment to the user. An expired ``access_until`` window reads as
	not enrolled here, exactly as it does at the lesson gate
	(``permissions.enrollment_is_current``): the window check runs on the
	fetched rows themselves — ``access_until`` rides the same query — the
	shape ``permissions._enrolled_in`` uses, so no row is re-fetched by name.
	"""
	return bool(_authorized_courses(user, courses))


def _authorized_courses(user: str, courses) -> set:
	"""The published-course enrolment gate, and the courses it grants.

	This is the gate itself, not a lookup beside it: a course is in the set
	if and only if the user holds a current enrolment in it and the course is
	published. An empty set therefore means the same thing as a refused
	enrolment branch — the request has no entitlement of this kind — and a
	caller that finds it empty must refuse the request.

	The set, rather than a yes/no, is what the callers want: an asset is often
	carried by lessons in several courses, and the release check must look only
	at the courses the request was actually authorised through. Judging the
	release on every course that mentions the file would let a learner into a
	course whose lesson has not opened by way of a sibling course that shares
	the same asset.

	An expired ``access_until`` window reads as not enrolled, exactly as it
	does at the lesson gate.
	"""
	from lms.lms.permissions import enrollment_is_current

	rows = frappe.get_all(
		"LMS Enrollment",
		filters={"member": user, "course": ["in", list(courses)]},
		fields=["course", "access_until"],
	)
	enrolled = {row.course for row in rows if enrollment_is_current(row)}
	if not enrolled:
		return set()
	published = frappe.get_all(
		"LMS Course", filters={"name": ["in", list(enrolled)], "published": 1}, pluck="name"
	)
	return set(published)


def _mint_playback_token(asset: str) -> str:
	"""One short-lived token binding the current viewer to this asset."""
	user = frappe.session.user
	claims_user = user if user and user != "Guest" else "preview"
	return sign_token(
		playback_hmac_key(),
		{"user": claims_user, "asset": asset, "sid": uuid.uuid4().hex},
		PLAYBACK_TOKEN_TTL,
	)


def _verify_playback_token(asset: str, pt: str) -> dict:
	"""Gate a fetch on the token; any TokenError is a PermissionError (fail closed)."""
	try:
		return verify_token(playback_hmac_key(), pt, asset=asset)
	except TokenError:
		frappe.throw(
			_("This playback link is invalid, expired or meant for another video."),
			frappe.PermissionError,
		)


def _hls_file(asset: str, name: str, required_suffix: str):
	"""A file inside the asset's ``hls`` dir, after the name survives the gate.

	Only a single safe path component may name the file: the whitelist regex,
	no ``..`` anywhere, and the suffix the endpoint exists to serve. Together
	these leave no traversal, encoded or otherwise (the framework has already
	percent-decoded the query parameter by the time it arrives here).
	"""
	if not isinstance(name, str) or ".." in name or not name.endswith(required_suffix):
		frappe.throw(_("Not a servable media file."), frappe.PermissionError)
	if not FILE_NAME_PATTERN.fullmatch(name):
		frappe.throw(_("Not a servable media file."), frappe.PermissionError)
	try:
		path = hls_dir(asset) / name
	except ValueError:
		# media_paths rejects any asset name off the MA-YYYY-NNNNN format; a
		# token can never be minted for such a name, so this is unreachable in
		# practice — held closed anyway.
		frappe.throw(_("Not a servable media file."), frappe.PermissionError)
	if not path.is_file():
		frappe.throw(_("Media file {0} was not found.").format(name), frappe.DoesNotExistError)
	return path


def content_disposition_header(disposition: str, filename: str) -> str:
	"""An RFC 6266/8187 Content-Disposition value that is safe to put on the wire.

	Gunicorn refuses a header value carrying characters outside latin-1, and an
	uploaded file's own name routinely has them (an em-dash in a document title
	once 502'd every serve of that document, so the learner saw no attachment at
	all). The plain ``filename`` fallback is therefore folded to ASCII, and the
	real name travels percent-encoded in ``filename*``, which modern browsers
	prefer when present. Quotes and CR/LF are defused either way — a header
	value can carry none of them.
	"""
	name = (filename or "document").replace('"', "'").replace("\r", " ").replace("\n", " ")
	folded = "".join(ch if 32 <= ord(ch) < 127 else "-" for ch in name)
	value = f'{disposition}; filename="{folded}"'
	if folded != name:
		value += "; filename*=utf-8''" + quote(name, safe="")
	return value


def _media_response(body, content_type: str, filename: str, cache_control: str | None = None) -> Response:
	"""A werkzeug Response returned straight to the wire by frappe's handler."""
	response = Response(body, content_type=content_type)
	response.headers["Content-Disposition"] = content_disposition_header("inline", filename)
	if cache_control:
		response.headers["Cache-Control"] = cache_control
	return response


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(**PLAYLIST_RATE)
def get_media_playlist(asset: str = "") -> Response:
	"""The asset's master playlist with every URI rewritten to a tokened URL.

	The entitlement decision happens here and only here — a fetch endpoint
	never re-checks enrollments, it checks the token — so revoking access is
	revoking the next mint (existing tokens die with their 300 s TTL).
	"""
	user = frappe.session.user
	if not can_play_media(asset, user):
		frappe.throw(
			_("You do not have permission to play media asset {0}.").format(asset),
			frappe.PermissionError,
		)
	master = master_path(asset)
	if not master.is_file():
		frappe.throw(
			_("Media asset {0} has no transcoded playlist yet.").format(asset),
			frappe.DoesNotExistError,
		)
	token = _mint_playback_token(asset)
	return _media_response(rewrite_playlist(master.read_text(), asset, token), HLS_MIME, "master.m3u8")


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(**PLAYLIST_FILE_RATE)
def get_media_playlist_file(asset: str = "", name: str = "", pt: str = "") -> Response:
	"""One variant ``.m3u8`` of the asset, rewritten under the same token."""
	_verify_playback_token(asset, pt)
	path = _hls_file(asset, name, ".m3u8")
	return _media_response(rewrite_playlist(path.read_text(), asset, pt), HLS_MIME, name)


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(**SEGMENT_RATE)
def get_media_segment(asset: str = "", name: str = "", pt: str = "") -> Response:
	"""One ``.ts`` segment of the asset, served from the never-routable hls dir."""
	_verify_playback_token(asset, pt)
	path = _hls_file(asset, name, ".ts")
	return _media_response(path.read_bytes(), SEGMENT_MIME, name)


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(**KEY_RATE)
def get_media_key(asset: str = "", pt: str = "") -> Response:
	"""The asset's 16-byte AES key — the one endpoint that may read it."""
	_verify_playback_token(asset, pt)
	try:
		key_file = key_path(asset)
	except ValueError:
		frappe.throw(_("Not a servable media asset."), frappe.PermissionError)
	if not key_file.is_file():
		frappe.throw(_("Media asset {0} has no playback key.").format(asset), frappe.DoesNotExistError)
	# no-store: a cached key outlives the token that authorised it otherwise.
	return _media_response(key_file.read_bytes(), KEY_MIME, f"{asset}.bin", cache_control="no-store")


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(**CAPTION_RATE)
def get_media_captions(asset: str = "") -> Response:
	"""The asset's caption tracks as ``[{language_code, label, url}]`` JSON.

	The entitlement decision happens here and only here, exactly as in
	``get_media_playlist``: the per-language fetch endpoint below checks only
	the token, so revoking access is revoking the next listing, and every URL
	it minted dies with the token's 300 s TTL. One token serves every row —
	the tracks all belong to the same asset.
	"""
	user = frappe.session.user
	if not can_play_media(asset, user):
		frappe.throw(
			_("You do not have permission to play media asset {0}.").format(asset),
			frappe.PermissionError,
		)
	captions = frappe.get_all(
		"LMS Media Caption",
		filters={"parent": asset, "parenttype": "LMS Media Asset"},
		fields=["language_code", "label"],
		order_by="idx asc",
	)
	token = _mint_playback_token(asset)
	listing = [
		{
			"language_code": row.language_code,
			"label": row.label,
			"url": (
				f"/api/method/lms.lms.api_media.get_media_caption"
				f"?asset={asset}&lang={quote(row.language_code, safe='')}&pt={token}"
			),
		}
		for row in captions
	]
	return _media_response(json.dumps(listing), JSON_MIME, f"{asset}-captions.json")


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(**CAPTION_RATE)
def get_media_caption(asset: str = "", lang: str = "", pt: str = "") -> Response:
	"""One caption track's WebVTT bytes, served on the token alone.

	The gate is the same fail-closed check the segment endpoints run — any
	TokenError is a PermissionError — so a caption URL without a valid ``pt``,
	or one minted for another asset, is refused like a segment is.
	"""
	_verify_playback_token(asset, pt)
	row = frappe.db.get_value(
		"LMS Media Caption",
		{"parent": asset, "parenttype": "LMS Media Asset", "language_code": lang},
		["caption_file", "label"],
		as_dict=True,
		order_by="idx asc",
	)
	if row is None or not row.caption_file:
		frappe.throw(
			_("Media asset {0} has no {1} caption track.").format(asset, lang),
			frappe.DoesNotExistError,
		)
	path = Path(get_file_path(row.caption_file))
	if not path.is_file():
		frappe.throw(
			_("Caption file {0} was not found.").format(row.caption_file),
			frappe.DoesNotExistError,
		)
	return _media_response(path.read_bytes(), VTT_MIME, f"{asset}-{lang}.vtt")


def _caption_track_file(file_name: str) -> dict:
	"""The uploaded private File a new caption row will point at.

	The editor uploads the ``.vtt`` through ``lms.lms.uploads.upload_file``
	before calling, so by the time this runs the File row exists; it must be
	a WebVTT file, checked on the file's real name rather than the caller's
	say-so about the row.
	"""
	file_name = (file_name or "").strip()
	if not file_name:
		frappe.throw(_("Choose a WebVTT (.vtt) file to upload."), frappe.ValidationError)
	row = frappe.db.get_value("File", file_name, ["file_name", "file_url"], as_dict=True)
	if row is None:
		frappe.throw(_("Caption file {0} was not found.").format(file_name), frappe.DoesNotExistError)
	if not (row.file_name or "").lower().endswith(".vtt"):
		frappe.throw(
			_("Captions must be WebVTT (.vtt) files; {0} is not one.").format(row.file_name),
			frappe.ValidationError,
		)
	return row


@frappe.whitelist(methods=["POST"])
def add_media_caption(asset: str, language_code: str, label: str, file_name: str) -> dict:
	"""Append one ``LMS Media Caption`` row, pointing at an uploaded WebVTT File.

	The authoring gate is the asset-access check every other asset mutation
	runs: the asset's owner, a Moderator or a site admin. The row is saved onto
	the asset at once — the asset is the shared store, so every lesson using it
	picks the track up without an edit to any of them.
	"""
	_require_asset_access(asset)

	language_code = (language_code or "").strip()
	label = (label or "").strip()
	if not language_code:
		frappe.throw(_("Language code is required."), frappe.ValidationError)
	if not label:
		frappe.throw(_("Caption label is required."), frappe.ValidationError)
	if frappe.db.exists(
		"LMS Media Caption",
		{"parent": asset, "parenttype": "LMS Media Asset", "language_code": language_code},
	):
		frappe.throw(
			_("Media asset {0} already has a {1} caption track.").format(asset, language_code),
			frappe.ValidationError,
		)
	caption_file = _caption_track_file(file_name)

	asset_doc = frappe.get_doc("LMS Media Asset", asset)
	row = asset_doc.append(
		"captions",
		{"language_code": language_code, "label": label, "caption_file": caption_file.file_url},
	)
	# Who may change this asset was decided above; the doctype grants write to
	# desk roles only, which an authoring user is not.
	asset_doc.save(ignore_permissions=True)
	return {"language_code": row.language_code, "label": row.label, "name": row.name}


@frappe.whitelist(methods=["POST"])
def remove_media_caption(asset: str, language_code: str) -> None:
	"""Take one caption track off the asset, named by its language code."""
	_require_asset_access(asset)
	language_code = (language_code or "").strip()

	asset_doc = frappe.get_doc("LMS Media Asset", asset)
	row = next(
		(row for row in asset_doc.get("captions") or [] if row.language_code == language_code),
		None,
	)
	if row is None:
		frappe.throw(
			_("Media asset {0} has no {1} caption track.").format(asset, language_code),
			frappe.DoesNotExistError,
		)
	asset_doc.remove(row)
	asset_doc.save(ignore_permissions=True)
