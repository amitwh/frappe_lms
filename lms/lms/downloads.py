# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt
"""Handing a grid to the browser as an Excel or a CSV file.

Both exports of an organisation's records go through here, with the same guard the analytics
report has: text a spreadsheet would read as a formula reaches the sheet with a leading
apostrophe, so a member called `=HYPERLINK(...)` stays a name.
"""

import re
from io import BytesIO

import frappe
import xlsxwriter
from frappe import _
from frappe.utils.csvutils import to_csv
from frappe.utils.xlsxutils import make_xlsx

from lms.lms.analytics_report import FORMULA_PREFIXES, SHEET_COLUMN_WIDTH

GRID_FILE_FORMATS = ("xlsx", "csv")
# Excel reads a UTF-8 file with non-ASCII text correctly only when the file opens with this.
EXCEL_MARK = "\ufeff"


def send_grid(
	filename_stem: str,
	header: list[str],
	rows: list[list],
	file_format: str,
	sheet_name: str,
	extra_sheets: list[tuple[str, list[str], list[list]]] | None = None,
) -> None:
	"""Answer this request with the grid as `<stem>.<xlsx|csv>`: the header, then a row per record.
	Each `(sheet name, header, rows)` grid in `extra_sheets` rides along as a further sheet of the
	workbook; a CSV holds the first grid alone."""
	if file_format not in GRID_FILE_FORMATS:
		frappe.throw(_("Export as {0}.").format(" or ".join(GRID_FILE_FORMATS)), title=_("Invalid format"))
	filename = f"{_slug(filename_stem)}.{file_format}"
	cells, widths = _as_sheet(header, rows)
	if file_format == "csv":
		frappe.response.result = EXCEL_MARK + to_csv(cells)
		frappe.response.doctype = filename
		frappe.response.type = "csv"
		return
	frappe.response.filename = filename
	if not extra_sheets:
		frappe.response.filecontent = make_xlsx(cells, sheet_name, column_widths=widths).getvalue()
	else:
		sheets = [(sheet_name, cells, widths)]
		sheets += [
			(name, *_as_sheet(grid_header, grid_rows)) for name, grid_header, grid_rows in extra_sheets
		]
		frappe.response.filecontent = _multi_sheet_workbook(sheets)
	frappe.response.type = "binary"


def _as_sheet(header: list[str], rows: list[list]) -> tuple[list[list], list[int]]:
	"""The grid's cells as a sheet takes them, and the columns' widths: the first column is a name
	on every grid sent from here, the rest hold short values."""
	cells = [[grid_cell(cell) for cell in row] for row in (header, *rows)]
	widths = [SHEET_COLUMN_WIDTH] * len(header)
	if widths:
		widths[0] = 32
	return cells, widths


def _multi_sheet_workbook(sheets: list[tuple[str, list[list], list[int]]]) -> bytes:
	"""The grids as the sheets of one workbook. Handed a workbook, `make_xlsx` adds its sheet to it
	and leaves closing it to the caller — the one way frappe's writer lets grids share a file."""
	output = BytesIO()
	workbook = xlsxwriter.Workbook(output, {"constant_memory": True})
	for name, cells, widths in sheets:
		make_xlsx(cells, name, wb=workbook, column_widths=widths)
	workbook.close()
	output.seek(0)
	return output.getvalue()


def grid_cell(value):
	"""A cell as a sheet takes it: a blank for nothing, a guarded string where a formula could start."""
	if value is None:
		return ""
	if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
		return f"'{value}"
	return value


def _slug(value: str) -> str:
	return re.sub(r"[^A-Za-z0-9_-]+", "-", value).strip("-") or "export"
