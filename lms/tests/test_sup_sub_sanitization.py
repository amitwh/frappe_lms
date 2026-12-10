"""The `<sup>`/`<sub>` the lesson editor's superscript and subscript buttons
write survive the server-side rich-text pass: `sanitize_rich_text` delegates to
Frappe's `sanitize_html`, whose allowlist already carries both tags, and the
app's `disallowed_tags` blocklist (FORM_CONTROL_TAGS) names only form controls.
The tests pin that behavior so a later allowlist tightening cannot silently eat
exponents and chemical formulas out of stored lessons.
"""

from lms.lms.html_sanitizer import FORM_CONTROL_TAGS, sanitize_rich_text
from lms.lms.test_helpers import BaseTestUtils


class TestSupSubSanitization(BaseTestUtils):
	"""The storage-time pass over every Text/Small Text/Text Editor field."""

	def test_superscript_survives_rich_text(self):
		self.assertEqual(
			sanitize_rich_text("x<sup>2</sup>y"),
			"x<sup>2</sup>y",
		)

	def test_subscript_survives_rich_text(self):
		self.assertEqual(
			sanitize_rich_text("H<sub>2</sub>O"),
			"H<sub>2</sub>O",
		)

	def test_handler_on_a_sub_is_stripped_and_the_tag_kept(self):
		clean = sanitize_rich_text("<sub onclick='evil()'>2</sub>")
		self.assertIn("<sub>", clean)
		self.assertNotIn("onclick", clean)

	def test_handler_on_a_sup_is_stripped_and_the_tag_kept(self):
		clean = sanitize_rich_text("<sup onclick='evil()'>2</sup>")
		self.assertIn("<sup>", clean)
		self.assertNotIn("onclick", clean)

	def test_blocklist_only_names_form_controls(self):
		# The guard this suite rests on: the app-side blocklist never grows a
		# typographic tag. If it does, the pins above are the ones to revisit.
		self.assertNotIn("sup", FORM_CONTROL_TAGS)
		self.assertNotIn("sub", FORM_CONTROL_TAGS)
