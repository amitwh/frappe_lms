# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

"""The seeder has to converge on the source.

A programme is a Markdown file in the repo, not a row someone typed into a
site. When the file changes - a chapter dropped, a lesson renamed - the site
has to follow it, or the catalogue keeps serving content the source no
longer says it has, and the counts on the course card stop meaning anything.
"""

import frappe
from frappe.tests import UnitTestCase

from lms.lms.training_programs import (
	_default_instructor,
	_ensure_category,
	_prune_orphan_questions,
	_questions_in_use,
	_seed_programme,
)


class TestTrainingProgrammes(UnitTestCase):
	"""The pruning the seeder does when a programme is rewritten."""

	def _programme(self, title, chapters):
		return {
			"programme": "TRN-TEST",
			"title": title,
			"hours": "2",
			"domain": "Test",
			"tags": "[]",
			"short_introduction": "A programme used by the seeder's tests.",
			"description": "A programme used by the seeder's tests.",
			"chapters": chapters,
		}

	def _chapter(self, title, lessons):
		return {
			"title": title,
			"lessons": [{"title": name, "body": f"The body of {name}."} for name in lessons],
		}

	def _seed(self, title, chapters):
		course = _seed_programme(
			self._programme(title, chapters),
			publish=False,
			instructor=_default_instructor(),
			category=_ensure_category(),
		)
		return course

	def test_a_chapter_the_source_dropped_is_removed(self):
		"""A course ends up with the chapters the source has, and no others."""
		title = "Pruning Test Chapter"
		course = self._seed(
			title,
			[
				self._chapter("Kept Chapter", ["Kept Lesson"]),
				self._chapter("Dropped Chapter", ["Lesson In The Dropped Chapter"]),
			],
		)

		kept = frappe.db.exists("Course Chapter", {"course": course, "title": "Kept Chapter"})
		dropped = frappe.db.exists("Course Chapter", {"course": course, "title": "Dropped Chapter"})
		self.assertTrue(kept)
		self.assertTrue(dropped)

		self._seed(title, [self._chapter("Kept Chapter", ["Kept Lesson"])])

		self.assertFalse(
			frappe.db.exists("Course Chapter", {"course": course, "title": "Dropped Chapter"}),
			"the chapter the source dropped is still in the course",
		)
		self.assertTrue(frappe.db.exists("Course Chapter", {"course": course, "title": "Kept Chapter"}))

	def test_a_lesson_the_source_dropped_is_removed(self):
		"""And with the lesson goes the outline row that pointed at it."""
		title = "Pruning Test Lesson"
		course = self._seed(
			title,
			[self._chapter("The Chapter", ["Kept Lesson", "Dropped Lesson"])],
		)
		chapter = frappe.db.get_value("Course Chapter", {"course": course, "title": "The Chapter"})
		dropped = frappe.db.get_value("Course Lesson", {"chapter": chapter, "title": "Dropped Lesson"})
		self.assertTrue(dropped)

		self._seed(title, [self._chapter("The Chapter", ["Kept Lesson"])])

		self.assertFalse(
			frappe.db.exists("Course Lesson", dropped),
			"the lesson the source dropped is still in the chapter",
		)
		self.assertFalse(
			frappe.db.exists("Lesson Reference", {"parent": chapter, "lesson": dropped}),
			"the outline still points at the dropped lesson",
		)

	def test_the_outline_is_renumbered_after_a_lesson_is_dropped(self):
		"""The lessons that are left are numbered from one, with no gap."""
		title = "Pruning Test Index"
		course = self._seed(
			title,
			[self._chapter("The Chapter", ["First Lesson", "Second Lesson", "Third Lesson"])],
		)
		chapter = frappe.db.get_value("Course Chapter", {"course": course, "title": "The Chapter"})

		self._seed(title, [self._chapter("The Chapter", ["First Lesson", "Third Lesson"])])

		rows = frappe.get_all(
			"Lesson Reference",
			filters={"parent": chapter, "parenttype": "Course Chapter"},
			fields=["lesson", "idx"],
			order_by="idx asc",
		)
		self.assertEqual([row.idx for row in rows], [1, 2])

	def test_a_question_no_quiz_holds_is_removed(self):
		"""The sweep takes out the questions a re-seed left behind."""
		question = frappe.new_doc("LMS Question")
		question.update({"question": "<p>An orphaned question.</p>", "type": "Choices"})
		question.save()

		removed = _prune_orphan_questions()

		self.assertGreaterEqual(removed, 1)
		self.assertFalse(
			frappe.db.exists("LMS Question", question.name),
			"the orphaned question is still on the site",
		)

	def test_a_question_a_learner_answered_is_kept(self):
		"""A result points at its question, so the question stays."""
		question = frappe.new_doc("LMS Question")
		question.update({"question": "<p>A question somebody answered.</p>", "type": "Choices"})
		question.save()

		course = frappe.new_doc("LMS Course")
		course.update(
			{
				"title": "Pruning Test Course",
				"short_introduction": "A course used by the seeder's tests.",
				"category": _ensure_category(),
			}
		)
		course.append("instructors", {"instructor": _default_instructor()})
		course.insert(ignore_permissions=True)

		quiz = frappe.new_doc("LMS Quiz")
		quiz.update(
			{
				"title": "Pruning Test Quiz",
				"course": course.name,
				"passing_percentage": 0,
				"total_marks": 1,
			}
		)
		quiz.append("questions", {"question": question.name, "marks": 1})
		quiz.insert(ignore_permissions=True)

		submission = frappe.new_doc("LMS Quiz Submission")
		submission.update(
			{
				"quiz": quiz.name,
				"member": _default_instructor(),
				"course": course.name,
				"score": 1,
				"score_out_of": 1,
				"percentage": 100,
				"passing_percentage": 0,
			}
		)
		submission.append(
			"result",
			{
				"question": question.question,
				"question_name": question.name,
				"question_type": "Choices",
				"is_correct": 1,
				"marks": 1,
				"marks_out_of": 1,
			},
		)
		submission.insert(ignore_permissions=True)

		self.assertIn(question.name, _questions_in_use())
		_prune_orphan_questions()
		self.assertTrue(
			frappe.db.exists("LMS Question", question.name),
			"the sweep took a question a learner's result points at",
		)
