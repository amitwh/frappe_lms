import json

from frappe.tests import UnitTestCase

from lms.lms.lesson_assessments import extract_lesson_assessments


class TestProtectedVideoQuizzes(UnitTestCase):
	"""A quiz timed inside a protected video counts like one in an uploaded video."""

	def _content(self, block_type):
		data = {"asset": "MA-1", "quizzes": [{"time": 30, "quiz": "slump-test"}, {"time": 40}]}
		return json.dumps({"blocks": [{"type": block_type, "data": data}]})

	def test_quizzes_of_both_video_blocks_are_placed(self):
		for block_type in ("upload", "protected_video"):
			self.assertEqual(
				extract_lesson_assessments(None, self._content(block_type)),
				[{"assessment_type": "LMS Quiz", "assessment_name": "slump-test"}],
				block_type,
			)

	def test_another_block_with_a_quizzes_key_is_not_read(self):
		self.assertEqual(extract_lesson_assessments(None, self._content("callout")), [])
