# Schema marker: LMS Settings gained the GST / Seller section (seller_legal_name,
# seller_gstin, seller_state, seller_address) used by the GST invoice print
# format. The columns are created by `bench migrate` syncing the DocType file,
# so this patch only records the change on existing sites; there is nothing to
# backfill.


def execute():
	"""Intentionally empty; see the module comment above."""
