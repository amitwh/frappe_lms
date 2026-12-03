# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Standalone tests for lms.lms.gst_utils.split_gst -- no frappe site required.

Runs anywhere from the repo root: ``python3 -m unittest lms.lms.test_gst_split -v``.
"""

import unittest

from lms.lms.gst_utils import flt_half_up, split_gst


class TestSplitGST(unittest.TestCase):
	def test_canonical_1180_at_18_percent(self):
		self.assertEqual(
			split_gst(1180),
			{"taxable": 1000.0, "cgst": 90.0, "sgst": 90.0, "total": 1180.0},
		)

	def test_zero_amount_splits_to_zeroes(self):
		self.assertEqual(
			split_gst(0),
			{"taxable": 0.0, "cgst": 0.0, "sgst": 0.0, "total": 0.0},
		)

	def test_533_33_rounding_is_stable(self):
		split = split_gst(533.33)

		self.assertEqual(split["taxable"], 451.97)
		self.assertEqual(split["cgst"], 40.68)
		self.assertEqual(split["sgst"], 40.68)
		self.assertEqual(split["total"], 533.33)
		# Stable: the rounded parts sum back to the rounded total, and re-splitting
		# the output's total reproduces the output exactly.
		self.assertEqual(split["taxable"] + split["cgst"] + split["sgst"], split["total"])
		self.assertEqual(split_gst(split["total"]), split)

	def test_zero_rate_keeps_full_amount_taxable(self):
		self.assertEqual(
			split_gst(1180, gst_rate=0),
			{"taxable": 1180.0, "cgst": 0.0, "sgst": 0.0, "total": 1180.0},
		)

	def test_keys_are_exactly_the_four_contract_keys(self):
		self.assertEqual(set(split_gst(1180)), {"taxable", "cgst", "sgst", "total"})

	def test_custom_round_fn_is_honoured(self):
		split = split_gst(1180, round_fn=lambda value, precision: float(int(value)))

		self.assertEqual(split, {"taxable": 1000.0, "cgst": 90.0, "sgst": 90.0, "total": 1180.0})

	def test_flt_half_up_rounds_half_up_at_two_decimals(self):
		self.assertEqual(flt_half_up(40.675), 40.68)
		self.assertEqual(flt_half_up(40.674), 40.67)
		self.assertEqual(flt_half_up(2.005, 2), 2.01)


if __name__ == "__main__":
	unittest.main()
