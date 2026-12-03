# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""GST split math for the ConcreteInfo LMS invoice print format.

Pure by design: no frappe import, so the tests run on any machine with plain
python3. The invoice template mirrors these formulas (a Jinja print format
cannot import app modules), and its pending-CI render test pins the rendered
CGST/SGST to this function's output so the two cannot drift apart.
"""

from decimal import ROUND_HALF_UP, Decimal


def flt_half_up(value, precision: int = 2) -> float:
	"""frappe.utils.flt's rounding semantics without frappe: half-up at `precision`."""
	quantum = Decimal(1).scaleb(-precision)
	return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))


def split_gst(amount_with_gst: float, gst_rate: float = 18.0, round_fn=None) -> dict:
	"""Split a GST-inclusive amount into its taxable value and CGST/SGST halves.

	:param amount_with_gst: the invoice total, tax included.
	:param gst_rate: the full GST rate in percent; CGST and SGST each take half.
	:param round_fn: a ``(value, precision) -> value`` rounding function with
		flt's signature; defaults to :func:`flt_half_up` so this module stays
		frappe-free.

	Returns ``{"taxable", "cgst", "sgst", "total"}``, each rounded to 2 decimals:
	taxable is ``a / (1 + r/100)``, cgst and sgst are ``taxable * r/200`` each,
	and total is the original amount.
	"""
	if round_fn is None:
		round_fn = flt_half_up

	def round2(value):
		return round_fn(value, 2)

	total = round2(amount_with_gst)
	taxable = round2(total / (1 + gst_rate / 100))
	cgst = round2(taxable * gst_rate / 200)
	sgst = round2(taxable * gst_rate / 200)
	return {"taxable": taxable, "cgst": cgst, "sgst": sgst, "total": total}
