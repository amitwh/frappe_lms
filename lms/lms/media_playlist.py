# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Rewrite an asset's HLS playlists so every URI points at a token-gated endpoint.

PURE module: no frappe, no I/O — importable and testable anywhere
(``python3 -m unittest lms.lms.test_media_playlist``). The serving endpoints in
``lms/lms/api_media.py`` read a playlist off disk, mint a playback token and run
its text through :func:`rewrite_playlist`; the URLs that come out carry the same
token, so the player's next N fetches (variant playlists, segments, the AES key)
are all authorised by the one decision made at mint time.

What gets rewritten (everything else passes through untouched):

* a non-comment line ending ``.ts`` — a segment URI, however it is spelled
  (bare relative name, subpath, absolute URL) — becomes an absolute
  ``get_media_segment`` URL over the URI's basename;
* a non-comment line ending ``.m3u8`` — a variant-playlist URI in a master —
  becomes a ``get_media_playlist_file`` URL, because variant playlists live in
  the same never-routable ``hls`` directory and must be fetched through an
  endpoint too;
* the ``URI="playback"`` key placeholder in ``#EXT-X-KEY`` (quoted, the form
  ffmpeg writes, or unquoted) becomes a ``get_media_key`` URL;
* a quoted ``URI="...ts"`` / ``URI="...m3u8"`` attribute inside any other tag
  (``#EXT-X-MEDIA`` audio renditions, ``#EXT-X-MAP`` init segments) is rewritten
  the same way, keeping its quotes.

A ``.ts``/``.m3u8`` URI whose basename cannot be served — anything with a path
separator, ``..`` or a character outside the endpoint name whitelist — raises
``ValueError``: the caller refuses to serve a playlist it could not fully token
-gate rather than letting a raw URI through.
"""

import re

from lms.lms.ffmpeg_ladder import KEY_URI

_METHOD_PREFIX = "/api/method/lms.lms.api_media."

FILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
"""Names the serving endpoints accept: one path component, no separators.

This is B1's constraint on the transcoded tree (hls.js-standard segment names)
reused at rewrite time, so the rewriter can never mint a URL the endpoints
would reject — or, worse, one that traverses out of the ``hls`` directory.
"""

_URI_ATTRIBUTE = re.compile(r'URI="([^"]+)"')


def _is_servable_name(name: str) -> bool:
	"""True only for single path components the endpoints would accept."""
	return bool(FILE_NAME_PATTERN.fullmatch(name)) and ".." not in name


def _basename(uri: str) -> str:
	"""The last path component of a URI — all the flat ``hls`` dir ever needs."""
	return uri.strip().rsplit("/", 1)[-1]


def segment_url(asset: str, name: str, token: str) -> str:
	"""The token-gated URL of one ``.ts`` segment."""
	return f"{_METHOD_PREFIX}get_media_segment?asset={asset}&name={name}&pt={token}"


def playlist_file_url(asset: str, name: str, token: str) -> str:
	"""The token-gated URL of one ``.m3u8`` file inside the asset's ``hls`` dir."""
	return f"{_METHOD_PREFIX}get_media_playlist_file?asset={asset}&name={name}&pt={token}"


def key_url(asset: str, token: str) -> str:
	"""The token-gated URL of the asset's AES key."""
	return f"{_METHOD_PREFIX}get_media_key?asset={asset}&pt={token}"


def rewrite_playlist(m3u8_text: str, asset: str, token: str) -> str:
	"""Return ``m3u8_text`` with every servable URI swapped for a token-gated URL."""
	lines = [rewrite_line(line, asset, token) for line in m3u8_text.splitlines()]
	rewritten = "\n".join(lines)
	# splitlines drops the final newline; put it back so byte-level consumers
	# (and diffing tests) see a playlist shaped like the one on disk.
	return rewritten + "\n" if m3u8_text.endswith("\n") else rewritten


def rewrite_line(line: str, asset: str, token: str) -> str:
	"""Rewrite one playlist line; see the module docstring for the rules."""
	stripped = line.strip()
	if not stripped:
		return line
	if stripped.startswith("#"):
		return _rewrite_tag_line(line, asset, token)
	if stripped.endswith(".ts"):
		return _rewrite_uri_line(stripped, asset, token, segment_url)
	if stripped.endswith(".m3u8"):
		return _rewrite_uri_line(stripped, asset, token, playlist_file_url)
	return line


def _rewrite_uri_line(uri: str, asset: str, token: str, build) -> str:
	"""Swap a bare segment/variant URI line for its absolute endpoint URL."""
	name = _basename(uri)
	if not _is_servable_name(name):
		raise ValueError(f"playlist URI {uri!r} does not name a servable media file")
	return build(asset, name, token)


def _rewrite_tag_line(line: str, asset: str, token: str) -> str:
	"""Rewrite URI attributes inside a tag: the key placeholder, then media files."""
	# The key placeholder first and exactly once, in either quoting — ffmpeg
	# writes URI="playback" but the unquoted form is legal HLS.
	for placeholder, quoted in ((f'URI="{KEY_URI}"', True), (f"URI={KEY_URI}", False)):
		if placeholder in line:
			replacement = key_url(asset, token)
			if quoted:
				replacement = f'"{replacement}"'
			line = line.replace(placeholder, f"URI={replacement}", 1)
			break
	# Any other media-file URI attribute in the same tag (#EXT-X-MEDIA audio
	# playlists, #EXT-X-MAP init segments) is rewritten too.
	return _rewrite_uri_attributes(line, asset, token)


def _rewrite_uri_attributes(line: str, asset: str, token: str) -> str:
	"""Rewrite quoted ``URI="<file>"`` attributes of media files, keeping quotes."""

	def replace(match: re.Match) -> str:
		uri = match.group(1)
		if uri.endswith(".ts"):
			build, name = segment_url, _basename(uri)
		elif uri.endswith(".m3u8"):
			build, name = playlist_file_url, _basename(uri)
		else:
			return match.group(0)
		if not _is_servable_name(name):
			raise ValueError(f"playlist URI {uri!r} does not name a servable media file")
		return f'URI="{build(asset, name, token)}"'

	return _URI_ATTRIBUTE.sub(replace, line)
