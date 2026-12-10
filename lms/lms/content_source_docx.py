"""Frappe-free DOCX → HTML conversion for the lesson document import.

The first half of the docx import path: raw ``.docx`` bytes in, the HTML that
:func:`lms.lms.content_source.html_to_blocks` consumes out. mammoth does the
conversion; every embedded image is replaced by a sequence placeholder
``cid:<n>`` (1-based, in document order) and each image's content type and raw
bytes come back alongside the html, so the caller can store the images and
rewrite the placeholders to real URLs.

Pure stdlib + mammoth: no frappe import, no bs4, so it runs standalone and is
unit-tested without a site — the same rule as :mod:`lms.lms.content_source`.
Malformed archives that mammoth itself rejects surface as mammoth's own
exception; the caller wraps them.

Security posture — hostile zip member names never reach a filename. The
archive is read in memory only: ``namelist`` feeds a set-membership sniff,
mammoth parses parts in memory, nothing is ever extracted to disk. The
returned html names every image ``cid:<n>`` and nothing else — no member name,
no output filename — so an entry like ``../../evil.png`` cannot reach a
filesystem path or an attachment name (the advisory behind the mammoth
~=1.13 pin, OSV GHSA-rmjr-87wv-gf87, fixed in 1.11.0).
"""

import io
import re
import zipfile

import mammoth
import mammoth.images

DOCX_MARKER = "word/document.xml"
MAX_DOCX_BYTES = 10_000_000

_CID_SRC = re.compile(r"""src=(["'])(cid:\d+)\1""")


def docx_to_html(data: bytes) -> tuple[str, list[tuple[str, str, bytes]]]:
	"""Convert ``.docx`` bytes to html plus the embedded images.

	Returns ``(html, [("cid:1", "image/png", b"..."), ...])`` — the ``N``-th
	triple carries the content type and the raw bytes of the image whose
	``<img src="cid:N">`` sits ``N``-th in document order, so the caller can
	store the bytes and rewrite the placeholders to real URLs.

	Raises :class:`ValueError` when ``data`` is over the 10 MB import cap, is
	not a zip at all, or is a zip without the ``word/document.xml`` part —
	i.e. anything the docx sniff rejects ("not a docx document"). A docx that
	passes the sniff but mammoth cannot parse propagates mammoth's exception.
	"""
	if len(data) > MAX_DOCX_BYTES:
		raise ValueError(f"docx document is {len(data)} bytes, over the {MAX_DOCX_BYTES} byte import cap")
	try:
		with zipfile.ZipFile(io.BytesIO(data)) as archive:
			names = set(archive.namelist())
	except zipfile.BadZipFile:
		names = set()
	if DOCX_MARKER not in names:
		raise ValueError("not a docx document")

	captured: list[tuple[str, bytes]] = []

	def store_image(image) -> dict[str, str]:
		# Document order is conversion order, so the append index is the cid.
		# The bytes stay in memory only; nothing is written to disk here.
		with image.open() as image_bytes:
			blob = image_bytes.read()
		captured.append((image.content_type, blob))
		return {"src": f"cid:{len(captured)}"}

	result = mammoth.convert_to_html(
		io.BytesIO(data),
		convert_image=mammoth.images.img_element(store_image),
	)
	images = [
		(f"cid:{number}", content_type, blob) for number, (content_type, blob) in enumerate(captured, start=1)
	]
	return result.value, images


def _cid_to_urls(html: str, url_by_cid: dict[str, str]) -> str:
	"""Rewrite the ``cid:<n>`` image placeholders of :func:`docx_to_html`'s html.

	Only ``src`` attributes are touched, in both quote styles; a placeholder
	with no entry in ``url_by_cid`` (mammoth invented one the caller has no
	stored file for) is left as it came. Pure string rewrite: no frappe, no
	I/O — the docx-to-blocks endpoint applies it before ``html_to_blocks``.
	"""

	def replace(match: re.Match) -> str:
		url = url_by_cid.get(match.group(2))
		if url is None:
			return match.group(0)
		return f"src={match.group(1)}{url}{match.group(1)}"

	return _CID_SRC.sub(replace, html)
