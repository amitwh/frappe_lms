# Copyright (c) 2026, ConcreteInfo and contributors
# See license.txt
# Schema marker: LMS Settings gained `gst_rate`, the full GST percentage the
# invoice split uses (default 18). `bench migrate` creates the column from the
# DocType file; there is nothing to backfill because 18 was the hard-coded
# rate before this field existed.


def execute():
	"""Intentionally empty; see the module comment above."""
