"""The SVG a lesson stores is markup an author types by hand or pastes from a
tool, so every script-execution vector is stripped at save time while the
drawing vocabulary survives.
"""

import unittest

import frappe

from lms.lms.html_sanitizer import sanitize_svg


class TestSVGSanitizer(unittest.TestCase):
	def test_the_script_tag_is_dropped_and_the_drawing_kept(self):
		result = sanitize_svg('<svg><script>alert(1)</script><rect width="1"/></svg>')
		self.assertIn("<rect", result)
		self.assertNotIn("script", result)

	def test_an_on_attribute_is_dropped(self):
		result = sanitize_svg('<svg onload="alert(1)"><circle r="1"/></svg>')
		self.assertNotIn("onload", result)
		self.assertIn("<circle", result)

	def test_a_foreign_element_is_dropped_wholesale(self):
		"""`<a>` is not in the allowlist, so it and everything under it go."""
		result = sanitize_svg(
			'<svg xmlns:xlink="http://www.w3.org/1999/xlink">'
			'<a xlink:href="https://evil.example"><text>x</text></a></svg>'
		)
		self.assertNotIn("xlink:href", result)
		self.assertNotIn("evil.example", result)

	def test_a_javascript_href_is_dropped(self):
		result = sanitize_svg('<svg><text href="javascript:alert(1)">x</text></svg>')
		self.assertNotIn("javascript:", result)

	def test_a_local_url_reference_is_kept(self):
		result = sanitize_svg('<svg><rect fill="url(#g)"/><linearGradient id="g">...</linearGradient></svg>')
		self.assertIn("url(#g)", result)

	def test_a_remote_url_reference_is_dropped(self):
		result = sanitize_svg('<svg><rect fill="url(https://evil.example/x.png)"/></svg>')
		self.assertNotIn("evil.example", result)

	def test_the_foreign_object_is_dropped(self):
		result = sanitize_svg("<svg><foreignObject><p>hi</p></foreignObject></svg>")
		self.assertNotIn("foreignObject", result)

	def test_the_drawing_vocabulary_survives(self):
		result = sanitize_svg(
			"<svg><text><tspan>hi</tspan></text>"
			'<linearGradient id="g"><stop offset="0" stop-color="#e5461f"/></linearGradient></svg>'
		)
		self.assertIn("<tspan>", result)
		self.assertIn("<linearGradient", result)
		self.assertIn("<stop", result)
		self.assertIn("stop-color", result)

	def test_an_oversized_markup_is_refused(self):
		with self.assertRaises(frappe.exceptions.ValidationError):
			sanitize_svg("<svg>" + "x" * 1_100_000 + "</svg>")

	def test_empty_and_non_svg_markup_return_an_empty_string(self):
		self.assertEqual(sanitize_svg(""), "")
		self.assertEqual(sanitize_svg("<div>not svg</div>"), "")
