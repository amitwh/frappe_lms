# Schema marker: LMS Enrollment gained the `access_until` Datetime column
# (lms/lms/doctype/lms_enrollment/lms_enrollment.json). The column itself is
# created by `bench migrate` syncing the DocType file, so this patch only
# records the change on existing sites. No data needs backfilling: a NULL
# access_until means lifetime access, which is what every existing enrollment
# had before the field existed.


def execute():
	"""Intentionally empty; see the module comment above."""
