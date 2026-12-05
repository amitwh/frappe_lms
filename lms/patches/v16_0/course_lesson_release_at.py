# Schema marker: Course Lesson gained the `release_at` Datetime column
# (lms/lms/doctype/course_lesson/course_lesson.json), the moment a lesson opens
# for learners. The column itself is created by `bench migrate` syncing the
# DocType file, so this patch only records the change on existing sites; no row
# needs backfilling (a lesson with no release_at opens as soon as it is
# reached, which is what every existing lesson did before the field existed).


def execute():
	"""Intentionally empty; see the module comment above."""
