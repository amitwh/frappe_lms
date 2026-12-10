import unittest

from lms.lms.content_source import (
	EDITOR_BLOCK_TYPES,
	html_to_blocks,
	markdown_to_blocks,
	parse_question_paper,
)


class TestMarkdownToBlocks(unittest.TestCase):
	def test_md_headers_clamped(self):
		blocks = markdown_to_blocks("# One\n\n### Three\n\n##### Five")
		self.assertEqual(
			[(b["type"], b["data"]["level"]) for b in blocks],
			[("header", 2), ("header", 3), ("header", 4)],
		)
		self.assertEqual(blocks[0]["data"]["text"], "One")
		self.assertEqual(blocks[2]["data"]["text"], "Five")

	def test_md_lists_nested_one_level(self):
		blocks = markdown_to_blocks("- a\n  - b\n    - c\n- d")
		self.assertEqual(len(blocks), 1)
		data = blocks[0]["data"]
		self.assertEqual(data["style"], "unordered")
		self.assertEqual(data["items"][0]["content"], "a")
		self.assertEqual(data["items"][0]["items"][0]["content"], "b")
		self.assertEqual(data["items"][0]["items"][1]["content"], "c")
		self.assertEqual(data["items"][1]["content"], "d")
		self.assertEqual(data["items"][1]["items"], [])

	def test_md_ordered_list_style(self):
		blocks = markdown_to_blocks("1. first\n2. second\n  1. nested")
		data = blocks[0]["data"]
		self.assertEqual(blocks[0]["type"], "list")
		self.assertEqual(data["style"], "ordered")
		self.assertEqual(data["items"][0]["content"], "first")
		self.assertEqual(data["items"][0]["items"], [])
		self.assertEqual(data["items"][1]["items"][0]["content"], "nested")

	def test_md_wrapped_list_item_stays_one_item(self):
		"""A list item wrapped over several lines is one item.

		Text written in a text editor wraps, and the continuation is indented.
		Without this, the continuation fell out of the list and became a
		paragraph of its own, which split the sentence across two blocks.
		"""
		blocks = markdown_to_blocks("1. first item, wrapped\n   onto a second line\n2. second item")
		self.assertEqual(len(blocks), 1)
		items = blocks[0]["data"]["items"]
		self.assertEqual(len(items), 2)
		self.assertEqual(items[0]["content"], "first item, wrapped onto a second line")
		self.assertEqual(items[1]["content"], "second item")

	def test_md_wrapped_bullet_keeps_its_inline_formatting(self):
		"""The joined item text is formatted as one piece, not piece by piece."""
		blocks = markdown_to_blocks("- **bold** then\n  wrapped *italic*")
		self.assertEqual(len(blocks), 1)
		self.assertEqual(blocks[0]["data"]["items"][0]["content"], "<b>bold</b> then wrapped <i>italic</i>")

	def test_md_wrapped_nested_item_stays_on_its_parent(self):
		blocks = markdown_to_blocks("- parent\n  - nested, wrapped\n    further down\n- sibling")
		items = blocks[0]["data"]["items"]
		self.assertEqual(items[0]["items"][0]["content"], "nested, wrapped further down")
		self.assertEqual(items[1]["content"], "sibling")

	def test_md_inline_formatting_and_escaping(self):
		blocks = markdown_to_blocks("**b** *i* `c` [t](/u)")
		self.assertEqual(len(blocks), 1)
		self.assertEqual(blocks[0]["type"], "paragraph")
		self.assertEqual(
			blocks[0]["data"]["text"],
			'<b>b</b> <i>i</i> <code>c</code> <a href="/u">t</a>',
		)
		escaped = markdown_to_blocks("Fish & <Chips> > all")
		self.assertEqual(escaped[0]["data"]["text"], "Fish &amp; &lt;Chips&gt; &gt; all")

	def test_md_script_tag_escaped(self):
		blocks = markdown_to_blocks("Intro <script>alert(1)</script> done")
		self.assertEqual(
			blocks[0]["data"]["text"],
			"Intro &lt;script&gt;alert(1)&lt;/script&gt; done",
		)
		html = '<p><img src="/x.png" onerror="alert(1)" alt="x"></p>'
		html_blocks = html_to_blocks(html)
		self.assertEqual(html_blocks[0]["data"]["text"], '<img src="/x.png" alt="x">')

	def test_md_link_url_quote_escaped(self):
		blocks = markdown_to_blocks('[t](/u" onmouseover="alert(1))')
		self.assertEqual(
			blocks[0]["data"]["text"],
			'<a href="/u&quot; onmouseover=&quot;alert(1">t</a>)',
		)
		self.assertEqual(
			markdown_to_blocks("[t](/u)")[0]["data"]["text"],
			'<a href="/u">t</a>',
		)

	def test_md_codeblock_and_image(self):
		md = "```python\nif (a<b) { x }\n```\n\n![A caption](/img/x.png)"
		blocks = markdown_to_blocks(md)
		self.assertEqual(
			blocks[0],
			# Code is stored entity-escaped, the editor's own storage form.
			{"type": "codeBox", "data": {"code": "if (a&lt;b) { x }", "language": "python"}},
		)
		self.assertEqual(
			blocks[1],
			{"type": "image", "data": {"url": "/img/x.png", "caption": "A caption"}},
		)

	def test_md_code_survives_lesson_sanitizer(self):
		# The lesson save runs nh3 over any stored string holding a raw "<" or
		# ">", and a "<" followed by a letter is tokenised as a tag start, so
		# raw code would be truncated. The stored form must hold entities only.
		blocks = markdown_to_blocks("```js\nif (a<b) { x }\n```")
		stored = blocks[0]["data"]["code"]
		self.assertEqual(stored, "if (a&lt;b) { x }")
		self.assertNotIn("<", stored)
		self.assertNotIn(">", stored)
		try:
			import nh3
		except ImportError:
			nh3 = None
		if nh3 is not None:
			self.assertIn("if (a&lt;b) { x }", nh3.clean(stored))
		else:
			# Without nh3 to run, prove the property the sanitizer relies on:
			# no raw "<" is stored, so no tag start can be tokenised.
			self.assertIn("&lt;", stored)

	def test_md_code_span_sentinel_never_collides(self):
		# A literal NUL in the source once matched the code-span sentinel and
		# crashed the restore with an IndexError; the sentinels are now
		# private-use characters no authored source contains.
		blocks = markdown_to_blocks("a \x005\x00 b and `code`")
		self.assertEqual(blocks[0]["data"]["text"], "a \x005\x00 b and <code>code</code>")

	def test_md_blank_line_separates_paragraphs(self):
		blocks = markdown_to_blocks("first para\ncontinues\n\nsecond para")
		self.assertEqual(
			[b["data"]["text"] for b in blocks],
			["first para continues", "second para"],
		)

	def test_md_pipe_table_golden(self):
		md = (
			"| Topic | Detail |\n"
			"|-------|--------|\n"
			"| **Curing** | keeps `moist` & wet |\n"
			"| 7 days | about 70% of <grade> |\n"
		)
		blocks = markdown_to_blocks(md)
		self.assertEqual(len(blocks), 1)
		self.assertEqual(
			blocks[0],
			{
				"type": "table",
				"data": {
					"withHeadings": True,
					"content": [
						["Topic", "Detail"],
						["<b>Curing</b>", "keeps <code>moist</code> &amp; wet"],
						["7 days", "about 70% of &lt;grade&gt;"],
					],
				},
			},
		)

	def test_md_table_alignment_colons_accepted_and_dropped(self):
		# The editor table block has no alignment data, so :--- / :---: / ---:
		# mark a valid delimiter but the alignment itself is silently dropped.
		blocks = markdown_to_blocks("A | B\n:--- | :---:\n1 | ---\n2 | 3")
		self.assertEqual(
			blocks[0]["data"],
			{"withHeadings": True, "content": [["A", "B"], ["1", "---"], ["2", "3"]]},
		)

	def test_md_table_ragged_rows_padded_and_truncated(self):
		blocks = markdown_to_blocks("| A | B | C |\n|---|---|---|\n| only-a |\n| a | b | c | d |")
		self.assertEqual(
			blocks[0]["data"]["content"],
			[["A", "B", "C"], ["only-a", "", ""], ["a", "b", "c"]],
		)

	def test_md_pipe_rows_without_delimiter_stay_paragraph(self):
		# GFM: a table needs the delimiter row right under the header, and one
		# cannot interrupt a paragraph, so bare pipe rows are paragraph text.
		blocks = markdown_to_blocks("| a | b |\n| c | d |")
		self.assertEqual([b["type"] for b in blocks], ["paragraph"])

	def test_md_table_glued_to_a_paragraph_still_becomes_a_table(self):
		# A header+delimiter pair glued straight onto paragraph text (no blank
		# line, the shape authors paste most) must end the paragraph and open
		# the table — not render as pipe text.
		blocks = markdown_to_blocks("Properties of the mix:\n| a | b |\n|---|---|\n| 1 | 2 |")
		self.assertEqual([b["type"] for b in blocks], ["paragraph", "table"])
		self.assertEqual(blocks[0]["data"]["text"], "Properties of the mix:")
		self.assertEqual(
			blocks[1]["data"],
			{"withHeadings": True, "content": [["a", "b"], ["1", "2"]]},
		)

	def test_md_table_escaped_pipe_is_a_literal_pipe(self):
		# GFM: \| inside a cell does not separate cells.
		blocks = markdown_to_blocks("| a \\| b | c |\n|---|---|\n| d | e |")
		self.assertEqual(
			blocks[0]["data"],
			{"withHeadings": True, "content": [["a | b", "c"], ["d", "e"]]},
		)

	def test_md_line_with_only_escaped_pipes_stays_paragraph(self):
		# No unescaped separator pipe, so not a table row — even under a
		# delimiter-looking --- line, which must not turn text into a table.
		blocks = markdown_to_blocks("a \\| b\n---")
		self.assertEqual([b["type"] for b in blocks], ["paragraph"])

	def test_md_table_keeps_document_order(self):
		md = "Intro paragraph\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\n```py\nx=1\n```\n\nOutro paragraph"
		self.assertEqual(
			[b["type"] for b in markdown_to_blocks(md)],
			["paragraph", "table", "codeBox", "paragraph"],
		)

	def test_md_table_eleven_columns_raises(self):
		header = " | ".join(f"c{i}" for i in range(11))
		md = f"|{header}|\n|{'---|' * 11}"
		with self.assertRaises(ValueError) as ctx:
			markdown_to_blocks(md)
		self.assertIn("columns", str(ctx.exception))


class TestHtmlToBlocks(unittest.TestCase):
	def test_html_to_blocks_full_document(self):
		html = (
			"<html><body>"
			"<h1>Doc</h1>"
			"<p>Hello <b>world</b></p>"
			"<ul><li>a</li><li>b<ul><li>b1</li></ul></li></ul>"
			"<pre><code class='language-python'>if (a&lt;b) { x }</code></pre>"
			"<img src='/x.png' alt='An image'>"
			"<table><thead><tr><th>Col 1</th><th>Col 2</th></tr></thead>"
			"<tbody><tr><td>a &lt; b</td><td>b</td></tr></tbody></table>"
			"</body></html>"
		)
		blocks = html_to_blocks(html)
		self.assertEqual(blocks[0], {"type": "header", "data": {"text": "Doc", "level": 2}})
		self.assertEqual(blocks[1], {"type": "paragraph", "data": {"text": "Hello <b>world</b>"}})
		self.assertEqual(blocks[2]["type"], "list")
		self.assertEqual(blocks[2]["data"]["style"], "unordered")
		self.assertEqual(blocks[2]["data"]["items"][0], {"content": "a", "items": []})
		self.assertEqual(blocks[2]["data"]["items"][1]["content"], "b")
		self.assertEqual(blocks[2]["data"]["items"][1]["items"][0]["content"], "b1")
		self.assertEqual(
			blocks[3], {"type": "codeBox", "data": {"code": "if (a&lt;b) { x }", "language": ""}}
		)
		self.assertEqual(blocks[4], {"type": "image", "data": {"url": "/x.png", "caption": "An image"}})
		self.assertEqual(
			blocks[5],
			{
				"type": "table",
				"data": {"withHeadings": True, "content": [["Col 1", "Col 2"], ["a &lt; b", "b"]]},
			},
		)

	def test_html_blockquote_and_script_stripped(self):
		html = "<blockquote><p>Quoted</p></blockquote><p>before<script>evil()</script>after</p>"
		blocks = html_to_blocks(html)
		self.assertEqual([b["type"] for b in blocks], ["paragraph", "paragraph"])
		self.assertEqual(blocks[0]["data"]["text"], "Quoted")
		self.assertEqual(blocks[1]["data"]["text"], "beforeafter")

	def test_html_svg_becomes_svg_block(self):
		# An <svg> drawing is one svgBlock whose markup is the raw element:
		# attributes and namespace declarations survive exactly as authored.
		blocks = html_to_blocks("<p>a</p><svg xmlns='x'><rect/></svg>")
		self.assertEqual([b["type"] for b in blocks], ["paragraph", "svgBlock"])
		self.assertEqual(blocks[0]["data"]["text"], "a")
		self.assertEqual(blocks[1]["data"], {"markup": "<svg xmlns='x'><rect/></svg>"})
		self.assertIn("svgBlock", EDITOR_BLOCK_TYPES)
		self.assertEqual(html_to_blocks("<svg/>")[0]["data"]["markup"], "<svg/>")

	def test_html_svg_script_kept_raw_for_the_save_hook(self):
		# The converter must not mutate the drawing: a <script> inside it stays
		# RAW here. The sanitizer is the save-time hook CourseLesson.validate ->
		# sanitize_lesson_svg_blocks, not this layer.
		blocks = html_to_blocks("<svg><script>alert(1)</script><rect width='2'/></svg>")
		self.assertEqual([b["type"] for b in blocks], ["svgBlock"])
		self.assertEqual(
			blocks[0]["data"]["markup"],
			"<svg><script>alert(1)</script><rect width='2'/></svg>",
		)

	def test_html_svg_nested_in_a_paragraph_is_hoisted(self):
		# An svg inside a paragraph opens its own block at its position: the
		# text before and after it still forms the surrounding paragraphs, and
		# no svg text leaks into either.
		blocks = html_to_blocks("<p>text<svg viewBox='0 0 1 1'><circle/></svg> more</p>")
		self.assertEqual([b["type"] for b in blocks], ["paragraph", "svgBlock", "paragraph"])
		self.assertEqual(blocks[0]["data"]["text"], "text")
		self.assertEqual(blocks[1]["data"]["markup"], "<svg viewBox='0 0 1 1'><circle/></svg>")
		self.assertEqual(blocks[2]["data"]["text"], "more")

	def test_html_svg_element_matching_an_open_ancestor_stays_whole(self):
		# An end tag inside the drawing must not close an open ancestor above
		# it: the inner </div> here may not truncate the svg at "<div>x</div>".
		blocks = html_to_blocks("<div><svg><div>x</div></svg><p>after</p></div>")
		self.assertEqual([b["type"] for b in blocks], ["svgBlock", "paragraph"])
		self.assertEqual(blocks[0]["data"]["markup"], "<svg><div>x</div></svg>")
		self.assertEqual(blocks[1]["data"]["text"], "after")

	def test_html_no_svg_output_unchanged(self):
		# Regression: the svgBlock work must leave documents without svg
		# byte-identical; this expected list is frozen from the pre-svg output.
		html = (
			"<div><h2>Mix design</h2>"
			"<p>Water &amp; cement <em>ratio</em> 0.5</p>"
			"<ol><li>mix</li><li>pour</li></ol>"
			"<blockquote>Cure 7 days</blockquote>"
			"</div>"
		)
		self.assertEqual(
			html_to_blocks(html),
			[
				{"type": "header", "data": {"text": "Mix design", "level": 2}},
				{"type": "paragraph", "data": {"text": "Water &amp; cement <em>ratio</em> 0.5"}},
				{
					"type": "list",
					"data": {
						"style": "ordered",
						"items": [{"content": "mix", "items": []}, {"content": "pour", "items": []}],
					},
				},
				{"type": "paragraph", "data": {"text": "Cure 7 days"}},
			],
		)

	def test_html_header_level_clamped(self):
		blocks = html_to_blocks("<h3>mid</h3><h5>deep</h5><h6>deepest</h6>")
		self.assertEqual(
			[(b["data"]["text"], b["data"]["level"]) for b in blocks],
			[("mid", 3), ("deep", 4), ("deepest", 4)],
		)

	def test_html_blockquote_text_escaped(self):
		blocks = html_to_blocks("<blockquote>a &amp; b &lt; c</blockquote>")
		self.assertEqual(blocks[0]["data"]["text"], "a &amp; b &lt; c")

	def test_html_table_spans_flattened_by_repetition(self):
		# The editor table block has no spans, so a covered position repeats
		# the cell's text; the grid stays aligned with the visual table.
		html = (
			"<table><thead><tr><th rowspan='2'>Spec</th><th colspan='2'>Range</th></tr></thead>"
			"<tbody><tr><td>Min</td><td>Max</td></tr>"
			"<tr><td>Slump</td><td>50</td><td>100</td></tr></tbody></table>"
		)
		blocks = html_to_blocks(html)
		self.assertEqual(
			blocks[0]["data"],
			{
				"withHeadings": True,
				"content": [
					["Spec", "Range", "Range"],
					["Spec", "Min", "Max"],
					["Slump", "50", "100"],
				],
			},
		)

	def test_html_table_without_th_has_no_headings(self):
		blocks = html_to_blocks("<table><tr><td>a</td><td>b</td></tr></table>")
		self.assertEqual(blocks[0]["data"], {"withHeadings": False, "content": [["a", "b"]]})

	def test_html_table_rows_padded_to_grid_width(self):
		# The editor sizes its grid from the FIRST row alone (computeInitialSize)
		# and throws filling a longer one, so a row may never be wider than the
		# first — every row is padded to the table's full width. This rowspan-2
		# header shape once emitted [["Spec"], ["Spec", "Min", "Max"]], which
		# crashed the read-only render in Lesson.vue.
		html = "<table><tr><th rowspan='2'>Spec</th></tr><tr><td>Min</td><td>Max</td></tr></table>"
		blocks = html_to_blocks(html)
		self.assertEqual(
			blocks[0]["data"],
			{
				"withHeadings": True,
				"content": [["Spec", "", ""], ["Spec", "Min", "Max"]],
			},
		)

	def test_html_table_shortest_first_ragged_rows_padded(self):
		# Ragged rows without spans pad the same way: ["a"], ["b", "c"] would
		# crash for the same first-row-width reason.
		blocks = html_to_blocks("<table><tr><td>a</td></tr><tr><td>b</td><td>c</td></tr></table>")
		self.assertEqual(blocks[0]["data"]["content"], [["a", ""], ["b", "c"]])

	def test_html_table_eleven_columns_raises(self):
		row = "".join(f"<td>c{i}</td>" for i in range(11))
		with self.assertRaises(ValueError) as ctx:
			html_to_blocks(f"<table><tr>{row}</tr></table>")
		self.assertIn("columns", str(ctx.exception))

	def test_only_known_block_types(self):
		md = "# H\n\npara\n\n- a\n  - b\n\n```py\nx=1\n```\n\n![alt](/i.png)\n"
		for block in markdown_to_blocks(md):
			self.assertIn(block["type"], EDITOR_BLOCK_TYPES)
		html = "<div><h5>x</h5><p>y <em>z</em></p><ul><li>z</li></ul><blockquote>q</blockquote><svg xmlns='x'><rect/></svg></div>"
		for block in html_to_blocks(html):
			self.assertIn(block["type"], EDITOR_BLOCK_TYPES)


class TestParseQuestionPaper(unittest.TestCase):
	def test_paper_mcq_single_and_multiple(self):
		paper = (
			"# Quiz: Basics\n"
			"\n"
			"passing: 60\n"
			"\n"
			"## Q1. Pick one (marks: 2, type: choices)\n"
			"\n"
			"- [ ] wrong\n"
			"- [x] right\n"
			"\n"
			"## Q2. Pick two (marks: 1)\n"
			"\n"
			"- [x] a\n"
			"- [ ] b\n"
			"- [x] c\n"
		)
		result = parse_question_paper(paper)
		self.assertEqual(result["title"], "Basics")
		self.assertEqual(result["passing_percentage"], 60)
		self.assertEqual(len(result["questions"]), 2)
		q1, q2 = result["questions"]
		self.assertEqual(q1["question"], "Pick one")
		self.assertEqual(q1["type"], "Choices")
		self.assertFalse(q1["multiple"])
		self.assertEqual(q1["marks"], 2)
		self.assertEqual(q1["options"], ["wrong", "right"])
		self.assertEqual(q1["correct"], [2])
		self.assertEqual(q1["answers"], [])
		self.assertIsNone(q1["explanation"])
		self.assertEqual(q2["type"], "Choices")
		self.assertTrue(q2["multiple"])
		self.assertEqual(q2["marks"], 1)
		self.assertEqual(q2["correct"], [1, 3])

	def test_paper_input_and_open_types(self):
		paper = (
			"# Quiz: Mix\n"
			"\n"
			"## Q1. Unit of force? (type: input)\n"
			"\n"
			"ans: newton\n"
			"ans: N\n"
			"\n"
			"> Explanation: SI unit of force.\n"
			"\n"
			"## Q2. Discuss the water-cement ratio. (type: open)\n"
			"\n"
			"> Explanation: Graded manually.\n"
		)
		result = parse_question_paper(paper)
		q1, q2 = result["questions"]
		self.assertEqual(q1["type"], "User Input")
		self.assertEqual(q1["multiple"], False)
		self.assertEqual(q1["answers"], ["newton", "N"])
		self.assertEqual(q1["options"], [])
		self.assertEqual(q1["correct"], [])
		self.assertEqual(q1["explanation"], "SI unit of force.")
		self.assertEqual(q2["type"], "Open Ended")
		self.assertEqual(q2["answers"], [])
		self.assertEqual(q2["options"], [])
		self.assertEqual(q2["explanation"], "Graded manually.")

	def test_paper_marks_and_passing_defaults(self):
		paper = "## Q1. Default marks?\n\n- [x] yes\n- [ ] no\n"
		result = parse_question_paper(paper)
		self.assertIsNone(result["title"])
		self.assertIsNone(result["passing_percentage"])
		self.assertEqual(result["questions"][0]["marks"], 1)
		self.assertEqual(result["questions"][0]["type"], "Choices")

	def test_paper_missing_correct_option_raises(self):
		paper = "## Q1. None marked (type: choices)\n\n- [ ] a\n- [ ] b\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("Q1", str(ctx.exception))

	def test_paper_input_without_answer_raises(self):
		paper = "## Q2. Fill in (type: input)\n\nnothing here\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("Q2", str(ctx.exception))

	def test_paper_unknown_type_raises(self):
		paper = "## Q3. Odd one (type: matching)\n\n- [x] a\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("Q3", str(ctx.exception))

	def test_paper_open_with_options_raises(self):
		paper = "## Q4. Essay (type: open)\n\n- [x] a\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("Q4", str(ctx.exception))

	def test_paper_choices_without_options_raises(self):
		paper = "## Q5. Empty (type: choices)\n\nNo options given.\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("Q5", str(ctx.exception))

	def test_paper_single_option_choices_raises(self):
		paper = "## Q1. Only one? (type: choices)\n\n- [x] lone\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("Q1", str(ctx.exception))

	def test_paper_duplicate_options_raises(self):
		paper = "## Q2. Twins (type: choices)\n\n- [x] same\n- [ ] same\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("Q2", str(ctx.exception))

	def test_paper_eleven_options_raises_with_heading_number(self):
		# The over-limit question keeps the number of its own "## Q3." heading,
		# not its position in the paper (position would say Q2).
		options = "\n".join(f"- [{'x' if i == 1 else ' '}] o{i}" for i in range(1, 12))
		paper = f"# Quiz: Big\n\n## Q1. First\n\n- [x] a\n- [ ] b\n\n## Q3. Many\n\n{options}\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("Q3", str(ctx.exception))

	def test_paper_eleven_answers_raises(self):
		answers = "\n".join(f"ans: a{i}" for i in range(11))
		paper = f"## Q4. Fill in (type: input)\n\n{answers}\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("Q4", str(ctx.exception))

	def test_paper_title_without_questions_raises(self):
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper("# Quiz: Empty Paper\n")
		self.assertIn("no questions", str(ctx.exception))

	def test_paper_passing_above_100_raises(self):
		paper = "# Quiz: High\n\npassing: 101\n\n## Q1. Fine? (type: choices)\n\n- [x] a\n- [ ] b\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("passing", str(ctx.exception))

	def test_paper_marks_below_1_raises(self):
		paper = "## Q1. Free? (marks: 0)\n\n- [x] a\n- [ ] b\n"
		with self.assertRaises(ValueError) as ctx:
			parse_question_paper(paper)
		self.assertIn("Q1", str(ctx.exception))


if __name__ == "__main__":
	unittest.main()
