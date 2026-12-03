# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Per-user watermark stamping for protected PDF documents -- pure core.

No frappe import: this module is deliberately standalone so its tests run on
any machine with plain python3 + pypdf + reportlab (the entitlement check and
stamped-cache glue live in api_documents.py, not here). Requires pypdf and
reportlab; both are pinned in pyproject.toml by the protected-documents batch.

Stamps carry ONLY the learner's full name and email -- never a timestamp,
member id or anything else -- so a leaked copy is attributable without the
stamp itself leaking more than the email address already does.

Empty-input contract: build_stamp_pdf raises ValueError when both name and
email are blank (a stamp with no identity provides zero attribution, so we
refuse rather than hand out an effectively unmarked copy). With only one of
the two present it builds using whichever it has. stamp_pdf lets pypdf's own
errors propagate for invalid input; nothing is swallowed.
"""

import io

from pypdf import PdfReader, PdfWriter, Transformation
from reportlab.lib.colors import Color
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

STAMP_PAGE_SIZE = A4
TILE_STEP = 400  # pt; the watermark text repeats on a ~400px grid
ANGLE = 45  # degrees, the diagonal tilt
FONT = "Helvetica"
FONT_SIZE = 10
GREY = Color(0.45, 0.45, 0.45, alpha=0.12)  # grey at ~12% opacity


def build_stamp_pdf(member_name: str, email: str) -> bytes:
	"""Build a one-page, in-memory overlay PDF carrying the learner's identity.

	:param member_name: the learner's full name.
	:param email: the learner's email address.

	The page is A4 with the identity tiled diagonally (45 degrees) every
	~400px in grey at ~12% opacity -- legible on every part of the page
	without obscuring content underneath. Raises ValueError when both inputs
	are blank; see the module docstring for why.
	"""
	name = (member_name or "").strip()
	mail = (email or "").strip()
	if not name and not mail:
		raise ValueError("Watermark stamp needs at least a member name or an email")

	label = " | ".join(part for part in (name, mail) if part)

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
