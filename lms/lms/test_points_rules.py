# Copyright (c) 2026, Frappe and contributors
# For license information, please see license.txt

"""Standalone tests for lms.lms.points.should_award — no frappe site required.

Runs anywhere from the repo root: ``python3 -m unittest lms.lms.test_points_rules -v``.

should_award is pure, but it lives in ``lms.lms.points`` whose module top
level needs ``frappe`` (and ``frappe.utils``) for the awarding half. Under a
bench (or CI) the real ``frappe`` is importable and is what runs. Under bare
``python3`` a minimal stand-in is installed just long enough to import the
module, then removed so it can never leak into another test module's imports
(the same pattern as lms/lms/test_media_magic.py).
"""

import sys
import types
import unittest


def _import_should_award():
	try:
		import frappe  # noqa: F401
	except ImportError:
		frappe = None

	if frappe is not None:
		from lms.lms.points import should_award

		return should_award

	stand_in = types.ModuleType("frappe")
	utils = types.ModuleType("frappe.utils")
	# Only ever called by the awarding half, which this suite never exercises.
	utils.cint = lambda value: int(value or 0)
	stand_in.utils = utils
	sys.modules["frappe"] = stand_in
	sys.modules["frappe.utils"] = utils
	try:
		from lms.lms.points import should_award

		return should_award
	finally:
		del sys.modules["frappe"]
		del sys.modules["frappe.utils"]


should_award = _import_should_award()

MEMBER = "member@example.com"
OTHER_MEMBER = "someone-else@example.com"
EVENT = "lesson_complete"
OTHER_EVENT = "quiz_first_pass"
REF = "PROGRESS-ROW-1"
OTHER_REF = "PROGRESS-ROW-2"


def row(member=MEMBER, event=EVENT, ref_name=REF, name="POINT-EVENT-1"):
	"""The shape frappe.get_all returns for award()'s existing-rows read."""
	return {"name": name, "member": member, "event": event, "ref_name": ref_name}


class TestShouldAward(unittest.TestCase):
	def test_no_rows_at_all_means_award(self):
		self.assertTrue(should_award([], MEMBER, EVENT, REF))

	def test_none_rows_means_award(self):
		self.assertTrue(should_award(None, MEMBER, EVENT, REF))

	def test_the_same_triple_already_awarded_means_no_award(self):
		self.assertFalse(should_award([row()], MEMBER, EVENT, REF))

	def test_same_triple_among_other_rows_means_no_award(self):
		rows = [row(name="POINT-EVENT-A"), row(name="POINT-EVENT-B")]
		self.assertFalse(should_award(rows, MEMBER, EVENT, REF))

	def test_other_ref_name_still_awards(self):
		self.assertTrue(should_award([row()], MEMBER, EVENT, OTHER_REF))

	def test_other_member_still_awards(self):
		self.assertTrue(should_award([row()], OTHER_MEMBER, EVENT, REF))

	def test_other_event_still_awards(self):
		self.assertTrue(should_award([row()], MEMBER, OTHER_EVENT, REF))

	def test_rows_are_decided_on_the_triple_alone(self):
		"""Extra keys on the row (a name, timestamps) never influence the call."""
		busy = {**row(), "points": 10, "awarded_on": "2026-12-03 00:00:00", "owner": "Administrator"}
		self.assertFalse(should_award([busy], MEMBER, EVENT, REF))

	def test_missing_ref_and_empty_ref_are_different_awards(self):
		"""Strict equality: a None ref is not the empty-string ref."""
		self.assertTrue(should_award([row(ref_name=None)], MEMBER, EVENT, ""))


if __name__ == "__main__":
	unittest.main()
