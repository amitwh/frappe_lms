# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

"""Bench commands this app adds to the site group."""

import click
import frappe
from frappe.commands import pass_context

from lms.lms.training_programs import list_programme_files, seed_programmes


@click.command("seed-training-programmes")
@click.option("--unpublished", is_flag=True, help="Create the courses as drafts.")
@click.option("--only", help="Seed only the programme files whose name starts with this.")
@pass_context
def seed_training_programmes(context, unpublished=False, only=None):
	"""Create or refresh ConcreteInfo's training programme courses.

	Reads the programme sources under lms/lms/training/ and writes the courses,
	chapters, lessons and quizzes. Safe to re-run: an existing course, chapter
	or lesson is refreshed in place rather than duplicated.
	"""
	files = None
	if only:
		files = [name for name in list_programme_files() if name.startswith(only.lower())]
		if not files:
			raise click.UsageError(f"No programme file starts with {only!r}.")

	if not context.sites:
		raise frappe.exceptions.SiteNotSpecifiedError

	for site in context.sites:
		click.secho(f"Seeding the training programmes on {site}", fg="green")
		frappe.init(site)
		frappe.connect()
		frappe.set_user("Administrator")
		try:
			summary = seed_programmes(programme_files=files, publish=not unpublished)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.destroy()
			raise
		for code, row in summary["programmes"].items():
			click.secho(
				f"  {code}: {row['title']} — {row['chapters']} chapters, {row['lessons']} lessons",
				fg="green",
			)
		click.secho(
			f"  {summary['orphan_questions_removed']} orphaned questions removed",
			fg="green",
		)
		frappe.destroy()


commands = [seed_training_programmes]
