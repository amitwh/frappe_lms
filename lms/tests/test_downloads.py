# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.tests import IntegrationTestCase

from lms.lms.downloads import EXCEL_MARK, grid_cell, send_grid


class TestGridDownload(IntegrationTestCase):
	"""The one way an organisation's records leave the site as a file."""

	def tearDown(self):
		frappe.response.result = None
		frappe.response.update(filename=None, filecontent=None, doctype=None, type=None)
		super().tearDown()

	def test_a_cell_a_spreadsheet_would_read_as_a_formula_is_guarded(self):
		self.assertEqual(grid_cell(None), "")
		self.assertEqual(grid_cell(12), 12)
		self.assertEqual(grid_cell("Asha"), "Asha")
		self.assertEqual(grid_cell("=1+1"), "'=1+1")
		self.assertEqual(grid_cell("+91 98"), "'+91 98")
		self.assertEqual(grid_cell("  spaced"), "  spaced")

	def test_csv_opens_in_excel_with_the_header_and_a_quoted_row(self):
		send_grid("SJCPL records", ["Member", "Course"], [["Asha", "=SUM(A1)"], ["Ravi", "CCQS"]], "csv", "x")

		result = frappe.response.result
		self.assertTrue(result.startswith(EXCEL_MARK))
		self.assertEqual(frappe.response.type, "csv")
		self.assertEqual(frappe.response.doctype, "SJCPL-records.csv")
		# The UnicodeWriter quotes text and leaves numbers bare; the formula is guarded.
		self.assertEqual(
			result[len(EXCEL_MARK) :].splitlines(),
			['"Member","Course"', '"Asha","\'=SUM(A1)"', '"Ravi","CCQS"'],
		)

	def test_xlsx_is_an_attachment_with_the_same_cells(self):
		send_grid("SJCPL progress", ["Member", "Done"], [["Asha", 10]], "xlsx", _("Progress"))

		self.assertEqual(frappe.response.type, "binary")
		self.assertEqual(frappe.response.filename, "SJCPL-progress.xlsx")
		# An xlsx file is a zip archive.
		self.assertEqual(bytes(frappe.response.filecontent)[:2], b"PK")

	def test_a_format_outside_the_two_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			send_grid("records", ["Member"], [], "pdf", "x")

	def test_a_name_with_nothing_sluggable_still_gets_a_file(self):
		send_grid("***", ["Member"], [], "csv", "x")

		self.assertEqual(frappe.response.doctype, "export.csv")
