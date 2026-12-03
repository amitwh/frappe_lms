"""Filesystem layout for protected media assets under the site's private dir.

Pure ``pathlib`` composition: importable and testable without frappe. Every
helper accepts ``base`` (the private media root); only when ``base`` is None
does it lazily import frappe and resolve ``<site>/private/media``, so bench
code calls ``asset_dir(name)`` while tests pass ``base`` explicitly.

Layout under ``base``::

    keys/MA-YYYY-NNNNN.bin   AES-128 key — deliberately outside every asset
                             dir, so no serving code ever walks the asset tree
    MA-YYYY-NNNNN/           asset_dir (created on call)
        parts/               chunked-upload parts (created on call)
        original.mp4         concatenated upload — never URL-routable
        hls/                 segments and variant playlists
            master.m3u8      master playlist served by the playback endpoint
            poster.jpg       poster frame extracted at transcode time

Only ``asset_dir`` and ``parts_dir`` create directories (``parents=True``,
idempotent); every other helper just composes a path and leaves creation to
the upload/transcode code that owns the write.
"""

import re
from pathlib import Path

ASSET_NAME_PATTERN = re.compile(r"MA-\d{4}-\d{5}")


def _resolve_base(base: Path | None) -> Path:
	"""Return the private media root: the caller's ``base`` or the site path."""
	if base is not None:
		return Path(base)

	import frappe  # lazy: keeps this module importable without frappe

	return Path(frappe.get_site_path("private", "media"))


def _validate_asset_name(name: str) -> str:
	"""Reject anything that is not exactly one ``format:MA-{YYYY}-{#####}`` name."""
	if not isinstance(name, str) or not name:
		raise ValueError("Media asset name must be a non-empty string")
	if "/" in name or "\\" in name or ".." in name:
		raise ValueError(f"Media asset name must not contain path separators or '..': {name!r}")
	if not ASSET_NAME_PATTERN.fullmatch(name):
		raise ValueError(f"Media asset name {name!r} does not match the autoname format MA-<YYYY>-<NNNNN>")
	return name


def _validated_asset_dir(name: str, base: Path | None) -> Path:
	"""Compose ``base/name`` after validating the asset name (never mkdirs)."""
	_validate_asset_name(name)
	return _resolve_base(base) / name


def asset_dir(name: str, base: Path | None = None) -> Path:
	"""Directory holding every file of one asset; created on call (idempotent)."""
	path = _validated_asset_dir(name, base)
	path.mkdir(parents=True, exist_ok=True)
	return path


def parts_dir(name: str, base: Path | None = None) -> Path:
	"""Directory holding the chunked-upload parts; created on call (idempotent)."""
	path = _validated_asset_dir(name, base) / "parts"
	path.mkdir(parents=True, exist_ok=True)
	return path


def original_path(name: str, suffix: str, base: Path | None = None) -> Path:
	"""Path of the concatenated upload, e.g. ``original.mp4`` (never routable)."""
	if not isinstance(suffix, str) or not suffix.startswith("."):
		raise ValueError(f"Original-file suffix must start with a dot, got {suffix!r}")
	if "/" in suffix or "\\" in suffix or "\x00" in suffix:
		raise ValueError(f"Original-file suffix must not contain path separators: {suffix!r}")
	return _validated_asset_dir(name, base) / f"original{suffix}"


def hls_dir(name: str, base: Path | None = None) -> Path:
	"""Directory of the transcoded segments and playlists (never mkdirs)."""
	return _validated_asset_dir(name, base) / "hls"


def master_path(name: str, base: Path | None = None) -> Path:
	"""Master playlist inside the HLS dir; what the playback endpoint serves."""
	return hls_dir(name, base) / "master.m3u8"


def poster_path(name: str, base: Path | None = None) -> Path:
	"""Poster frame extracted at transcode time, inside the HLS dir."""
	return hls_dir(name, base) / "poster.jpg"


def key_path(name: str, base: Path | None = None) -> Path:
	"""AES-128 key: ``base/keys/<asset>.bin`` — outside every asset dir."""
	_validate_asset_name(name)
	return _resolve_base(base) / "keys" / f"{name}.bin"
