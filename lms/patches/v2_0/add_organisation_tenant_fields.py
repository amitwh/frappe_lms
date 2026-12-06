# Schema marker: the enrolment and certificate rows gained their tenant key.
#
# LMS Enrollment, LMS Batch Enrollment, LMS Certificate and LMS Certificate
# Evaluation gained the `organisation` Link column (their *.json DocType
# files), and the two organisation roles gained their DocPerm grants on the
# courses, batches, enrolments, certificates, live classes and learner records
# they are allowed to reach.
#
# The columns and the DocPerm rows themselves are created by `bench migrate`
# syncing the DocType files, so this patch only records the change on existing
# sites. No data needs backfilling: the controller sets `organisation` from the
# batch or the course on every save, so a NULL organisation on an existing row
# means "ConcreteInfo's own", which is what every one of them was before the
# field existed.


def execute():
	"""Intentionally empty; see the module comment above."""
