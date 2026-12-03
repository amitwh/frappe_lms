"""Filesystem layout for protected document assets under the site's private dir.

Pure ``pathlib`` composition — the sibling of lms/lms/media_paths.py, which
the video pipeline uses the same way — so the module is importable and
testable without frappe. Every path helper accepts ``base`` (the private
documents root); only when ``base`` is None does it lazily import frappe
and resolve ``<site>/private/documents``, so bench code calls
``asset_dir(name)`` while tests pass ``base`` explicitly.

Layout under ``base``::

    DA-YYYY-NNNNN/           asset_dir (created on call)
        original.<ext>       the moved upload — never URL-routable
        derivative.pdf       the soffice PDF of an office original

Only ``asset_dir`` creates directories (``parents=True``, idempotent);
every other helper just composes a path and leaves creation to the
upload/convert code that owns the write. The ``*_url`` helpers return the
site-relative string stored on the row (``source_file`` /
``pdf_derivative_path``): deliberately in frappe's private-file URL form
while pointing at a tree frappe has no route for, so nothing but the
gated serving code can ever reach the bytes.
"""

import re
from pathlib import Path

ASSET_NAME_PATTERN = re.compile(r"DA-\d{4}-\d{5}")

ORIGINAL_STEM = "original"
DERIVATIVE_NAME = "derivative.pdf"


def _resolve_base(base: Path | None) -> Path:
	"""Return the private documents root: the caller's ``base`` or the site path."""
	if base is not None:
		return Path(base)

	import frappe  # lazy: keeps this module importable without frappe

	return Path(frappe.get_site_path("private", "documents"))


def _validate_asset_name(name: str) -> str:
	"""Reject anything that is not exactly one ``format:DA-{YYYY}-{#####}`` name."""
	if not isinstance(name, str) or not name:
		raise ValueError("Document asset name must be a non-empty string")
	if "/" in name or "\\" in name or ".." in name:
		raise ValueError(f"Document asset name must not contain path separators or '..': {name!r}")
	if not ASSET_NAME_PATTERN.fullmatch(name):
		raise ValueError(f"Document asset name {name!r} does not match the autoname format DA-<YYYY>-<NNNNN>")
	return name


def _validate_suffix(suffix: str) -> str:
	"""Reject suffixes that are not a dot-prefixed plain extension."""
	if not isinstance(suffix, str) or not suffix.startswith("."):
		raise ValueError(f"Original-file suffix must start with a dot, got {suffix!r}")
	if "/" in suffix or "\\" in suffix or "\x00" in suffix:
		raise ValueError(f"Original-file suffix must not contain path separators: {suffix!r}")
	return suffix


def _validated_asset_dir(name: str, base: Path | None) -> Path:
	"""Compose ``base/name`` after validating the asset name (never mkdirs)."""
	_validate_asset_name(name)
	return _resolve_base(base) / name


def asset_dir(name: str, base: Path | None = None) -> Path:
	"""Directory holding every file of one asset; created on call (idempotent)."""
	path = _validated_asset_dir(name, base)
	path.mkdir(parents=True, exist_ok=True)
	return path


def original_path(name: str, suffix: str, base: Path | None = None) -> Path:
	"""Path of the moved upload, e.g. ``original.docx`` (never routable)."""
	return _validated_asset_dir(name, base) / f"{ORIGINAL_STEM}{_validate_suffix(suffix)}"


def derivative_path(name: str, base: Path | None = None) -> Path:
	"""Path of the soffice PDF derivative inside the asset dir (never mkdirs)."""
	return _validated_asset_dir(name, base) / DERIVATIVE_NAME


def original_url(name: str, suffix: str) -> str:
	"""Site-relative string stored in ``source_file``; no frappe route serves it."""
	_validate_asset_name(name)
	return f"/private/documents/{name}/{ORIGINAL_STEM}{_validate_suffix(suffix)}"


def derivative_url(name: str) -> str:
	"""Site-relative string stored in ``pdf_derivative_path``; never routable."""
	return f"/private/documents/{_validate_asset_name(name)}/{DERIVATIVE_NAME}"
