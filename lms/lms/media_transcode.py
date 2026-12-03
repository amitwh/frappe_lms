# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""The enqueued transcode job that turns an uploaded original into protected HLS.

``transcode_asset`` is what ``complete_media_upload`` (lms/lms/api_media.py)
enqueues on the long queue. The status machine it drives::

    Uploaded ──▶ Processing ──▶ Ready          (tree landed in one rename)
                    │
                    └──▶ Failed                (error text set, tree cleared)

Concurrency and idempotency: a double enqueue across worker restarts is rare
but possible, so the first thing the job does is read the status — ``Ready``
means an earlier job already finished and this one returns without touching
anything. Any other status proceeds: a job that died mid-run leaves the asset
``Processing`` forever, and only a fresh run can recover it. The ladder builds
into the ``hls.tmp`` staging dir and lands the tree at ``hls`` with a single
rename, so a crashed run can never leave a partial tree at the served path,
and ``build_key_material`` reuses the key on disk, so whichever run finishes
last leaves a tree decryptable with the one key that exists. Two
simultaneously live jobs write into the same staging dir unsynchronized —
accepted for v1 (same deterministic names, same key); the realistic
double-enqueue is a restarted worker whose predecessor is already dead.

Any exception marks the asset ``Failed`` with its text, removes the partial
tree, and re-raises for frappe's job log. The failure marker is committed
before the raise because a failing background job is rolled back (same
reasoning as the magic-byte failure in api_media.py).
"""

import shutil

import frappe
from frappe import _

from lms.lms import ffmpeg_ladder
from lms.lms.api_media import MIME_TO_SUFFIX
from lms.lms.media_paths import asset_dir, hls_dir, original_path

KEY_INFO_NAME = "key_info"
"""Transient ffmpeg key-info file inside the (never URL-routable) asset dir."""

HLS_TMP_SUFFIX = ".tmp"
"""The ladder builds into ``hls.tmp`` and lands it with a single rename."""

ERROR_TEXT_LIMIT = 500
"""Small Text field cap for the error message."""


def _format_error(exception: BaseException) -> str:
	return f"{type(exception).__name__}: {exception}"[:ERROR_TEXT_LIMIT]


def transcode_asset(asset_name: str) -> None:
	"""Transcode one asset's original into AES-128 HLS; drive its status."""
	# The Ready check is the job's first read: an asset that is already
	# playable must never be re-transcoded by a duplicate enqueue.
	asset_row = frappe.db.get_value("LMS Media Asset", asset_name, ["status", "mime_type"], as_dict=True)
	if asset_row is None:
		frappe.throw(_("Media asset {0} does not exist.").format(asset_name), frappe.DoesNotExistError)
	if asset_row.status == "Ready":
		frappe.logger("lms").info(f"Media asset {asset_name} is already Ready; skipping duplicate transcode.")
		return

	frappe.db.set_value("LMS Media Asset", asset_name, {"status": "Processing", "error": ""})

	target = hls_dir(asset_name)
	staging = target.with_name(target.name + HLS_TMP_SUFFIX)
	key_info_path = asset_dir(asset_name) / KEY_INFO_NAME
	try:
		# A tree from an earlier run (finished or crashed) is stale the moment
		# this job starts; the staging swap brings the new one in whole.
		shutil.rmtree(target, ignore_errors=True)
		shutil.rmtree(staging, ignore_errors=True)
		if asset_row.mime_type not in MIME_TO_SUFFIX:
			raise ValueError(
				f"Unsupported MIME type {asset_row.mime_type!r}; expected one of {', '.join(MIME_TO_SUFFIX)}"
			)
		original = original_path(asset_name, MIME_TO_SUFFIX[asset_row.mime_type])
		_key, _key_path, _iv_hex, key_info_contents = ffmpeg_ladder.build_key_material(asset_name)
		key_info_path.write_text(key_info_contents)
		result = ffmpeg_ladder.transcode(original, staging, key_info_path)
		# Atomic swap: the tree appears at its final path complete or not at
		# all. rmtree first because rename onto an existing dir fails.
		shutil.rmtree(target, ignore_errors=True)
		staging.rename(target)
	except Exception as exception:
		shutil.rmtree(staging, ignore_errors=True)
		shutil.rmtree(target, ignore_errors=True)
		frappe.db.set_value(
			"LMS Media Asset", asset_name, {"status": "Failed", "error": _format_error(exception)}
		)
		# frappe's job runner rolls back a failing job; the Failed marker must
		# survive that rollback, so it is committed before the re-raise.
		frappe.db.commit()
		raise
	finally:
		key_info_path.unlink(missing_ok=True)

	frappe.db.set_value(
		"LMS Media Asset",
		asset_name,
		{"status": "Ready", "duration_seconds": result["duration_seconds"], "error": ""},
	)
