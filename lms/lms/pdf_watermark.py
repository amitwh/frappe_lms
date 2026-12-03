# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Per-user watermark stamping for protected documents -- pure core.

No frappe import: this module is deliberately standalone so its tests run on
any machine with plain python3 + pypdf + reportlab + Pillow (the entitlement
check and stamped-cache glue live in api_documents.py, not here). Requires
pypdf and reportlab, both pinned in pyproject.toml by the protected-documents
batch; Pillow is a core dependency of frappe itself (``Pillow~=13.0.0`` in
frappe v16), so it arrives transitively and carries no pin of its own here.

Stamps carry ONLY the learner's full name and email -- never a timestamp,
member id or anything else -- so a leaked copy is attributable without the
stamp itself leaking more than the email address already does. The image
stamps (build_stamp_image / stamp_image) share that contract and the PDF
stamp's geometry: the same ``name | email`` label, tiled diagonally every
~400 px, grey at ~12% opacity. inject_stamp carries the same contract into
HTML: a self-contained fixed-position banner div plus an HTML comment, both
carrying the identity label and nothing else, inserted by string surgery
only (no parser, no new dependency).

Empty-input contract: build_stamp_pdf and build_stamp_image raise ValueError
when both name and email are blank (a stamp with no identity provides zero
attribution, so we refuse rather than hand out an effectively unmarked
copy). With only one of the two present they build using whichever they
have. stamp_pdf and stamp_image let pypdf's / Pillow's own errors propagate
for invalid input; nothing is swallowed.
"""

import io
import re
from html import escape as _escape_html

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.lib.colors import Color
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

STAMP_PAGE_SIZE = A4
TILE_STEP = 400  # pt / px; the watermark text repeats on a ~400px grid
ANGLE = 45  # degrees, the diagonal tilt
FONT = "Helvetica"
FONT_SIZE = 10
GREY = Color(0.45, 0.45, 0.45, alpha=0.12)  # grey at ~12% opacity

# The image form of the same stamp: grey 0.45 == (115, 115, 115) at alpha 31
# (~12%), on a fully transparent layer that alpha-composites over whatever
# image it is stamped onto (composited on white the glyphs reach 238 -- the
# same value the PDF stamp's visual verification measured).
STAMP_GREY = (115, 115, 115)
STAMP_ALPHA = 31
STAMP_CANVAS_SIZE = (595, 842)  # px; A4 at 72 dpi, the image stand-in page
STAMP_TILE_PAD = 4  # px of headroom so rotated glyphs never clip
IMAGE_STAMP_FORMATS = {"png", "jpeg"}
IMAGE_FORMAT_BY_PIL = {"PNG": "png", "JPEG": "jpeg"}  # what stamp_image accepts
JPEG_QUALITY = 90  # a stamped jpeg is a re-encode; keep generation loss small


def _stamp_label(member_name: str, email: str) -> str:
	"""The one identity string every stamp draws: ``name | email``.

	Shared by the PDF and image builders so the two cannot drift. Raises
	ValueError when both inputs are blank; see the module docstring for why.
	"""
	name = (member_name or "").strip()
	mail = (email or "").strip()
	if not name and not mail:
		raise ValueError("Watermark stamp needs at least a member name or an email")
	return " | ".join(part for part in (name, mail) if part)


def build_stamp_pdf(member_name: str, email: str) -> bytes:
	"""Build a one-page, in-memory overlay PDF carrying the learner's identity.

	:param member_name: the learner's full name.
	:param email: the learner's email address.

	The page is A4 with the identity tiled diagonally (45 degrees) every
	~400px in grey at ~12% opacity -- legible on every part of the page
	without obscuring content underneath. Raises ValueError when both inputs
	are blank; see the module docstring for why.
	"""
	label = _stamp_label(member_name, email)

	buf = io.BytesIO()
	c = canvas.Canvas(buf, pagesize=STAMP_PAGE_SIZE)
	page_w, page_h = STAMP_PAGE_SIZE
	c.setFont(FONT, FONT_SIZE)
	c.setFillColor(GREY)
	# Tile a grid that overhangs the page on all sides so rotated text still
	# covers the corners.
	for y in range(-TILE_STEP, int(page_h) + TILE_STEP, TILE_STEP):
		for x in range(-TILE_STEP, int(page_w) + TILE_STEP, TILE_STEP):
			c.saveState()
			c.translate(x, y)
			c.rotate(ANGLE)
			c.drawCentredString(0, 0, label)
			c.restoreState()
	c.showPage()
	c.save()
	return buf.getvalue()


def stamp_pdf(source_bytes: bytes, stamp_bytes: bytes) -> bytes:
	"""Overlay ``stamp_bytes`` on every page of ``source_bytes``; return the merged PDF.

	The single stamp page is scaled to each target page's mediabox (and
	translated when the mediabox origin is not 0,0), so one A4 stamp tiles
	portrait, landscape and odd-size pages alike. The overlay is drawn over
	the content -- its ~12% opacity keeps the page readable.
	"""
	# clone_from gives the writer ownership of the pages up front; mutating
	# reader-owned pages is deprecated (removed in pypdf 7).
	writer = PdfWriter(clone_from=io.BytesIO(source_bytes))
	stamp_page = PdfReader(io.BytesIO(stamp_bytes)).pages[0]
	stamp_w = float(stamp_page.mediabox.width)
	stamp_h = float(stamp_page.mediabox.height)

	for page in writer.pages:
		transform = (
			Transformation()
			.scale(float(page.mediabox.width) / stamp_w, float(page.mediabox.height) / stamp_h)
			.translate(float(page.mediabox.left), float(page.mediabox.bottom))
		)
		page.merge_transformed_page(stamp_page, transform, over=True)

	out = io.BytesIO()
	writer.write(out)
	return out.getvalue()


# --- image stamps (the same identity contract and geometry, via Pillow) ---


def _tiled_stamp_layer(size: tuple[int, int], member_name: str, email: str) -> Image:
	"""A transparent RGBA layer of ``size`` with the identity tiled diagonally.

	The same grid build_stamp_pdf draws -- the label centred on every point of
	a ~400 px lattice, tilted 45 degrees, overhanging the edges so the corners
	are covered -- with the same grey at ~12% opacity. The label is rendered
	solid, rotated once, and only then scaled to ~12% alpha: scaling after
	the rotation keeps the glyph cores at the contract's opacity, whereas
	rotating pre-faded hairlines dilutes them to invisibility. Tiles are
	placed with ``alpha_composite`` on a padded canvas (cropped back to
	``size``): pasting an RGBA tile through itself as a mask would multiply
	its alpha into itself and double-fade the ink.
	"""
	label = _stamp_label(member_name, email)
	font = ImageFont.load_default(size=FONT_SIZE)

	measure = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
	x0, y0, x1, y1 = measure.textbbox((0, 0), label, font=font)
	tile = Image.new("RGBA", (x1 - x0 + 2 * STAMP_TILE_PAD, y1 - y0 + 2 * STAMP_TILE_PAD))
	ImageDraw.Draw(tile).text((STAMP_TILE_PAD - x0, STAMP_TILE_PAD - y0), label, font=font, fill=STAMP_GREY)
	tile = tile.rotate(ANGLE, resample=Image.Resampling.BICUBIC, expand=True)
	red, green, blue, alpha = tile.split()
	alpha = alpha.point(lambda value: value * STAMP_ALPHA // 255)
	tile = Image.merge("RGBA", (red, green, blue, alpha))

	width, height = size
	half_w, half_h = tile.width // 2, tile.height // 2
	pad_x, pad_y = TILE_STEP + tile.width, TILE_STEP + tile.height  # keeps every lattice paste in bounds
	canvas = Image.new("RGBA", (width + 2 * pad_x, height + 2 * pad_y))
	for y in range(-TILE_STEP, height + TILE_STEP, TILE_STEP):
		for x in range(-TILE_STEP, width + TILE_STEP, TILE_STEP):
			canvas.alpha_composite(tile, (x - half_w + pad_x, y - half_h + pad_y))
	return canvas.crop((pad_x, pad_y, pad_x + width, pad_y + height))


def build_stamp_image(member_name: str, email: str, fmt: str) -> bytes:
	"""Build a stand-alone stamp canvas carrying the learner's identity.

	:param member_name: the learner's full name.
	:param email: the learner's email address.
	:param fmt: ``"png"`` or ``"jpeg"`` -- the container of the returned bytes.

	The identity is tiled diagonally (45 degrees) every ~400 px in grey at
	~12% opacity on an A4-sized canvas, exactly as build_stamp_pdf tiles its
	page. ``png`` returns the compositable form: the RGBA layer itself, base
	fully transparent. ``jpeg`` cannot carry that alpha, so it returns the
	layer flattened onto BLACK -- a white-free base, chosen so the artifact
	can never masquerade as page content (a white base would imply the stamp
	assumes a white page). stamp_image never uses the jpeg form: it composites
	the alpha onto the actual image, so no base colour reaches served bytes.

	Raises ValueError when both inputs are blank or ``fmt`` is unknown; see
	the module docstring for the blank-input rationale.
	"""
	key = (fmt or "").strip().lower()
	if key not in IMAGE_STAMP_FORMATS:
		raise ValueError(f"Image stamp format must be one of {sorted(IMAGE_STAMP_FORMATS)}, not {fmt!r}")

	layer = _tiled_stamp_layer(STAMP_CANVAS_SIZE, member_name, email)
	buf = io.BytesIO()
	if key == "png":
		layer.save(buf, format="PNG")
	else:
		flattened = Image.alpha_composite(Image.new("RGBA", layer.size, (0, 0, 0, 255)), layer)
		flattened.convert("RGB").save(buf, format="JPEG", quality=JPEG_QUALITY)
	return buf.getvalue()


def stamp_image(source_bytes: bytes, member_name: str, email: str) -> tuple[bytes, str]:
	"""Overlay the learner's stamp on an image; return ``(stamped, out_fmt)``.

	``out_fmt`` is ``"png"`` or ``"jpeg"`` and always equals the source's own
	format, detected from the image bytes (never the file name): a jpeg stays
	jpeg, a png stays png. The stamp layer is drawn at the image's own size
	(same lattice as the PDF stamp) and alpha-composited onto the actual
	pixels, so for a jpeg the ~12% alpha flattens onto the image content --
	never onto a white base -- and for a png the source's own transparency
	survives the composite.

	Raises ValueError for any non-png/jpeg input (gif, webp, or anything
	Pillow does not recognise as an image). Pillow's own errors propagate for
	damaged input; nothing is swallowed.
	"""
	with Image.open(io.BytesIO(source_bytes)) as image:
		out_fmt = IMAGE_FORMAT_BY_PIL.get(image.format or "")
		if out_fmt is None:
			raise ValueError(
				f"Image stamping supports PNG and JPEG sources, not {(image.format or 'unrecognised')!r}"
			)
		base = image.convert("RGBA")  # loads the image; normalises palette/CMYK

	stamped = Image.alpha_composite(base, _tiled_stamp_layer(base.size, member_name, email))
	buf = io.BytesIO()
	if out_fmt == "jpeg":
		stamped.convert("RGB").save(buf, format="JPEG", quality=JPEG_QUALITY)
	else:
		stamped.save(buf, format="PNG")
	return buf.getvalue(), out_fmt


# --- html stamps (the same identity contract, via string insertion only) ---

HTML_STAMP_MARKER = "data-ci-stamp"
"""The attribute whose presence marks an already-stamped document: the
idempotency probe inject_stamp checks before touching anything."""

HTML_CLOSING_TAGS = ("</body>", "</html>")
"""Where the banner goes, in preference order: just before ``</body>`` (the
end of the visible page), else just before ``</html>`` (a malformed page
that closed the root anyway), else appended at the very end (no closing tag
at all). Matched case-insensitively."""

HTML_BANNER_STYLE = (
	"position:fixed;top:0;left:0;right:0;z-index:2147483647;"
	"pointer-events:none;user-select:none;margin:0;padding:6px 12px;"
	"text-align:center;font:10px/1.4 sans-serif;"
	"color:rgba(0,0,0,0.35);background:transparent"
)
"""Inline styles and nothing else: the banner must render from the inserted
string alone, with no CSS dependency on the host page (which it must also
never restyle -- inline beats any stylesheet that does not use !important)."""


def inject_stamp(member_name: str, email: str, html: str) -> str:
	"""Return ``html`` carrying the learner's identity banner; pure function.

	:param member_name: the learner's full name.
	:param email: the learner's email address.
	:param html: the source HTML document as text.

	Two insertions, both carrying ONLY the ``name | email`` label: a
	fixed-position, low-contrast banner div (``aria-hidden``,
	``pointer-events:none``, inline styles) and an ``<!-- ci-stamp: ... -->``
	comment for grep-ability in a saved copy. No parser and no new
	dependency: plain string insertion before ``</body>`` (case-insensitive
	fallback before ``</html>``, else appended at the end), so even a
	malformed fragment still gets its banner. The label is HTML-escaped, so
	an adversarial name can neither break out of the div nor terminate the
	comment early (``>`` becomes ``&gt;``).

	Idempotent: a document that already carries ``data-ci-stamp`` is returned
	unchanged, so re-injecting (or stamping an already-stamped derivative)
	never duplicates the banner. Raises ValueError when both identity inputs
	are blank -- the same refusal as the PDF and image builders.
	"""
	if HTML_STAMP_MARKER in html:
		return html

	label = _escape_html(_stamp_label(member_name, email))
	banner = (
		f"<!-- ci-stamp: {label} -->\n"
		f'<div {HTML_STAMP_MARKER}="1" aria-hidden="true" style="{HTML_BANNER_STYLE}">{label}</div>\n'
	)
	for closing in HTML_CLOSING_TAGS:
		found = re.search(re.escape(closing), html, flags=re.IGNORECASE)
		if found:
			return html[: found.start()] + banner + html[found.start() :]
	return html + banner
