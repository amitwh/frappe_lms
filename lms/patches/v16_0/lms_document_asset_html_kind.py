# Schema marker: LMS Document Asset's `kind` Select gained the `html`
# option (lms/lms/doctype/lms_document_asset/lms_document_asset.json), the
# first-class kind for branded standalone .html pages: no conversion, Ready
# at once after the wrap, served inline as text/html with the member's
# identity banner injected. The option list is part of the DocType
# definition, which `bench migrate` syncs, so this patch only records the
# change on existing sites; no row needs backfilling (an html asset is
# created only by the new upload path, which writes the kind itself).


def execute():
	"""Intentionally empty; see the module comment above."""
