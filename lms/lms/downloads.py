# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt
"""Handing a grid to the browser as an Excel or a CSV file.

Both exports of an organisation's records go through here, with the same guard the analytics
report has: text a spreadsheet would read as a formula reaches the sheet with a leading
apostrophe, so a member called `=HYPERLINK(...)` stays a name.
"""

import re

import frappe
from frappe import _
from frappe.utils.csvutils import to_csv
from frappe.utils.xlsxutils import make_xlsx

from lms.lms.analytics_report import FORMULA_PREFIXES, SHEET_COLUMN_WIDTH

GRID_FILE_FORMATS = ("xlsx", "csv")
# Excel reads a UTF-8 file with non-ASCII text correctly only when the file opens with this.
EXCEL_MARK = "\ufeff"


def send_grid(
	filename_stem: str, header: list[str], rows: list[list], file_format: str, sheet_name: str
) -> None:
	"""Answer this request with the grid as `<stem>.<xlsx|csv>`: the header, then a row per record."""
	if file_format not in GRID_FILE_FORMATS:
		frappe.throw(_("Export as {0}.").format(" or ".join(GRID_FILE_FORMATS)), title=_("Invalid format"))
	filename = f"{_slug(filename_stem)}.{file_format}"
	cells = [[grid_cell(cell) for cell in row] for row in (header, *rows)]
	if file_format == "csv":
		frappe.response.result = EXCEL_MARK + to_csv(cells)
		frappe.response.doctype = filename
		frappe.response.type = "csv"
		return
	# The first column is a name on every grid sent from here; the rest hold short values.
	widths = [SHEET_COLUMN_WIDTH] * len(header)
	if widths:
		widths[0] = 32
	frappe.response.filename = filename
	frappe.response.filecontent = make_xlsx(cells, sheet_name, column_widths=widths).getvalue()
	frappe.response.type = "binary"


def grid_cell(value):
	"""A cell as a sheet takes it: a blank for nothing, a guarded string where a formula could start."""
	if value is None:
		return ""
	if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
		return f"'{value}"
	return value


def _slug(value: str) -> str:
	return re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-") or "export"
