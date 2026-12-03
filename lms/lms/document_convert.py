# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""The enqueued job that converts an office document original into a PDF derivative.

``convert_document`` is what ``create_document_asset`` (lms/lms/api_documents.py)
enqueues on the long queue for office kinds. The status machine it drives::

    Converting ──▶ Ready    (derivative.pdf landed, path recorded)
        │
        └──▶ Failed       (error text set; partial output cleared)

Idempotency: a double enqueue across worker restarts is rare but possible,
so before anything else the job checks whether ``derivative.pdf`` already
exists — the one marker that a run finished its filesystem work. A
duplicate enqueue (or a run that crashed between the rename and the status
write) therefore never re-runs soffice; the row is repaired to ``Ready``
instead. ``Failed`` deliberately does not block a re-run: re-enqueueing a
failed conversion is the recovery path, so the guard is the derivative,
not the status. Two simultaneously live jobs would run soffice on
separate per-job profiles into the same asset dir — same accepted-for-v1
risk as lms.lms.media_transcode; the realistic duplicate is a restarted
worker whose predecessor is already dead.

soffice runs with ``-env:UserInstallation`` pointed at a fresh temp
profile per job (``build_soffice_cmd``): LibreOffice cannot run two
instances against one profile, so concurrent conversions — including one
colliding with an interactive session — would otherwise fail. The profile
dir is removed when the subprocess call returns, either way.

Any exception marks the asset ``Failed`` with its text and re-raises for
frappe's job log. The failure marker is committed before the raise
because a failing background job is rolled back (same reasoning as
lms.lms.media_transcode and the magic-byte failure in api_media.py).
"""

import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlparse

import frappe
from frappe import _

from lms.lms.document_paths import (
	ORIGINAL_STEM,
	asset_dir,
	derivative_path,
	derivative_url,
	original_path,
)

SOFFICE_TIMEOUT_SECONDS = 120
"""Cap on one soffice conversion — sized for a document, not a spreadsheet
model recalculating for minutes; the brief pins 120 s."""

ERROR_TEXT_LIMIT = 500
"""Small Text field cap for the error message."""

STDERR_TAIL = 200
"""How much of soffice's stderr surface in the error text."""

ENV_FLAG = "-env:UserInstallation="

OFFICE_TO_SUFFIX = {"docx": ".docx", "pptx": ".pptx", "xlsx": ".xlsx"}


def build_soffice_cmd(source: Path, outdir: Path) -> list[str]:
	"""Argv of a headless soffice PDF conversion; the caller runs it, not this.

	Pure in the pipeline's sense: no subprocess is spawned and the argv is a
	deterministic shape (asserted by lms/lms/test_document_convert.py) — but
	it does create the per-job profile dir, because the UserInstallation
	target must exist before soffice starts. The caller owns removing it
	once the call returns (``profile_dir_of`` reads it back off the argv).
	"""
	profile = Path(tempfile.mkdtemp(prefix="soffice-profile-"))
	return [
		"soffice",
		f"{ENV_FLAG}{profile.as_uri()}",
		"--headless",
		"--convert-to",
		"pdf",
		"--outdir",
		str(outdir),
		str(source),
	]


def profile_dir_of(cmd: list[str]) -> Path:
	"""The per-job profile dir ``build_soffice_cmd`` created, for cleanup."""
	token = next(argument for argument in cmd if argument.startswith(ENV_FLAG))
	return Path(urlparse(token[len(ENV_FLAG) :]).path)


def _format_error(exception: BaseException) -> str:
	return f"{type(exception).__name__}: {exception}"[:ERROR_TEXT_LIMIT]


def _stderr_tail(stderr: str) -> str:
	return (stderr or "").strip()[-STDERR_TAIL:]


def convert_document(asset_name: str) -> None:
	"""Convert one asset's office original into ``derivative.pdf``; drive its status."""
	asset_row = frappe.db.get_value(
		"LMS Document Asset",
		asset_name,
		["kind", "office_type", "status", "pdf_derivative_path"],
		as_dict=True,
	)
	if asset_row is None:
		frappe.throw(_("Document asset {0} does not exist.").format(asset_name), frappe.DoesNotExistError)
	if asset_row.kind != "office":
		# pdf/image originals are served (stamped) as-is; a mis-enqueued job
		# must never run soffice on them.
		frappe.logger("lms").info(
			f"Document asset {asset_name} is kind {asset_row.kind}; skipping conversion."
		)
		return

	derivative = derivative_path(asset_name)
	if derivative.exists():
		# The derivative is the idempotency marker: an earlier run already
		# did the filesystem work, so repair the row instead of re-running
		# soffice (a duplicate enqueue, or a crash between rename and write).
		url = derivative_url(asset_name)
		if asset_row.status != "Ready" or asset_row.pdf_derivative_path != url:
			frappe.db.set_value(
				"LMS Document Asset", asset_name, {"status": "Ready", "pdf_derivative_path": url, "error": ""}
			)
		return

	outdir = asset_dir(asset_name)
	try:
		suffix = OFFICE_TO_SUFFIX.get(asset_row.office_type)
		if suffix is None:
			raise ValueError(
				f"Office document asset {asset_name} has unsupported office_type {asset_row.office_type!r}."
			)
		original = original_path(asset_name, suffix)
		if not original.is_file():
			raise FileNotFoundError(f"Original {original} of document asset {asset_name} was not found.")
		cmd = build_soffice_cmd(original, outdir)
		try:
			completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
				cmd,
				capture_output=True,
				text=True,
				timeout=SOFFICE_TIMEOUT_SECONDS,
				check=False,
			)
		finally:
			# The profile must not outlive the call, success or failure.
			shutil.rmtree(profile_dir_of(cmd), ignore_errors=True)
		# soffice names its output after the source stem; the pipeline's
		# fixed name is derivative.pdf, so land it with one rename.
		produced = outdir / f"{original.stem}.pdf"
		if completed.returncode != 0:
			raise RuntimeError(f"soffice exited {completed.returncode}: {_stderr_tail(completed.stderr)}")
		if not produced.is_file():
			raise RuntimeError(f"soffice reported success but wrote no {produced.name} into {outdir}.")
		produced.replace(derivative)
	except Exception as exception:
		# A partial soffice output must not linger where a later run (or a
		# naive reader) could mistake it for the derivative.
		(outdir / f"{ORIGINAL_STEM}.pdf").unlink(missing_ok=True)
		frappe.db.set_value(
			"LMS Document Asset", asset_name, {"status": "Failed", "error": _format_error(exception)}
		)
		# frappe's job runner rolls back a failing job; the Failed marker must
		# survive that rollback, so it is committed before the re-raise.
		frappe.db.commit()
		raise

	frappe.db.set_value(
		"LMS Document Asset",
		asset_name,
		{"status": "Ready", "pdf_derivative_path": derivative_url(asset_name), "error": ""},
	)
