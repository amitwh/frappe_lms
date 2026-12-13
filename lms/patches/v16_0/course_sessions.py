# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt
# Schema marker: LMS Course gained the `sessions` child table and the two
# reminder-time fields. `bench migrate` creates the table and columns from the
# DocType files; there is nothing to backfill.


def execute():
	"""Intentionally empty; see the module comment above."""
