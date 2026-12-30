# Copyright (c) 2026, Frappe and Contributors
# For license information, please see license.txt

"""Shared access-control helpers for LMS lesson media.

Centralizes the cross-doctype permission logic that the Course Lesson controller,
the serve_resource endpoint, the SCORM renderer, and the File has_permission hook
all rely on, mirroring the dedicated permissions module pattern used by frappe
core (frappe/permissions.py), CRM (crm.permissions.*), and Raven (raven.permissions).
"""

from datetime import datetime

import frappe
from frappe import _
from frappe.permissions import get_role_permissions
from frappe.query_builder import Bracket
from frappe.utils import get_datetime, getdate, now_datetime
from pypika import Case
from pypika import functions as fn
from pypika.terms import LiteralValue

from lms.lms.people import EDITOR, GRADER, LIVE_CLASS_CONDUCTOR, can_own, has_role, is_grader
from lms.lms.utils import (
	get_membership,
	guest_access_allowed,
	has_moderator_role,
	moderators_among,
	views_as_author,
)

# File fields that hold instructor-only lesson media (never served to students).
INSTRUCTOR_FIELDS = {"instructor_content", "instructor_notes"}

# The ptypes the LMS Course read rule answers. Every other ptype is authoring: write,
# delete and create, and also share, report, export and email, each of which either
# moves authority or hands out a whole row.
COURSE_READ_PTYPES = ("read", "select", "print")

# Rows that belong to one learner and to the authors of one course. The value is the
# field naming the learner. LMS Course Review has no member field; its controller keys
# enrollment and uniqueness on `owner`, so the rule does too.
COURSE_RECORD_MEMBER_FIELDS = {
	"LMS Course Progress": "member",
	"LMS Video Watch Duration": "member",
	"LMS Course Review": "owner",
	"LMS Enrollment": "member",
}


LEARNING_ADMIN_ROLES = ("System Manager", "Moderator")


def is_learning_admin(user: str | None = None) -> bool:
	"""Whether the user runs Learning: builds skills, reads readiness, changes AI setup."""
	return bool(set(LEARNING_ADMIN_ROLES) & set(frappe.get_roles(user or frappe.session.user)))


def require_learning_admin(user: str | None = None) -> None:
	if not is_learning_admin(user):
		frappe.throw(_("Only Learning admins can do this."), frappe.PermissionError)


def can_author_course(course: str, *, user: str | None = None) -> bool:
	"""Who edits a course: a site administrator, a Moderator, its owner or an Editor
	(mirrored into Course Instructor)."""
	user = user or frappe.session.user
	return owns("LMS Course", course, user=user) or _is_course_editor(course, user)


def can_access_course(course: str, *, user: str | None = None) -> bool:
	"""Who may read a course: it is published, they are enrolled, or they author it."""
	if not isinstance(course, str) or not course:
		return False

	published = frappe.db.get_value("LMS Course", course, "published")
	if published is None:
		# A course that is not there is not readable, rather than not decided.
		return False
	if published:
		return True
	if can_author_course(course, user=user):
		return True
	# The course belongs to an organisation the caller is part of, so they read it
	# whether or not it is published.
	if organisation_of_course(course) in user_organisations(user):
		return True
	membership = get_membership(course, user or frappe.session.user)
	# get_membership projects fixed fields and carries no access_until, so judge
	# by the row's name and let enrollment_is_current read the window itself.
	return bool(membership and enrollment_is_current(membership.name))


def course_has_permission(doc, ptype="read", user=None) -> bool:
	"""Single-document counterpart of :func:`course_query_conditions`."""
	user = user or frappe.session.user

	if doc.is_new():
		# frappe checks "create" at model/document.py:731, before set_new_name() at
		# :735 -- there is no name and no Course Instructor row yet (that is written
		# later, in validate()). Creation stays governed by the DocPerm grant.
		return True

	if ptype in COURSE_READ_PTYPES:
		return can_access_course(doc.name, user=user)

	if ptype == "delete":
		return owns("LMS Course", doc.name, user=user)

	if can_author_course(doc.name, user=user):
		return True

	frappe.logger("lms.security").warning(
		"Course authoring denied: user=%s course=%s ptype=%s", user, doc.name, ptype
	)
	return False


def course_query_conditions(user=None) -> str:
	"""List-read counterpart of :func:`course_has_permission`'s read branch, as SQL.
	A member of an organisation also sees the courses that organisation owns."""
	user = user or frappe.session.user
	base = _course_read_condition(user)
	if base is None:
		# A site administrator and a Moderator see everything, exactly as before.
		return ""
	organisation = _organisation_course_condition(user)
	if organisation is None:
		return render_condition(base)
	return render_condition(Bracket(base | organisation))


def _course_read_condition(user=None):
	user = user or frappe.session.user
	if is_site_administrator(user) or "Moderator" in frappe.get_roles(user):
		return None

	course = frappe.qb.DocType("LMS Course")
	instructor = frappe.qb.DocType("Course Instructor")
	enrollment = frappe.qb.DocType("LMS Enrollment")
	member = LiteralValue(frappe.db.escape(user))
	taught = (
		frappe.qb.from_(instructor)
		.select(instructor.parent)
		.where((instructor.instructor == member) & (instructor.parenttype == "LMS Course"))
	)
	enrolled = frappe.qb.from_(enrollment).select(enrollment.course).where(enrollment.member == member)
	return Bracket(
		(course.published == 1)
		| (course.owner == member)
		| course.name.isin(taught)
		| course.name.isin(enrolled)
	)


def render_condition(condition) -> str:
	return condition.get_sql(with_namespace=True, quote_char="`" if frappe.db.db_type == "mariadb" else '"')


def chapter_has_permission(doc, ptype="read", user=None) -> bool:
	"""Single-document counterpart of :func:`chapter_query_conditions`: the
	``LMS Course`` rule applied to ``doc.course``. Author is checked first so a
	Moderator keeps access to a chapter whose course is gone."""
	course = doc.get("course")
	if not course:
		# A new row defers to validate()'s mandatory check; a saved one is denied
		# unless the list layer doesn't narrow this user either.
		return doc.is_new() or not chapter_query_conditions(user)

	# Authorise against the stored course too, or a submitted `course` moves the row.
	stored = None if doc.is_new() else frappe.db.get_value("Course Chapter", doc.name, "course")
	courses = (course, stored) if stored and stored != course else (course,)
	if all(can_author_course(c, user=user) for c in courses):
		return True

	if ptype in COURSE_READ_PTYPES:
		return can_access_course(stored or course, user=user)

	frappe.logger("lms.security").warning(
		"Chapter authoring denied: user=%s chapter=%s course=%s ptype=%s",
		user or frappe.session.user,
		doc.name,
		course,
		ptype,
	)
	return False


def chapter_query_conditions(user=None) -> str:
	"""List-read counterpart of :func:`chapter_has_permission`'s read branch, as SQL.
	A chapter whose course row is gone matches nothing."""
	condition = _course_read_condition(user)
	if not condition:
		return ""

	chapter = frappe.qb.DocType("Course Chapter")
	course = frappe.qb.DocType("LMS Course")
	readable = frappe.qb.from_(course).select(course.name).where(condition)
	return render_condition(chapter.course.isin(readable))


def can_author_batch(batch: str | None, *, user: str | None = None) -> bool:
	"""Batch staff: its owner or anyone in its People. Reaches staff views, not edits."""
	return (
		owns("LMS Batch", batch, user=user)
		or certifies("LMS Batch", batch, user=user)
		or conducts_live_classes(batch, user=user)
	)


def can_instruct_batch(batch: str | None, *, user: str | None = None) -> bool:
	"""Who edits the batch: its owner or an Editor (mirrored into Course Instructor)."""
	user = user or frappe.session.user
	return owns("LMS Batch", batch, user=user) or _batch_tags(batch, "Course Instructor", "instructor", user)


def conducts_live_classes(batch: str | None, *, user: str | None = None) -> bool:
	"""A Live class conductor of the stored batch."""
	user = user or frappe.session.user
	return _exists_batch(batch) and has_role("LMS Batch", batch, LIVE_CLASS_CONDUCTOR, user)


def can_run_live_classes(batch: str | None, *, user: str | None = None) -> bool:
	"""Who schedules and changes the batch's live classes: its editors and conductors."""
	return can_instruct_batch(batch, user=user) or conducts_live_classes(batch, user=user)


def certifies(doctype: str, name: str | None, *, user: str | None = None) -> bool:
	"""Who issues the course's or batch's certificates: a Moderator, an Editor or a
	Grader. Not its owner as such, nor a live class conductor."""
	user = user or frappe.session.user
	if is_site_administrator(user) or has_moderator_role(user):
		return True
	if doctype == "LMS Course":
		return _is_course_editor(name, user) or is_grader(user, name)
	return _exists_batch(name) and (has_role(doctype, name, EDITOR, user) or is_grader(user, None, name))


def owns(doctype: str, name: str | None, *, user: str | None = None) -> bool:
	"""Its owner, a Moderator or a site administrator: who deletes a course or batch
	and hands it to someone else."""
	user = user or frappe.session.user
	if is_site_administrator(user) or has_moderator_role(user):
		return True
	return is_record_owner(doctype, name, user=user)


def is_record_owner(doctype: str, name: str | None, *, user: str | None = None) -> bool:
	"""The document's owner, while they keep the site role owning needs."""
	user = user or frappe.session.user
	return (
		isinstance(name, str)
		and bool(name)
		and frappe.db.get_value(doctype, name, "owner") == user
		and can_own(doctype, user)
	)


def _exists_batch(batch) -> bool:
	return isinstance(batch, str) and bool(batch) and bool(frappe.db.exists("LMS Batch", batch))


def evaluator_role_reads_batch(batch: str | None, *, user: str | None = None) -> bool:
	"""The Batch Evaluator role alone reaches a published batch's staff views; an
	unpublished one needs a tag (:func:`can_author_batch`)."""
	user = user or frappe.session.user
	if "Batch Evaluator" not in frappe.get_roles(user):
		return False
	return bool(frappe.db.get_value("LMS Batch", batch, "published"))


def can_read_all_live_class_attendance(user: str | None = None) -> bool:
	"""Site administrators, Moderators and Batch Evaluators read every class's attendance."""
	user = user or frappe.session.user
	roles = frappe.get_roles(user)
	return is_site_administrator(user) or "Moderator" in roles or "Batch Evaluator" in roles


def _is_course_editor(course: str | None, user: str) -> bool:
	"""An Editor of the course, mirrored into Course Instructor."""
	return isinstance(course, str) and bool(
		frappe.db.exists(
			"Course Instructor", {"parent": course, "parenttype": "LMS Course", "instructor": user}
		)
	)


def _batch_tags(batch: str | None, child_doctype: str, field: str, user: str) -> bool:
	# A deleted batch leaves its Course Instructor rows behind.
	if not _exists_batch(batch):
		return False
	return bool(frappe.db.exists(child_doctype, {"parent": batch, "parenttype": "LMS Batch", field: user}))


def authored_batch_condition(field, user: str):
	"""qb condition: `field` names a batch `user` owns, is a tagged instructor of, holds a
	Grader or Live class conductor role in the People of, or belongs to one of `user`'s
	organisations. IN subqueries rather than a UNION, which MariaDB rejects inside IN."""
	batch = frappe.qb.DocType("LMS Batch")
	owned = (
		frappe.qb.from_(batch).select(batch.name).where(batch.owner == LiteralValue(frappe.db.escape(user)))
	)
	condition = (
		field.isin(_taught("LMS Batch", user))
		| field.isin(_role_parents("LMS Batch", GRADER, user))
		| field.isin(_role_parents("LMS Batch", LIVE_CLASS_CONDUCTOR, user))
		| field.isin(owned)
	)
	organisation = organisation_batch_condition(field, user)
	if organisation is not None:
		condition = condition | organisation
	return condition


# The LMS Batch / LMS Live Class field that names each kind of conferencing account.
CONFERENCING_ACCOUNT_FIELDS = {
	"LMS Zoom Settings": "zoom_account",
	"LMS Google Meet Settings": "google_meet_account",
}


def can_use_conferencing_account(
	doctype: str, account: str | None, batch: str | None = None, *, user: str | None = None
) -> bool:
	"""An account the user can read, their own, or the one stored on a batch they
	are an instructor of. False for a missing account too, so callers can refuse
	both with one message and not reveal which accounts exist."""
	user = user or frappe.session.user
	if not isinstance(account, str) or not account or not frappe.db.exists(doctype, account):
		return False
	if frappe.has_permission(doctype, "read", account, user=user):
		return True
	if frappe.db.get_value(doctype, account, "member") == user:
		return True
	if not isinstance(batch, str) or not batch:
		return False

	field = CONFERENCING_ACCOUNT_FIELDS[doctype]
	return frappe.db.get_value("LMS Batch", batch, field) == account and can_run_live_classes(
		batch, user=user
	)


def course_record_has_permission(doc, ptype="read", user=None) -> bool:
	"""Single-document counterpart of :func:`course_record_query_conditions`: a
	course progress, watch duration or review row belongs to its learner and to
	the authors of its course."""
	user = user or frappe.session.user
	if _course_read_condition(user) is None:
		# Administrator or Moderator: the query side does not narrow them either.
		return True

	member_field = COURSE_RECORD_MEMBER_FIELDS.get(doc.doctype)
	# A saved row is judged by its STORED values, or relabelling `member`/`course`
	# in the same request would move it into the caller's reach.
	stored = (
		None
		if doc.is_new()
		else frappe.db.get_value(doc.doctype, doc.name, [member_field or "name", "course"], as_dict=True)
	)
	source = stored or doc
	if member_field and source.get(member_field) == user and doc.get(member_field) == user:
		# The learner's own row. DocPerm still decides whether they may write it.
		return True

	if (
		member_field
		and can_view_learner(source.get(member_field), user=user)
		and doc.get(member_field) == source.get(member_field)
	):
		# A learner of one of the caller's organisations: their progress, their
		# watch durations and their reviews are the caller's to observe.
		return True

	course = source.get("course") if stored else _course_of_new_record(doc)
	if not course and doc.is_new():
		# Let _validate_mandatory refuse it with a friendlier message.
		return True

	moved_to = doc.get("course") if stored and doc.get("course") != course else None
	if course and all(can_author_course(c, user=user) for c in (course, moved_to) if c):
		return True

	frappe.logger("lms.security").warning(
		"Course record denied: user=%s doctype=%s name=%s course=%s ptype=%s",
		user,
		doc.doctype,
		doc.name,
		course,
		ptype,
	)
	return False


def _course_of_new_record(doc) -> str | None:
	if course := doc.get("course"):
		return course
	if lesson := doc.get("lesson"):
		return frappe.db.get_value("Course Lesson", lesson, "course")
	return None


def course_record_query_conditions(user=None, doctype=None) -> str:
	"""List-read counterpart of :func:`course_record_has_permission`, as SQL."""
	member_field = COURSE_RECORD_MEMBER_FIELDS.get(doctype)
	if not member_field:
		# "" is the list engine's spelling of "no restriction", so a doctype this
		# function does not gate has to refuse explicitly rather than by accident.
		return "1 = 0"

	user = user or frappe.session.user
	if _course_read_condition(user) is None:
		return ""

	record = frappe.qb.DocType(doctype)
	instructor = frappe.qb.DocType("Course Instructor")
	member = LiteralValue(frappe.db.escape(user))
	taught = (
		frappe.qb.from_(instructor)
		.select(instructor.parent)
		.where((instructor.instructor == member) & (instructor.parenttype == "LMS Course"))
	)
	condition = Bracket((getattr(record, member_field) == member) | record.course.isin(taught))
	learners = organisation_learners(user)
	if learners:
		# The records of the learners of the caller's organisations: theirs to observe.
		condition = condition | getattr(record, member_field).isin(learners)
	return render_condition(condition)


def enrollment_has_permission(doc, ptype="read", user=None) -> bool:
	"""An enrolment belongs to its learner, to the authors of its course, and to
	the tagged instructors of the batch it came from: adding a learner to a batch
	enrols them in its courses as whoever added them."""
	user = user or frappe.session.user
	# A saved row is judged by its stored batch: enrollment_from_batch cannot change
	# after insert (validate_identity_unchanged).
	batch = (
		doc.get("enrollment_from_batch")
		if doc.is_new()
		else frappe.db.get_value(doc.doctype, doc.name, "enrollment_from_batch")
	)
	if batch and doc.get("enrollment_from_batch") == batch and can_author_batch(batch, user=user):
		return True
	if ptype in ("create", "write", "delete") and can_manage_learner_enrollment(doc, user=user):
		return True
	return course_record_has_permission(doc, ptype, user)


def enrollment_query_conditions(user=None, doctype=None) -> str:
	"""List-read counterpart of :func:`enrollment_has_permission`, as SQL."""
	user = user or frappe.session.user
	course_scope = course_record_query_conditions(user, "LMS Enrollment")
	if not course_scope:
		return ""
	enrollment = frappe.qb.DocType("LMS Enrollment")
	batch_scope = render_condition(Bracket(authored_batch_condition(enrollment.enrollment_from_batch, user)))
	return f"({course_scope} or {batch_scope})"


def lesson_note_has_permission(doc, ptype="read", user=None) -> bool:
	"""A lesson note is private to the learner who wrote it. Moderators and site
	administrators keep access; the instructors of the course do not."""
	user = user or frappe.session.user
	if _course_read_condition(user) is None:
		return True
	# Judged by the STORED member too, or relabelling it would hand a note over.
	stored = None if doc.is_new() else frappe.db.get_value(doc.doctype, doc.name, "member")
	return doc.get("member") == user and (doc.is_new() or stored == user)


def lesson_note_query_conditions(user=None, doctype=None) -> str:
	"""List-read counterpart of :func:`lesson_note_has_permission`, as SQL."""
	user = user or frappe.session.user
	if _course_read_condition(user) is None:
		return ""
	note = frappe.qb.DocType("LMS Lesson Note")
	return render_condition(note.member == LiteralValue(frappe.db.escape(user)))


# --- Lesson Q&A --------------------------------------------------------------
#
# A question and its answers belong to one lesson. The course that decides who may
# reach them is resolved through the lesson's chapter (resolve_lesson_course), never
# read from the question's `course` column, which is a copy-on-save mirror.


def can_moderate_lesson_qa(lesson: str | None, *, user: str | None = None) -> bool:
	"""Who may accept answers and manage a lesson's Q&A: an instructor of its course,
	a Moderator or a site administrator."""
	if not isinstance(lesson, str) or not lesson:
		return False
	user = user or frappe.session.user
	if is_site_administrator(user) or has_moderator_role(user):
		return True
	return can_author_course(resolve_lesson_course(lesson), user=user)


def can_access_lesson_qa(lesson: str | None, *, user: str | None = None) -> bool:
	"""Who may read a lesson's Q&A and post to it: its moderators, and learners enrolled
	in its published course who can open the lesson. Narrower than can_access_lesson on
	purpose: previewing a lesson is not joining its community."""
	# Local import: the enrollment gate the media and document pipelines share.
	from lms.lms.api_media import _enrolled_in_published_course

	if not isinstance(lesson, str) or not lesson:
		return False
	user = user or frappe.session.user
	if user == "Guest":
		return False
	if can_moderate_lesson_qa(lesson, user=user):
		return True

	course = resolve_lesson_course(lesson)
	if not course or not _enrolled_in_published_course(user, {course}):
		return False

	original_user = frappe.session.user
	try:
		# The sequential lesson gate reads session.user.
		frappe.session.user = user
		return lesson not in get_locked_lessons(course)
	finally:
		frappe.session.user = original_user


def lesson_qa_has_permission(doc, ptype="read", user=None) -> bool:
	"""has_permission for LMS Lesson Question and LMS Lesson Answer. A moderator of the
	lesson passes every ptype; a learner who can open its Q&A may read and create.
	DocPerm still decides which roles hold a ptype at all."""
	user = user or frappe.session.user
	if is_site_administrator(user) or has_moderator_role(user):
		return True

	lesson = _lesson_of_qa_row(doc)
	if can_moderate_lesson_qa(lesson, user=user):
		return True
	# None is get_doc_permissions asking for no ptype in particular; refusing it would
	# empty the permission map of a learner who does hold read.
	if ptype in (None, "create", *COURSE_READ_PTYPES):
		return can_access_lesson_qa(lesson, user=user)
	return False


def _lesson_of_qa_row(doc) -> str | None:
	"""The lesson a question or answer is filed under. A saved row is judged by its
	STORED link, so a save cannot move it into the caller's reach."""
	field = "lesson" if doc.doctype == "LMS Lesson Question" else "question"
	stored = None if doc.is_new() else frappe.db.get_value(doc.doctype, doc.name, field)
	value = stored or doc.get(field)
	if field == "lesson" or not isinstance(value, str) or not value:
		return value
	return frappe.db.get_value("LMS Lesson Question", value, "lesson")


def lesson_question_query_conditions(user=None) -> str:
	"""List-read counterpart of :func:`lesson_qa_has_permission`, as SQL. The sequential
	lesson lock is not a WHERE fragment, so it is applied on single-document reads and
	by the Q&A API only."""
	lessons = _qa_readable_lessons(user)
	if lessons is None:
		return ""
	question = frappe.qb.DocType("LMS Lesson Question")
	return render_condition(question.lesson.isin(lessons))


def lesson_answer_query_conditions(user=None) -> str:
	"""An answer is listed when its question is."""
	lessons = _qa_readable_lessons(user)
	if lessons is None:
		return ""
	question = frappe.qb.DocType("LMS Lesson Question")
	answer = frappe.qb.DocType("LMS Lesson Answer")
	readable = frappe.qb.from_(question).select(question.name).where(question.lesson.isin(lessons))
	return render_condition(answer.question.isin(readable))


def _qa_readable_lessons(user=None):
	"""Subquery of the lessons whose Q&A `user` may list; None means unrestricted."""
	user = user or frappe.session.user
	if is_site_administrator(user) or has_moderator_role(user):
		return None

	lesson = frappe.qb.DocType("Course Lesson")
	chapter = frappe.qb.DocType("Course Chapter")
	course = frappe.qb.DocType("LMS Course")
	enrollment = frappe.qb.DocType("LMS Enrollment")
	now = LiteralValue(frappe.db.escape(str(now_datetime())))
	enrolled = (
		frappe.qb.from_(enrollment)
		.join(course)
		.on(course.name == enrollment.course)
		.select(enrollment.course)
		.where(
			(enrollment.member == LiteralValue(frappe.db.escape(user)))
			& (course.published == 1)
			& Bracket(enrollment.access_until.isnull() | (enrollment.access_until > now))
		)
	)
	return (
		frappe.qb.from_(lesson)
		.join(chapter)
		.on(chapter.name == lesson.chapter)
		.select(lesson.name)
		.where(chapter.course.isin(_taught("LMS Course", user)) | chapter.course.isin(enrolled))
	)


def _unrestricted_coupon_access(user: str) -> bool:
	return is_site_administrator(user) or "Moderator" in frappe.get_roles(user)


def coupon_has_permission(doc, ptype="read", user=None) -> bool:
	"""A coupon belongs to whoever authors every course/batch its items name."""
	user = user or frappe.session.user
	if _unrestricted_coupon_access(user):
		return True

	incoming = doc.get("applicable_items") or []
	if doc.is_new():
		# reference_name is reqd; a half-filled row defers to _validate_mandatory.
		incoming = [item for item in incoming if item.get("reference_name")]

	targets = {(item.get("reference_doctype"), item.get("reference_name")) for item in incoming}
	targets |= _stored_coupon_targets(doc)
	if not targets:
		# A saved coupon naming nothing is unresolvable; a new one defers to validate().
		return doc.is_new()

	denied = targets - _authored_coupon_targets(targets, user)
	if denied:
		frappe.logger("lms.security").warning(
			"Coupon denied: user=%s coupon=%s targets=%s ptype=%s", user, doc.name, list(denied), ptype
		)
		return False

	return True


def _stored_coupon_targets(doc) -> set:
	"""The coupon's rows as the database holds them, not the caller's in-memory ones --
	or a write could repoint someone else's coupon at the caller's own course."""
	if doc.is_new():
		return set()

	rows = frappe.get_all(
		"LMS Coupon Item",
		filters={"parent": doc.name, "parenttype": "LMS Coupon"},
		fields=["reference_doctype", "reference_name"],
	)
	return {(row.reference_doctype, row.reference_name) for row in rows}


COUPON_TARGET_DOCTYPES = ("LMS Course", "LMS Batch")


def _taught(doctype: str, user: str):
	"""Names of existing `doctype` rows `user` instructs. Joining the parent drops
	Course Instructor rows a deleted course/batch left behind."""
	instructor = frappe.qb.DocType("Course Instructor")
	parent = frappe.qb.DocType(doctype)
	return (
		frappe.qb.from_(instructor)
		.join(parent)
		.on(parent.name == instructor.parent)
		.select(instructor.parent)
		.where(
			(instructor.instructor == LiteralValue(frappe.db.escape(user)))
			& (instructor.parenttype == doctype)
		)
	)


def _authored_coupon_targets(targets: set, user: str) -> set:
	authored = set()
	for doctype in COUPON_TARGET_DOCTYPES:
		names = [name for target_doctype, name in targets if target_doctype == doctype and name]
		if names:
			instructor = frappe.qb.DocType("Course Instructor")
			rows = _taught(doctype, user).where(instructor.parent.isin(names)).run(pluck=True)
			authored.update((doctype, name) for name in rows)
	return authored


def coupon_query_conditions(user=None) -> str:
	"""List-read counterpart of :func:`coupon_has_permission`, as SQL. A coupon with
	no items forms no group and is not listed -- the same fail-closed answer as above."""
	user = user or frappe.session.user
	if _unrestricted_coupon_access(user):
		return ""

	item = frappe.qb.DocType("LMS Coupon Item")
	is_authored = (
		Case()
		.when(
			(item.reference_doctype == "LMS Course") & item.reference_name.isin(_taught("LMS Course", user)),
			1,
		)
		.when(
			(item.reference_doctype == "LMS Batch") & item.reference_name.isin(_taught("LMS Batch", user)), 1
		)
		.else_(0)
	)
	authored_coupons = (
		frappe.qb.from_(item)
		.where(item.parenttype == "LMS Coupon")
		.groupby(item.parent)
		.having(fn.Count(item.name) == fn.Sum(is_authored))
		.select(item.parent)
	)
	coupon = frappe.qb.DocType("LMS Coupon")
	return render_condition(coupon.name.isin(authored_coupons))


def enrollment_is_current(enrollment: str | dict, now: datetime | None = None) -> bool:
	"""Whether an LMS Enrollment row still opens the course it records.

	An ``access_until`` that is NULL or absent means lifetime access. Once ``now``
	reaches ``access_until`` the window is closed and the member reads as not
	enrolled at every gate that consults this function, while their progress rows
	and certificate links stay untouched. A window that cannot be parsed closes
	the enrollment too (fail closed). A dict must carry its own ``access_until``
	(as the enrollment rows fetched in this module do); a name is resolved
	against the database. ``now`` is injectable so tests can sit exactly on the
	boundary; it defaults to ``frappe.utils.now_datetime()`` (system timezone,
	naive, matching how Datetime fields are stored).
	"""
	if isinstance(enrollment, str):
		if not enrollment:
			return False
		enrollment = frappe.db.get_value("LMS Enrollment", enrollment, "access_until", as_dict=True) or {}
	if not enrollment:
		return False

	access_until = enrollment.get("access_until")
	if not access_until:
		return True

	try:
		parsed = get_datetime(access_until)
	except ValueError:
		parsed = None
	if parsed is None:
		frappe.logger("lms.security").warning(
			"Unparseable access_until on LMS Enrollment %s; treating as expired", enrollment.get("name")
		)
		return False
	return (now or now_datetime()) < parsed


def resolve_lesson_access(lesson: str, *, user: str | None = None) -> tuple[bool, bool]:
	"""Return ``(is_instructor, can_access)`` for a lesson, computed in a single pass.

	- ``is_instructor``: can author the lesson's course → all media, incl. instructor files.
	- ``can_access``: ``is_instructor`` OR enrolled member OR (published course AND
	  include_in_preview AND guest access allowed), as long as the lesson's release
	  time has arrived.

	Callers needing only one flag should use :func:`can_access_lesson`; this exists so a
	caller needing both (e.g. get_lesson, which decides instructor-field visibility on top
	of the access gate) resolves the instructor check once instead of twice.
	"""
	if not isinstance(lesson, str) or not lesson:
		return False, False

	lesson_row = frappe.db.get_value(
		"Course Lesson", lesson, ["course", "include_in_preview", "release_at"], as_dict=True
	)
	if not lesson_row:
		return False, False

	original_user = frappe.session.user
	user = user or original_user
	try:
		# views_as_author / get_membership / guest_access_allowed read session.user.
		frappe.session.user = user
		if views_as_author(lesson_row.course):
			return True, True
		membership = get_membership(lesson_row.course, user)
		# By name, not by the projected dict: get_membership carries no access_until.
		if membership and enrollment_is_current(membership.name):
			# The enrollment opens the lesson, so the release schedule holds it back
			# until it opens.
			if _release_holds(lesson_row.release_at, user=user):
				return False, False
			return False, True
		# Preview is for prospective students of a LIVE course. Require the course to be
		# published so draft lessons don't leak via this gate (matches get_course_details,
		# which already hides unpublished courses from non-authors). Instructors/members
		# are handled above, so unpublishing never locks them out.
		if (
			lesson_row.include_in_preview
			and frappe.db.get_value("LMS Course", lesson_row.course, "published")
			and guest_access_allowed()
		):
			if _release_holds(lesson_row.release_at, user=user):
				return False, False
			return False, True
		return False, False
	finally:
		frappe.session.user = original_user


def can_access_lesson(lesson: str, *, instructor_only: bool = False, user: str | None = None) -> bool:
	"""Single source of truth for who may read a lesson's resources.

	- instructors / moderators (can_author_course) → all media (incl. instructor files)
	- instructor_only=True → only the above; enrolled students denied
	- else (student media): enrolled member OR (published course AND include_in_preview
	  AND guest access allowed), as long as the lesson's release time has arrived
	"""
	is_instructor, can_access = resolve_lesson_access(lesson, user=user)
	return is_instructor if instructor_only else can_access


def courses_authored_by(user: str, courses) -> set[str]:
	"""The subset of `courses` that `user` may author (a moderator authors every one).

	can_author_course judges one course; this judges a third party --
	a file's owner -- from the tables, for a whole set in one query."""
	courses = {course for course in courses or [] if course}
	if not courses or not user:
		return set()

	if user == "Administrator" or has_moderator_role(user):
		return courses

	return set(
		frappe.db.get_all(
			"Course Instructor",
			filters={"instructor": user, "parent": ("in", list(courses)), "parenttype": "LMS Course"},
			pluck="parent",
		)
	)


def courses_authored_by_each(users, courses) -> dict[str, set[str]]:
	"""courses_authored_by for several users at once: a fixed two queries, not one per user.

	serve_resource judges one owner per File row sharing a url, so calling the
	single-user helper per owner puts a query in that loop."""
	courses = {course for course in courses or [] if course}
	users = {user for user in users or [] if user}
	if not courses or not users:
		return {}

	# A moderator authors every course; so does Administrator (courses_authored_by).
	authors_everything = moderators_among(users) | (users & {"Administrator"})
	authored = {user: set(courses) for user in authors_everything}

	rest = users - authors_everything
	if not rest:
		return authored

	for row in frappe.db.get_all(
		"Course Instructor",
		filters={
			"instructor": ("in", list(rest)),
			"parent": ("in", list(courses)),
			"parenttype": "LMS Course",
		},
		fields=["instructor", "parent"],
	):
		authored.setdefault(row.instructor, set()).add(row.parent)

	return authored


def resolve_lesson_course(lesson: str) -> str | None:
	"""The course a stored lesson is filed under, resolved through its chapter.

	Never `Course Lesson.course`: it is a read-only `fetch_from: chapter.course` mirror,
	and fetch_from is copy-on-save, so re-pointing a chapter at another course leaves
	every lesson under it naming the course it has already left. The chapter is the
	field that moves, so the chapter is the field to read.

	Returns None when the lesson is gone, has no chapter, or names no existing chapter.
	Anything built on this reads that as "no course", which denies everyone but a
	Moderator. The type guard is not decoration: get_value's second argument is
	`filters`, so a mapping would be matched against the whole table and resolve an
	arbitrary lesson.
	"""
	if not isinstance(lesson, str) or not lesson:
		return None

	chapter = frappe.db.get_value("Course Lesson", lesson, "chapter")
	if not chapter:
		return None
	return frappe.db.get_value("Course Chapter", chapter, "course") or None


def can_access_quiz(quiz: str, *, user: str | None = None) -> bool:
	"""Who may read a quiz's questions and answers, for the two whitelisted endpoints.
	Delegates to can_access_assessment so the endpoint and the has_permission hook
	share one reading; kept as a name since lms_quiz.py and utils.py still call it."""
	return can_access_assessment("LMS Quiz", quiz, user=user)


def enforces_lesson_completion(course: str) -> bool:
	"""Whether the sequential lesson gate applies to the current user on this course.

	Course authors and moderators are exempt (they have no enrollment, so gating would
	park them on the first lesson), unless in student view, and so is anyone who is not
	enrolled — sequencing is meaningless without progress, and their access is already
	decided by include_in_preview.
	"""
	if not isinstance(course, str) or not course:
		return False
	if not frappe.db.get_value("LMS Course", course, "enforce_lesson_completion"):
		return False
	if views_as_author(course):
		return False
	membership = get_membership(course)
	return bool(membership and enrollment_is_current(membership.name))


def _lock_state(course: str) -> tuple[set, list, set]:
	"""``(locked names, every name in course order, completed names)``.

	Two gates land in the one set: the sequential gate (every lesson after the
	first incomplete one) and the release schedule (a lesson whose `release_at`
	has not arrived). They are independent -- a course that never sequences can
	still drip -- and a lesson can be held by either.

	Reads no enrollment pointer: SCORMRenderer runs the lock check on every asset
	request of a package, and only needs the lock set.
	"""
	if not isinstance(course, str) or not course:
		return set(), [], set()

	# Local import: utils imports from permissions at call time, so importing utils at
	# module load would create a cycle (same reason get_lesson imports this lazily).
	from lms.lms.utils import compute_locked_lessons, get_completed_lessons, get_ordered_lesson_rows

	rows = get_ordered_lesson_rows(course)
	release_locked = _release_locked_from_rows(course, rows)
	enforces = enforces_lesson_completion(course)
	if not enforces and not release_locked:
		# Neither gate applies, so there is no order to walk and nothing to report.
		return set(), [], set()

	completed = get_completed_lessons(course, rows) if enforces else set()
	names = [row.name for row in rows]
	locked = set()
	if enforces:
		locked = compute_locked_lessons(names, completed, _preview_names(rows))
	return locked | release_locked, names, completed


def get_lesson_gate(course: str) -> tuple[set, str | None]:
	"""``(locked lesson names, the lesson to resume at)`` for the current user.

	The resume lesson is derived from the same ordered list that produced the lock set:
	the first incomplete lesson that is not locked, which the rules leave open by
	construction. The LMS Enrollment pointer is only a hint and is used only when it is
	itself unlocked — save_progress wrote it under whatever rules applied at the time
	(the setting may have been off, the chapters may have been reordered since), so
	trusting it blindly can redirect a student to a lesson that is locked, which is a
	dead end.

	Both values are empty/None when the gate does not apply to this user.
	"""
	locked, names, completed = _lock_state(course)
	if not names:
		return locked, None

	resume = None
	for name in names:
		if name not in completed and name not in locked:
			resume = name
			break
	# Every lesson is complete, so nothing is locked and the first lesson is as good a
	# landing spot as any. A lesson still waiting for its release time is no landing
	# spot at all, so a released one is preferred.
	if resume is None:
		resume = next((name for name in names if name not in locked), names[0])

	pointer = frappe.db.get_value(
		"LMS Enrollment", {"course": course, "member": frappe.session.user}, "current_lesson"
	)
	if pointer and pointer not in locked:
		resume = pointer

	return locked, resume


def get_locked_lessons(course: str) -> set:
	"""Lesson names the current user may not open yet. Empty when no gate applies."""
	return _lock_state(course)[0]


# --- Lesson release schedule ------------------------------------------------
#
# A lesson with a `release_at` opens for learners at that moment. The rule is
# independent of the sequential gate: a course that never sequences can still
# drip. The course author, a moderator and the site administrator are the people
# who prepare the lesson, so the schedule never holds it back for them.


def _release_is_future(release_at, *, now=None) -> bool:
	"""Whether a release timestamp is still in the future.

	`release_at` is a Datetime column, so it holds a naive datetime in the site's
	timezone (Asia/Kolkata on this estate) -- the same shape `now_datetime()`
	returns, which is why the two are compared directly. A schedule that cannot be
	read as a datetime holds the lesson shut rather than opening it early.
	"""
	if not release_at:
		return False
	try:
		parsed = get_datetime(release_at)
	except (ValueError, TypeError):
		parsed = None
	if parsed is None:
		return True
	return parsed > (now or now_datetime())


def _release_holds(release_at, *, user: str | None = None) -> bool:
	"""Whether the release time still holds a lesson shut for this user.

	The author and a moderator are let in by the access check before this runs;
	what is left to exempt here is the site administrator, who prepares the
	course rather than takes it.
	"""
	if not release_at:
		return False
	if not _release_is_future(release_at):
		return False
	return not is_site_administrator(user)


def is_lesson_released(lesson: str, *, user: str | None = None) -> bool:
	"""Whether the lesson has opened for `user`.

	True when the lesson has no `release_at`, when the moment has arrived, or when
	the user prepares the course it belongs to: its author, a moderator or the
	site administrator.
	"""
	if not isinstance(lesson, str) or not lesson:
		return False
	original_user = frappe.session.user
	user = user or original_user
	try:
		frappe.session.user = user
		row = frappe.db.get_value("Course Lesson", lesson, ["chapter", "release_at"], as_dict=True)
		if not row:
			return False
		if not row.release_at:
			return True
		# The chapter is the field that decides the course (resolve_lesson_course
		# reads it the same way); the lesson's own `course` column is a copy-on-save
		# mirror of it.
		course = frappe.db.get_value("Course Chapter", row.chapter, "course") if row.chapter else None
		if course and can_author_course(course):
			return True
		if is_site_administrator(user):
			return True
		return not _release_is_future(row.release_at)
	finally:
		frappe.session.user = original_user


def release_locked_lessons(course: str, *, rows=None, user: str | None = None) -> set:
	"""The lessons of `course` whose release time has not arrived for this user.

	Independent of the sequential gate: a course that never sequences can still
	drip. A lesson with no `release_at` opens as soon as it is reached, and the
	people who prepare the course (its author, a moderator, the site
	administrator) are never held back.

	`rows` are the course's lesson rows (name and release_at); they are read here
	when the caller does not have them already.
	"""
	if not isinstance(course, str) or not course:
		return set()
	if rows is None:
		# Local import: utils imports from permissions at call time, so importing utils
		# at module load would create a cycle.
		from lms.lms.utils import get_ordered_lesson_rows

		rows = get_ordered_lesson_rows(course)
	return _release_locked_from_rows(course, rows, user=user)


def _release_locked_from_rows(course: str, rows: list, *, user: str | None = None) -> set:
	"""The rows whose release time has not arrived for this user."""
	if not rows:
		return set()
	original_user = frappe.session.user
	user = user or original_user
	try:
		frappe.session.user = user
		if is_site_administrator(user) or can_author_course(course):
			# The people who prepare the lesson open it before it is released.
			return set()
		now = now_datetime()
		return {
			row.name for row in rows if row.get("release_at") and _release_is_future(row.release_at, now=now)
		}
	finally:
		frappe.session.user = original_user


def _preview_names(rows: list) -> set:
	"""The lessons of `rows` that are open to everyone.

	A preview lesson takes no part in the sequential chain: it is never locked by
	it and it never holds back the lessons that follow it.
	"""
	return {row.name for row in rows if row.get("include_in_preview")}


def asset_is_released(asset_name: str, *, user: str, courses) -> bool:
	"""Whether the lessons carrying an asset have opened for this user.

	The media and document pipelines hand out the bytes of an asset to an enrolled
	learner on the strength of the enrollment alone. A lesson that has not been
	released yet must not hand over its bytes, so the enrollment only opens an
	asset whose lesson has opened.

	The check is scoped to the courses the request was authorised through, and
	that scope is load-bearing rather than an optimisation. One asset is often
	carried by lessons in several courses; a learner enrolled in the course
	whose lesson has not opened must not be let in by a sibling course whose
	lesson already has. `courses` is the set the caller actually granted the
	request on, so only the lessons of those courses decide.

	One released lesson is enough within that scope: the asset is the same file
	in every lesson that carries it.
	"""
	if not isinstance(asset_name, str) or not asset_name:
		return False
	courses = set(courses or ())
	if not courses:
		return False
	lessons = frappe.get_all(
		"Course Lesson",
		filters={"course": ["in", list(courses)]},
		or_filters=[
			["content", "like", f'%"{asset_name}"%'],
			["body", "like", f'%"{asset_name}"%'],
		],
		pluck="name",
	)
	for lesson in lessons:
		if is_lesson_released(lesson, user=user):
			return True
	return False


def file_has_permission(doc, ptype="read", user=None):
	"""File has_permission hook: deny-only tightening for instructor-only lesson files.

	For private Files attached to a Course Lesson via instructor_content /
	instructor_notes, deny ALL access (read and authoring) to anyone who cannot
	author the course. For every other File, return True (no opinion) so the
	student/native serving path is unaffected.

	Instructor-only access == can author the course == can_access_lesson with
	instructor_only=True, so delegate to it (the single source of truth) rather
	than re-implementing the course lookup / session swap. This is fail-closed: a
	missing/deleted owning lesson makes can_access_lesson return False, denying the
	orphaned instructor file.
	"""
	user = user or frappe.session.user

	if doc.attached_to_doctype != "Course Lesson":
		return True
	if doc.attached_to_field not in INSTRUCTOR_FIELDS:
		return True

	if can_access_lesson(doc.attached_to_name, instructor_only=True, user=user):
		return True

	frappe.logger("lms.security").warning(
		"Lesson resource access denied: user=%s file=%s field=%s lesson=%s",
		user,
		doc.name,
		doc.attached_to_field,
		doc.attached_to_name,
	)
	return False


# --- Authored content -------------------------------------------------------
#
# LMS Quiz, LMS Programming Exercise, LMS Assignment and LMS Question are one
# shared library that no single course owns, so write narrows to the people named
# in `authors` instead of to a course. Read stays wide: one library, both
# authoring roles, and the student half of the read is a separate rule.

SITE_ADMIN_ROLE = "System Manager"

# `share`, `export` and `report` are deliberately absent: this field records who
# may change the content, not who may pass it on. `create` is here because a child
# row's insert is checked against its PARENT -- has_child_permission ends at
# has_permission(parent, "create", doc=<the parent>) -- so without it any holder of
# the role appends a question, or themselves, to another author's row. `None` is
# absent because get_doc_permissions passes it for "no ptype asked", and refusing
# that returns an empty permission map for a user who genuinely holds read.
NARROWED_PTYPES = ("write", "delete", "create")


def is_site_administrator(user: str | None = None) -> bool:
	"""Whether `user` administers this site rather than authoring one row on it.

	A has_permission hook can only subtract, so a role holding a DocPerm row and
	absent from the predicate is denied silently. This app has locked its site
	administrators out once already -- patches/v2_0/restore_system_manager_perms.py.
	"""
	user = user or frappe.session.user
	return user == "Administrator" or SITE_ADMIN_ROLE in frappe.get_roles(user)


def stored_authors(doctype: str, name: str) -> list[str]:
	"""The `authors` rows as the database holds them, not as a save proposes them.

	Gating on the submitted list would let anyone who can reach the form write
	themselves into the list that decides whether they may write. A row whose
	`author` is empty is dropped: it is still truthy, so it would skip the `owner`
	fallback and lock the creator out of their own row.
	"""
	rows = frappe.get_all(
		"LMS Content Author",
		filters={"parent": name, "parenttype": doctype, "parentfield": "authors"},
		pluck="author",
		order_by="idx asc",
	)
	return [author for author in rows if author]


def is_content_author(doctype: str, name: str, user: str | None = None) -> bool:
	"""Whether `user` is one of the people responsible for this row.

	The fallback to `owner` is what makes shipping no backfill patch safe: every row
	written before the field existed carries an empty `authors`. It is a fallback
	and not an addition -- once somebody is named, the row has been handed over.
	"""
	user = user or frappe.session.user
	authors = stored_authors(doctype, name)
	if authors:
		return user in authors
	return frappe.db.get_value(doctype, name, "owner") == user


def has_authored_content_permission(doc, ptype: str | None = None, user: str | None = None) -> bool:
	"""has_permission for every doctype carrying `authors`, registered in hooks.py.

	A document with no name is a row being created, which is not scoped: insert
	calls check_permission("create") before set_new_name.
	"""
	if ptype not in NARROWED_PTYPES:
		return True
	user = user or frappe.session.user
	if is_site_administrator(user) or has_moderator_role(user):
		return True
	if doc is None or doc.get("__islocal") or not doc.get("name"):
		return True
	return is_content_author(doc.doctype, doc.name, user)


def refuse_moving_child_rows_out_of_content_the_user_cannot_write(doc, method=None):
	"""doc_events `validate` for the authored content family AND for its child tables.

	One rule -- a row whose stored parent is not the one it is being saved under
	answers to the parent it is leaving -- at the two entry points that reach a child
	row, because neither sees the other's traffic. has_child_permission is only ever
	shown the parent named on the row in hand, so a row saved on its own is checked
	against the destination alone; and a child never fires doc_events when its parent
	saves it, while Document.update_child_table db_updates every submitted row by name
	with no ownership check, so the parent has to ask on the row's behalf.
	"""
	if doc.meta.istable:
		refuse_rows_taken_from_a_parent_the_user_cannot_write(
			doc.doctype, [doc.name], doc.parent, doc.parenttype
		)
		return
	for field in doc.meta.get_table_fields():
		submitted = [row.name for row in doc.get(field.fieldname) or [] if not row.is_new()]
		refuse_rows_taken_from_a_parent_the_user_cannot_write(field.options, submitted, doc.name, doc.doctype)


def refuse_rows_taken_from_a_parent_the_user_cannot_write(
	child_doctype: str, row_names: list[str], parent: str, parenttype: str
):
	"""One SELECT per child table, and one permission check per parent being left."""
	named = [name for name in row_names if name]
	if not named:
		return
	stored_rows = frappe.get_all(
		child_doctype, filters={"name": ("in", named)}, fields=["parent", "parenttype"]
	)
	checked = {}
	for stored in stored_rows:
		source = (stored.parenttype, stored.parent)
		if source == (parenttype, parent):
			continue
		if source not in checked:
			checked[source] = can_write_the_stored_parent(*source)
		if checked[source]:
			continue
		frappe.throw(
			_("You do not have permission to move this row out of {0} {1}").format(
				_(stored.parenttype), stored.parent
			),
			frappe.PermissionError,
		)


def can_write_the_stored_parent(parenttype: str, parent: str) -> bool:
	"""A stored parent that no longer exists is not one anybody may write through.

	has_permission resolves a docname with get_lazy_doc, which throws
	DoesNotExistError for a deleted parent -- so without this the caller gets a 404
	naming somebody else's docname instead of the refusal.
	"""
	if not (parenttype and parent):
		return False
	if not frappe.db.exists(parenttype, parent):
		return False
	return frappe.has_permission(parenttype, "write", doc=parent)


# Doctypes an assessment placement can name; anything else is refused outright.
ASSESSMENT_DOCTYPES = ("LMS Quiz", "LMS Assignment", "LMS Programming Exercise")

# Doctypes carrying a pre-placement-table course stamp. LMS Programming Exercise
# has no course field at all.
LEGACY_STAMP_DOCTYPES = ("LMS Quiz", "LMS Assignment")

# The empty-set spelling of "no assessment is administrable", for a subquery with
# no table to select from.
NO_ASSESSMENT_NAMES = "select null from dual where 1 = 0"


def can_access_assessment(doctype: str, name: str, *, user: str | None = None) -> bool:
	"""Who may read an assessment: its author, a course that places it, or a batch
	that runs it. Enrolled members are further gated by the sequential lesson lock,
	which :func:`_assessment_query_conditions` cannot express."""
	return _assessment_answer(doctype, name, user, include_members=True)


def can_administer_assessment(doctype: str, name: str, *, user: str | None = None) -> bool:
	"""``can_access_assessment`` without the enrolled-member branches: who may use it
	as staff, such as attaching it to a batch. Never decides a write
	(:func:`can_author_assessment`) or a submission read (:func:`can_review_submission`)."""
	return _assessment_answer(doctype, name, user, include_members=False)


def can_author_assessment(doctype: str, name: str, *, user: str | None = None) -> bool:
	"""Who may change an assessment: its `authors`, a Moderator or a site admin.
	Placing it in a lesson or a batch never counts."""
	user = user or frappe.session.user
	return _is_unrestricted(user) or is_content_author(doctype, name, user)


def unplaceable_assessments(placements: set, user: str | None = None) -> set:
	"""The (doctype, name) pairs in `placements` that `user` may not place in a
	lesson: those they cannot already administer. One query per doctype."""
	user = user or frappe.session.user
	if _is_unrestricted(user):
		return set()
	by_doctype: dict[str, set] = {}
	for doctype, name in placements:
		by_doctype.setdefault(doctype, set()).add(name)
	refused = set()
	for doctype, names in by_doctype.items():
		usable = set(frappe.db.sql_list(administrable_assessment_names(doctype, user)))
		refused |= {(doctype, name) for name in names - usable}
	return refused


# The ptypes that read an assessment rather than author it, matching Course Lesson's
# own hook. Everything else -- write, delete, share, export, report, email -- is the
# authors' alone, so a course or batch that places it reaches the content and nothing more.
ASSESSMENT_READ_PTYPES = ("read", "select", "print")


def assessment_has_permission(doc, ptype="read", user=None):
	"""Document half of the assessment pair, registered for all three doctypes.

	The doctype is read off the document rather than taken per registration: a quiz,
	an assignment and a programming exercise are one sentence here, and three wrappers
	would be three places for it to drift.

	A brand-new document returns no opinion: its scope lives entirely in rows that
	name it — LMS Lesson Assessment placements and a batch's LMS Assessment rows —
	and a document with no name yet has nothing for them to point at, so the
	DocPerm grant governs. `ptype == "create"` alone is not that signal: inserting
	a child row (a question, a test case, an `authors` entry) onto an *existing*
	assessment reaches this same hook with ptype="create" and the existing parent
	attached, and must be checked as authoring that parent, not waved through.
	"""
	if doc.doctype not in ASSESSMENT_DOCTYPES:
		return True
	if doc.is_new():
		return True

	user = user or frappe.session.user
	if ptype in ASSESSMENT_READ_PTYPES:
		return can_access_assessment(doc.doctype, doc.name, user=user)
	return can_author_assessment(doc.doctype, doc.name, user=user)


def _assessment_answer(doctype: str, name: str, user: str | None, *, include_members: bool) -> bool:
	"""Site admin, moderator or content author, then a course that places it, then
	a batch that runs it."""
	if doctype not in ASSESSMENT_DOCTYPES or not isinstance(name, str) or not name:
		return False
	if not frappe.db.exists(doctype, name):
		return False

	original_user = frappe.session.user
	user = user or original_user
	try:
		# The helpers below read session.user.
		frappe.session.user = user
		if is_site_administrator(user) or has_moderator_role(user) or is_content_author(doctype, name, user):
			return True
		return _reaches_through_a_course(
			doctype, name, user, include_members=include_members
		) or _reaches_through_a_batch(doctype, name, user, include_members=include_members)
	finally:
		frappe.session.user = original_user


def _reaches_through_a_course(doctype: str, name: str, user: str, *, include_members: bool) -> bool:
	"""Whether any course this assessment is placed in grants `user`: one query for
	every candidate course's Course Instructor row, not one per course."""
	placements = _course_placements(doctype, name)
	courses = set(placements) | _author_only_courses(doctype, name)
	if not courses:
		return False

	instructor = frappe.qb.DocType("Course Instructor")
	if _taught("LMS Course", user).where(instructor.parent.isin(courses)).run(pluck=True):
		return True
	if not include_members:
		return False
	batch_course = frappe.qb.DocType("Batch Course")
	if placements and _evaluated_courses(user).where(batch_course.course.isin(set(placements))).run():
		return True
	# A course's Grader grades its students' submissions, so opens the assessments
	# its student-visible lessons place, as the screens need.
	if placements and _graded_courses(user, set(placements)):
		return True

	enrolled = _enrolled_in(set(placements), user)
	return any(
		_member_reaches_a_placement(course, lessons)
		for course, lessons in placements.items()
		if course in enrolled
	)


def _enrolled_in(courses: set, user: str) -> set:
	"""Which of `courses` `user` is enrolled in -- one query for every candidate
	course, not one per course. An expired access_until window reads as not
	enrolled here too, exactly as it does at the lesson gate."""
	if not courses:
		return set()
	rows = frappe.get_all(
		"LMS Enrollment",
		filters={"member": user, "course": ("in", list(courses))},
		fields=["course", "access_until"],
	)
	return {row.course for row in rows if enrollment_is_current(row)}


def _evaluated_courses(user: str):
	"""Courses of an existing batch `user` is a Grader of, as a subquery."""
	batch_course = frappe.qb.DocType("Batch Course")
	batch = frappe.qb.DocType("LMS Batch")
	return (
		frappe.qb.from_(batch_course)
		.join(batch)
		.on(batch.name == batch_course.parent)
		.select(batch_course.course)
		.where(
			batch_course.parent.isin(_role_parents("LMS Batch", GRADER, user))
			& (batch_course.parenttype == "LMS Batch")
		)
	)


def _member_reaches_a_placement(course: str, lessons: set) -> bool:
	"""An already-enrolled member reaches it through a lesson the sequential gate
	leaves open."""
	locked = get_locked_lessons(course)
	# A placement with no owning lesson cannot be checked against the lock set at all:
	# `None not in locked` is true of every course, which would grant a still-locked
	# assessment to any enrolled member.
	return not locked or any(lesson and lesson not in locked for lesson in lessons)


def _reaches_through_a_batch(doctype: str, name: str, user: str, *, include_members: bool) -> bool:
	"""Whether any batch running this assessment grants `user`: instructor, tagged
	evaluator, or (when include_members) an enrolled student."""
	batches = _running_batches(doctype, name)
	if not batches:
		return False

	instructor = frappe.qb.DocType("Course Instructor")
	if _taught("LMS Batch", user).where(instructor.parent.isin(batches)).run(pluck=True):
		return True
	if set(batches) & set(_role_parents("LMS Batch", GRADER, user).run(pluck=True)):
		return True
	if not include_members:
		return False
	return bool(
		frappe.get_all("LMS Batch Enrollment", filters={"batch": ("in", batches), "member": user}, limit=1)
	)


def _running_batches(doctype: str, name: str) -> list:
	"""Batches whose assessment list references this assessment, joined against
	LMS Batch so a deleted batch's stray row is dropped."""
	assessment = frappe.qb.DocType("LMS Assessment")
	batch = frappe.qb.DocType("LMS Batch")
	return (
		frappe.qb.from_(assessment)
		.join(batch)
		.on(batch.name == assessment.parent)
		.select(assessment.parent)
		.where((assessment.assessment_type == doctype) & (assessment.assessment_name == name))
	).run(pluck=True)


def _resolve_lesson_courses(lessons: list) -> dict:
	"""``{lesson: course}`` for every lesson in `lessons`, resolved through its
	chapter like :func:`resolve_lesson_course` -- one query for the whole set."""
	if not lessons:
		return {}
	lesson = frappe.qb.DocType("Course Lesson")
	chapter = frappe.qb.DocType("Course Chapter")
	rows = (
		frappe.qb.from_(lesson)
		.join(chapter)
		.on(chapter.name == lesson.chapter)
		.select(lesson.name, chapter.course)
		.where(lesson.name.isin(lessons))
	).run(as_dict=True)
	return {row.name: row.course for row in rows if row.course}


def _course_placements(doctype: str, name: str) -> dict:
	"""``{course: {lesson, ...}}`` for every course a student-visible lesson places
	it in, plus (for a quiz) the lessons naming it by the hand-set `quiz_id`."""
	lessons = _placement_lessons(doctype, name, instructor_only=0)
	if doctype == "LMS Quiz":
		lessons = lessons + frappe.get_all("Course Lesson", filters={"quiz_id": name}, pluck="name")

	placements = {}
	for lesson, course in _resolve_lesson_courses(lessons).items():
		placements.setdefault(course, set()).add(lesson)
	return placements


def _author_only_courses(doctype: str, name: str) -> set:
	"""Courses that reach this assessment only through authorship: an
	instructor_only placement, or the pre-placement-table course stamp."""
	lessons = _placement_lessons(doctype, name, instructor_only=1)
	courses = set(_resolve_lesson_courses(lessons).values())
	_add_legacy_stamp_course(doctype, name, courses)
	return courses


def _placement_lessons(doctype: str, name: str, *, instructor_only: int) -> list:
	"""The lessons placing this assessment, from the table a lesson save rebuilds."""
	return frappe.get_all(
		"LMS Lesson Assessment",
		filters={
			"assessment_type": doctype,
			"assessment_name": name,
			"parenttype": "Course Lesson",
			"instructor_only": instructor_only,
		},
		pluck="parent",
	)


def _add_legacy_stamp_course(doctype: str, name: str, courses: set):
	"""Fold in the pre-placement-table course stamp, which only ever grants an
	author. The stamp's own lesson wins over the stamped course whenever it
	resolves; the stamped course is the fallback."""
	if doctype not in LEGACY_STAMP_DOCTYPES:
		return
	# LMS Assignment has a course and no lesson: its course is author-picked, so
	# there was never a lesson stamp to resolve through.
	fields = ["course", "lesson"] if doctype == "LMS Quiz" else ["course"]
	stamp = frappe.db.get_value(doctype, name, fields, as_dict=True)
	resolved = resolve_lesson_course(stamp.lesson) if stamp.get("lesson") else None
	course = resolved or stamp.course
	if course:
		courses.add(course)


def quiz_query_conditions(user: str | None = None) -> str:
	return _assessment_query_conditions("LMS Quiz", user)


def assignment_query_conditions(user: str | None = None) -> str:
	return _assessment_query_conditions("LMS Assignment", user)


def programming_exercise_query_conditions(user: str | None = None) -> str:
	return _assessment_query_conditions("LMS Programming Exercise", user)


def _assessment_query_conditions(doctype: str, user: str | None = None) -> str:
	"""``can_access_assessment`` as SQL, for the list read a has_permission hook
	never sees. The sequential lesson lock is deliberately absent: it is not a
	WHERE fragment, so a locked assessment is listed and refused when opened."""
	if doctype not in ASSESSMENT_DOCTYPES:
		# "" is the list engine's spelling of "no restriction", so an ungated
		# doctype has to refuse rather than return the value that opens it.
		return "1 = 0"

	user = user or frappe.session.user
	if _is_unrestricted(user):
		return ""
	assessment = frappe.qb.DocType(doctype)
	condition = _assessment_reach_condition(doctype, assessment, user, include_members=True)
	return render_condition(condition)


def administrable_assessment_names(doctype: str, user: str | None = None) -> str:
	"""``can_administer_assessment`` as SQL: a bare ``select`` of the assessments
	`user` may attach to a batch. No enrolled-member branch, same as
	:func:`can_administer_assessment`."""
	if doctype not in ASSESSMENT_DOCTYPES:
		return NO_ASSESSMENT_NAMES
	assessment = frappe.qb.DocType(doctype)
	user = user or frappe.session.user
	query = frappe.qb.from_(assessment).select(assessment.name)
	if not _is_unrestricted(user):
		query = query.where(_assessment_reach_condition(doctype, assessment, user, include_members=False))
	return query.get_sql()


def _is_unrestricted(user: str) -> bool:
	"""Whoever the assessment rule never narrows: a site administrator or a Moderator."""
	return is_site_administrator(user) or bool(has_moderator_role(user))


# doctype -> (the assessment doctype it answers, the field naming it).
SUBMISSION_ASSESSMENT_FIELDS = {
	"LMS Quiz Submission": ("LMS Quiz", "quiz"),
	"LMS Assignment Submission": ("LMS Assignment", "assignment"),
	"LMS Programming Exercise Submission": ("LMS Programming Exercise", "exercise"),
}


def quiz_submission_query_conditions(user: str | None = None) -> str:
	return _assessment_submission_query_conditions("LMS Quiz Submission", user)


def assignment_submission_query_conditions(user: str | None = None) -> str:
	return _assessment_submission_query_conditions("LMS Assignment Submission", user)


def programming_exercise_submission_query_conditions(user: str | None = None) -> str:
	return _assessment_submission_query_conditions("LMS Programming Exercise Submission", user)


def _assessment_submission_query_conditions(doctype: str, user: str | None = None) -> str:
	"""SQL mirror of :func:`assessment_submission_has_permission`: own submissions,
	every submission of an assessment the caller authors, and the submissions of
	students enrolled in a course or batch the caller teaches that places it."""
	assessment_doctype, field = SUBMISSION_ASSESSMENT_FIELDS[doctype]
	user = user or frappe.session.user
	if _is_unrestricted(user):
		return ""
	submission = frappe.qb.DocType(doctype)
	assessment = frappe.qb.DocType(assessment_doctype)
	authored = (
		frappe.qb.from_(assessment)
		.select(assessment.name)
		.where(_authored_condition(assessment_doctype, assessment, user))
	)
	condition = (submission.member == LiteralValue(frappe.db.escape(user))) | getattr(submission, field).isin(
		authored
	)
	for reviewable in _reviewable_submissions(doctype, assessment_doctype, field, user):
		condition = condition | submission.name.isin(reviewable)
	learners = organisation_learners(user)
	if learners:
		# The submissions of the learners of the caller's organisations.
		condition = condition | submission.member.isin(learners)
	return render_condition(Bracket(condition))


def _reviewable_submissions(doctype: str, assessment_doctype: str, field: str, user: str) -> list:
	"""One subquery of submission names per way a placement reaches the submitting
	member: through a course `user` teaches or evaluates, or a batch `user` instructs
	or evaluates."""
	queries = [_through_a_lesson_placement(doctype, assessment_doctype, field, user)]
	if assessment_doctype == "LMS Quiz":
		queries.append(_through_a_quiz_id_placement(doctype, user))
	if assessment_doctype in LEGACY_STAMP_DOCTYPES:
		queries.append(_through_a_legacy_stamp(doctype, assessment_doctype, field, user))
	queries.append(_through_a_batch(doctype, assessment_doctype, field, user))
	for evaluated in (_evaluated_batch_course_submissions, _evaluated_course_submissions):
		queries.append(
			_through_a_lesson_placement(
				doctype, assessment_doctype, field, user, staff=evaluated, student_visible_only=True
			)
		)
		if assessment_doctype == "LMS Quiz":
			queries.append(_through_a_quiz_id_placement(doctype, user, staff=evaluated))
	return queries


def _taught_course_submissions(doctype: str, user: str):
	"""The submissions whose member is enrolled in a course `user` teaches, with the
	enrolment joined in for the placement joins to match against. Aliased, since
	it nests inside a query on the same table."""
	reviewed = frappe.qb.DocType(doctype).as_("reviewed")
	enrollment = frappe.qb.DocType("LMS Enrollment")
	query = (
		frappe.qb.from_(reviewed)
		.join(enrollment)
		.on(enrollment.member == reviewed.member)
		.select(reviewed.name)
		.where(enrollment.course.isin(_taught("LMS Course", user)))
	)
	return query, reviewed, enrollment.course


def _evaluated_batch_course_submissions(doctype: str, user: str):
	"""The submissions whose member is enrolled in a batch `user` is a Grader of,
	with each of its Batch Course rows' course for the placement joins."""
	reviewed = frappe.qb.DocType(doctype).as_("reviewed")
	enrollment = frappe.qb.DocType("LMS Batch Enrollment")
	batch_course = frappe.qb.DocType("Batch Course")
	batch = frappe.qb.DocType("LMS Batch")
	query = (
		frappe.qb.from_(reviewed)
		.join(enrollment)
		.on(enrollment.member == reviewed.member)
		.join(batch_course)
		.on(
			(batch_course.parent == enrollment.batch)
			& (batch_course.parenttype == "LMS Batch")
			& batch_course.parent.isin(_role_parents("LMS Batch", GRADER, user))
		)
		.join(batch)
		.on(batch.name == batch_course.parent)
		.select(reviewed.name)
	)
	return query, reviewed, batch_course.course


def _evaluated_course_submissions(doctype: str, user: str):
	"""The submissions whose member is enrolled in a course `user` is a Grader of, and not
	through a batch, with the enrolment's course for the placement joins."""
	reviewed = frappe.qb.DocType(doctype).as_("reviewed")
	enrollment = frappe.qb.DocType("LMS Enrollment")
	course = frappe.qb.DocType("LMS Course")
	query = (
		frappe.qb.from_(reviewed)
		.join(enrollment)
		.on(enrollment.member == reviewed.member)
		.join(course)
		.on((course.name == enrollment.course) & course.name.isin(_role_parents("LMS Course", GRADER, user)))
		.select(reviewed.name)
		.where(enrollment.course.notin(_batch_courses(reviewed.member)))
	)
	return query, reviewed, enrollment.course


def _batch_courses(member):
	"""The courses `member` takes in a batch, as a subquery: that batch's Graders grade them."""
	enrollment = frappe.qb.DocType("LMS Batch Enrollment")
	batch_course = frappe.qb.DocType("Batch Course")
	return (
		frappe.qb.from_(enrollment)
		.join(batch_course)
		.on((batch_course.parent == enrollment.batch) & (batch_course.parenttype == "LMS Batch"))
		.select(batch_course.course)
		.where(enrollment.member == member)
	)


def _through_a_lesson_placement(
	doctype: str,
	assessment_doctype: str,
	field: str,
	user: str,
	*,
	staff=_taught_course_submissions,
	student_visible_only: bool = False,
):
	query, reviewed, course = staff(doctype, user)
	la = frappe.qb.DocType("LMS Lesson Assessment")
	cl = frappe.qb.DocType("Course Lesson")
	cc = frappe.qb.DocType("Course Chapter")
	query = (
		query.join(la)
		.on(
			(la.assessment_name == getattr(reviewed, field))
			& (la.assessment_type == LiteralValue(frappe.db.escape(assessment_doctype)))
			& (la.parenttype == "Course Lesson")
		)
		.join(cl)
		.on(cl.name == la.parent)
		.join(cc)
		.on((cc.name == cl.chapter) & (cc.course == course))
	)
	return query.where(la.instructor_only == 0) if student_visible_only else query


def _through_a_quiz_id_placement(doctype: str, user: str, *, staff=_taught_course_submissions):
	query, reviewed, course = staff(doctype, user)
	cl = frappe.qb.DocType("Course Lesson")
	cc = frappe.qb.DocType("Course Chapter")
	return (
		query.join(cl)
		.on(cl.quiz_id == reviewed.quiz)
		.join(cc)
		.on((cc.name == cl.chapter) & (cc.course == course))
	)


def _through_a_legacy_stamp(doctype: str, assessment_doctype: str, field: str, user: str):
	"""Mirrors :func:`_add_legacy_stamp_course`: the stamped lesson's course wins
	whenever it resolves, the stamped course is the fallback."""
	query, reviewed, course = _taught_course_submissions(doctype, user)
	assessment = frappe.qb.DocType(assessment_doctype)
	query = query.join(assessment).on(assessment.name == getattr(reviewed, field))
	if assessment_doctype != "LMS Quiz":
		return query.where(assessment.course == course)
	cl = frappe.qb.DocType("Course Lesson")
	cc = frappe.qb.DocType("Course Chapter")
	return (
		query.left_join(cl)
		.on(cl.name == assessment.lesson)
		.left_join(cc)
		.on(cc.name == cl.chapter)
		.where(fn.Coalesce(cc.course, assessment.course) == course)
	)


def _through_a_batch(doctype: str, assessment_doctype: str, field: str, user: str):
	reviewed = frappe.qb.DocType(doctype).as_("reviewed")
	enrollment = frappe.qb.DocType("LMS Batch Enrollment")
	la = frappe.qb.DocType("LMS Assessment")
	batch = frappe.qb.DocType("LMS Batch")
	return (
		frappe.qb.from_(reviewed)
		.join(enrollment)
		.on(enrollment.member == reviewed.member)
		.join(la)
		.on(
			(la.parent == enrollment.batch)
			& (la.assessment_type == LiteralValue(frappe.db.escape(assessment_doctype)))
			& (la.assessment_name == getattr(reviewed, field))
		)
		.join(batch)
		.on(batch.name == la.parent)
		.select(reviewed.name)
		.where(
			enrollment.batch.isin(_taught("LMS Batch", user))
			| enrollment.batch.isin(_role_parents("LMS Batch", GRADER, user))
		)
	)


def assessment_submission_has_permission(doc, ptype: str | None = None, user: str | None = None) -> bool:
	"""Doc half of the submission pair: a submission belongs to its own member, to
	the assessment's authors, and to staff of a course or batch that places the
	assessment and that the member is enrolled in.

	Matches course_record_has_permission's stored-vs-submitted handling: `member`
	must match in both the stored row and the value being saved, since reading only
	the in-memory one would let a save claim someone else's row by naming them.
	A reviewer must reach every stored and submitted (assessment, member) pair, so
	repointing either field cannot borrow rights over a row they do not reach.
	"""
	if doc is None or doc.get("__islocal") or not doc.get("name"):
		return True
	user = user or frappe.session.user
	if _is_unrestricted(user):
		return True
	mapping = SUBMISSION_ASSESSMENT_FIELDS.get(doc.doctype)
	if not mapping:
		return False
	assessment_doctype, field = mapping
	stored = frappe.db.get_value(doc.doctype, doc.name, ["member", field], as_dict=True)
	if not stored:
		return False
	if stored.member == user and doc.get("member") == user:
		return True
	if can_view_learner(stored.member, user=user) and doc.get("member") == stored.member:
		# A learner of one of the caller's organisations: their quiz and assignment
		# results are the caller's to observe.
		return True
	if not stored.get(field):
		return False
	assessments = {stored.get(field), doc.get(field) or stored.get(field)}
	members = {stored.member, doc.get("member") or stored.member}
	return all(
		can_review_submission(assessment_doctype, name, member, user=user)
		for name in assessments
		for member in members
	)


def can_view_member_activity(member: str | None, *, user: str | None = None) -> bool:
	"""Whether `user` may read `member`'s learning activity: the member themselves,
	a site administrator or Moderator, a learner of one of the caller's organisations,
	or staff of a course or batch the member is enrolled in. The same reach the list
	API gives them over the member's records."""
	if not member:
		return False
	user = user or frappe.session.user
	if user == member or _is_unrestricted(user):
		return True
	# A learner of one of the caller's organisations: their learning activity is
	# the caller's to observe.
	if can_view_learner(member, user=user):
		return True
	return _member_in_a_taught_course(member, user) or _member_in_a_staffed_batch(member, user)


def _member_in_a_taught_course(member: str, user: str) -> bool:
	"""One query: the courses `user` teaches stay a subquery."""
	enrollment = frappe.qb.DocType("LMS Enrollment")
	return bool(
		frappe.qb.from_(enrollment)
		.select(enrollment.name)
		.where(
			(enrollment.member == LiteralValue(frappe.db.escape(member)))
			& enrollment.course.isin(_taught("LMS Course", user))
		)
		.limit(1)
		.run()
	)


def _member_in_a_staffed_batch(member: str, user: str, batches: list | None = None) -> bool:
	"""Whether `member` is enrolled in a batch `user` instructs or grades, among
	`batches` when given. One query: the staffed batches are subqueries."""
	if batches is not None and not batches:
		return False
	enrollment = frappe.qb.DocType("LMS Batch Enrollment")
	staffed = enrollment.batch.isin(_taught("LMS Batch", user)) | enrollment.batch.isin(
		_role_parents("LMS Batch", GRADER, user)
	)
	query = (
		frappe.qb.from_(enrollment)
		.select(enrollment.name)
		.where((enrollment.member == LiteralValue(frappe.db.escape(member))) & staffed)
	)
	if batches is not None:
		query = query.where(enrollment.batch.isin(batches))
	return bool(query.limit(1).run())


def can_review_submission(doctype: str, name: str, member: str, *, user: str | None = None) -> bool:
	"""Whether `user` may read and grade `member`'s work on this assessment: its
	authors, or staff of a course or batch that places it and that `member` is
	enrolled in."""
	if doctype not in ASSESSMENT_DOCTYPES or not name or not member:
		return False
	user = user or frappe.session.user
	if _is_unrestricted(user) or is_content_author(doctype, name, user):
		return True
	return (
		_course_staff_reach(doctype, name, member, user)
		or _batch_staff_reach(doctype, name, member, user)
		or _batch_course_evaluator_reach(doctype, name, member, user)
		or _course_evaluator_reach(doctype, name, member, user)
	)


def _course_staff_reach(doctype: str, name: str, member: str, user: str) -> bool:
	courses = set(_course_placements(doctype, name)) | _author_only_courses(doctype, name)
	if not courses:
		return False
	instructor = frappe.qb.DocType("Course Instructor")
	taught = set(_taught("LMS Course", user).where(instructor.parent.isin(courses)).run(pluck=True))
	return bool(_enrolled_in(taught, member))


def _batch_staff_reach(doctype: str, name: str, member: str, user: str) -> bool:
	return _member_in_a_staffed_batch(member, user, _running_batches(doctype, name))


def _batch_course_evaluator_reach(doctype: str, name: str, member: str, user: str) -> bool:
	"""`user` grades a batch `member` is enrolled in that runs a course whose
	student-visible lesson places this assessment."""
	courses = set(_course_placements(doctype, name))
	if not courses:
		return False
	batch_course = frappe.qb.DocType("Batch Course")
	enrollment = frappe.qb.DocType("LMS Batch Enrollment")
	return bool(
		_evaluated_courses(user)
		.join(enrollment)
		.on(enrollment.batch == batch_course.parent)
		.where(
			batch_course.course.isin(courses) & (enrollment.member == LiteralValue(frappe.db.escape(member)))
		)
		.limit(1)
		.run()
	)


def _course_evaluator_reach(doctype: str, name: str, member: str, user: str) -> bool:
	"""`user` grades a course `member` is enrolled in, and not through a batch, whose
	student-visible lesson places this assessment."""
	courses = set(_course_placements(doctype, name))
	if not courses:
		return False
	enrolled = _enrolled_in(_graded_courses(user, courses), member)
	in_a_batch = _batch_courses(LiteralValue(frappe.db.escape(member))).run(pluck=True)
	return bool(enrolled - set(in_a_batch))


def _graded_courses(user: str, courses: set) -> set:
	"""Which of `courses` `user` is a Grader of."""
	if not courses:
		return set()
	return set(courses) & set(_role_parents("LMS Course", GRADER, user).run(pluck=True))


def _assessment_reach_condition(doctype: str, assessment, user: str, *, include_members: bool) -> Bracket:
	"""The reach sentence as one bracketed OR. The administer reading shares this
	builder with the access reading, just with the member branches left out, so
	the two cannot drift apart."""
	conditions = [_authored_condition(doctype, assessment, user)]
	conditions.extend(_course_conditions(doctype, assessment, user, include_members=include_members))
	conditions.append(_batch_condition(doctype, assessment, user, include_members=include_members))
	combined = conditions[0]
	for condition in conditions[1:]:
		combined = combined | condition
	return Bracket(combined)


def _authored_condition(doctype: str, assessment, user: str):
	"""SQL mirror of :func:`is_content_author`: a stored `authors` row naming
	`user`, or -- only when the row carries no `authors` rows at all -- its owner."""
	author = frappe.qb.DocType("LMS Content Author")
	named_doctype = LiteralValue(frappe.db.escape(doctype))
	named_field = LiteralValue(frappe.db.escape("authors"))
	member = LiteralValue(frappe.db.escape(user))

	def _authors_for(*extra):
		query = (
			frappe.qb.from_(author)
			.select(author.parent)
			.where((author.parenttype == named_doctype) & (author.parentfield == named_field))
		)
		for condition in extra:
			query = query.where(condition)
		return query

	is_named_author = assessment.name.isin(_authors_for(author.author == member))
	has_no_authors = assessment.name.notin(_authors_for())
	return is_named_author | (has_no_authors & (assessment.owner == member))


def _course_conditions(doctype: str, assessment, user: str, *, include_members: bool) -> list:
	"""Every way a course reaches this assessment. Authoring sees a student
	placement, an instructor_only one and the legacy stamp -- all author-only.
	Enrolment sees only the student-visible placement."""
	# Each subquery gets its own `_taught`/`_enrolled_courses` call rather than one
	# shared object: embedding the same query builder in several isin() clauses of
	# one tree is untested territory this module does not otherwise rely on.
	conditions = [
		_placed_in_a_lesson(doctype, assessment, _taught("LMS Course", user), student_visible_only=False)
	]
	if doctype == "LMS Quiz":
		conditions.append(_placed_by_quiz_id(assessment, _taught("LMS Course", user)))
	legacy = _legacy_stamp_condition(doctype, assessment, _taught("LMS Course", user))
	if legacy is not None:
		conditions.append(legacy)

	if include_members:
		conditions.append(
			_placed_in_a_lesson(doctype, assessment, _enrolled_courses(user), student_visible_only=True)
		)
		if doctype == "LMS Quiz":
			conditions.append(_placed_by_quiz_id(assessment, _enrolled_courses(user)))
		conditions.append(
			_placed_in_a_lesson(doctype, assessment, _evaluated_courses(user), student_visible_only=True)
		)
		if doctype == "LMS Quiz":
			conditions.append(_placed_by_quiz_id(assessment, _evaluated_courses(user)))
	return conditions


def _enrolled_courses(user: str):
	"""The courses `user` is enrolled in, as a subquery."""
	enrollment = frappe.qb.DocType("LMS Enrollment")
	return (
		frappe.qb.from_(enrollment)
		.select(enrollment.course)
		.where(enrollment.member == LiteralValue(frappe.db.escape(user)))
	)


def _placed_in_a_lesson(doctype: str, assessment, courses, *, student_visible_only: bool):
	"""Placement rows whose lesson resolves, through its chapter, into `courses` --
	never through Course Lesson.course, which is a stale copy-on-save mirror."""
	la = frappe.qb.DocType("LMS Lesson Assessment")
	cl = frappe.qb.DocType("Course Lesson")
	cc = frappe.qb.DocType("Course Chapter")
	subquery = (
		frappe.qb.from_(la)
		.join(cl)
		.on(cl.name == la.parent)
		.join(cc)
		.on(cc.name == cl.chapter)
		.select(la.assessment_name)
		.where(
			(la.parenttype == "Course Lesson")
			& (la.assessment_type == LiteralValue(frappe.db.escape(doctype)))
			& cc.course.isin(courses)
		)
	)
	if student_visible_only:
		subquery = subquery.where(la.instructor_only == 0)
	return assessment.name.isin(subquery)


def _placed_by_quiz_id(assessment, courses):
	"""Course Lesson.quiz_id, a hand-set field nothing auto-populates and a placement."""
	cl = frappe.qb.DocType("Course Lesson")
	cc = frappe.qb.DocType("Course Chapter")
	subquery = (
		frappe.qb.from_(cl)
		.join(cc)
		.on(cc.name == cl.chapter)
		.select(cl.quiz_id)
		.where(cc.course.isin(courses))
	)
	return assessment.name.isin(subquery)


def _legacy_stamp_condition(doctype: str, assessment, courses):
	"""The pre-placement-table stamp: the stamp's own lesson wins whenever it
	resolves, and the stamped course is only the fallback. None for a doctype
	with neither column."""
	if doctype not in LEGACY_STAMP_DOCTYPES:
		return None

	if doctype == "LMS Quiz":
		cl = frappe.qb.DocType("Course Lesson")
		cc = frappe.qb.DocType("Course Chapter")
		lesson_course = (
			frappe.qb.from_(cl)
			.join(cc)
			.on(cc.name == cl.chapter)
			.select(cc.course)
			.where(cl.name == assessment.lesson)
		)
		stamped_course = fn.Coalesce(lesson_course, assessment.course)
	else:
		# LMS Assignment has a course and no lesson: its course is author-picked,
		# so there was never a lesson stamp beside it to resolve through.
		stamped_course = assessment.course
	return stamped_course.isin(courses)


def _batch_condition(doctype: str, assessment, user: str, *, include_members: bool):
	"""Batches running this assessment, for their instructors, tagged evaluators
	and (when include_members) enrolled students. Joined against LMS Batch, like
	:func:`_running_batches`, so a deleted batch's stray LMS Assessment row --
	or a Batch Course/LMS Batch Enrollment row left behind with it -- grants
	nothing here either."""
	la = frappe.qb.DocType("LMS Assessment")
	batch = frappe.qb.DocType("LMS Batch")
	reach = la.parent.isin(_taught("LMS Batch", user)) | la.parent.isin(
		_role_parents("LMS Batch", GRADER, user)
	)
	if include_members:
		enrollment = frappe.qb.DocType("LMS Batch Enrollment")
		member_batches = (
			frappe.qb.from_(enrollment)
			.select(enrollment.batch)
			.where(enrollment.member == LiteralValue(frappe.db.escape(user)))
		)
		reach = reach | la.parent.isin(member_batches)

	subquery = (
		frappe.qb.from_(la)
		.join(batch)
		.on(batch.name == la.parent)
		.select(la.assessment_name)
		.where((la.assessment_type == LiteralValue(frappe.db.escape(doctype))) & reach)
	)
	return assessment.name.isin(subquery)


def _role_parents(doctype: str, role: str, user: str):
	"""Courses or batches whose People give `user` the `role`, as a subquery."""
	assignment = frappe.qb.DocType("LMS Role Assignment")
	return (
		frappe.qb.from_(assignment)
		.select(assignment.parent)
		.where(
			(assignment.member == LiteralValue(frappe.db.escape(user)))
			& (assignment.parenttype == doctype)
			& (assignment.parentfield == "people")
			& (assignment.role == role)
		)
	)


def validate_filed_for_self(doc, fieldname: str):
	"""Default `fieldname` to the session user. Naming another user needs role-level
	write on the doctype, which an owner-scoped DocPerm does not give."""
	if not doc.get(fieldname):
		doc.set(fieldname, frappe.session.user)

	if doc.get(fieldname) == frappe.session.user:
		return

	if get_role_permissions(doc.doctype).get("write"):
		return

	frappe.throw(
		_("You can only submit a {0} for yourself, not for {1}.").format(
			_(doc.doctype), frappe.bold(doc.get(fieldname))
		),
		frappe.PermissionError,
		title=_("Cannot submit for another user"),
	)


# --- Protected assets -------------------------------------------------------
#
# LMS Media Asset and LMS Document Asset are the bookkeeping rows of the
# protected-video and protected-document pipelines. Their contents are served
# through the entitlement-checked endpoints in api_media.py and api_documents.py,
# never through these rows. The rows still name the original file, its owner,
# its size and its private path, so only the account that uploaded a row may
# read it: the DocPerm grant every LMS Student holds (read, report, export) is
# narrowed here rather than in the doctype.

# The field naming the uploader, and the field it falls back to when empty.
ASSET_UPLOADER_FIELDS = {
	"LMS Media Asset": ("owner_user", "owner"),
	"LMS Document Asset": ("owner",),
}


def asset_has_permission(doc, ptype="read", user=None) -> bool:
	"""Single-document counterpart of :func:`asset_query_conditions`: only the
	uploader, a Moderator or a site administrator may open an asset row."""
	user = user or frappe.session.user
	if is_site_administrator(user) or has_moderator_role(user):
		return True
	return _asset_uploader(doc) == user


def asset_query_conditions(user=None, doctype=None) -> str:
	"""List-read counterpart of :func:`asset_has_permission`, as SQL: the rows the
	user uploaded. A Moderator or a site administrator sees every row."""
	user = user or frappe.session.user
	if is_site_administrator(user) or has_moderator_role(user):
		return ""
	if doctype not in ASSET_UPLOADER_FIELDS:
		# "" is the list engine's spelling of "no restriction", so a doctype this
		# function does not gate has to refuse explicitly rather than by accident.
		return "1 = 0"
	return render_condition(_asset_read_condition(doctype, user))


def _asset_uploader(doc) -> str:
	"""The account that uploaded an asset row, as the database holds it.

	LMS Media Asset names its uploader in `owner_user`; LMS Document Asset has only
	frappe's standard `owner`, which is the account that inserted the row. A saved
	row is judged by its stored values, so a save cannot move it into the caller's
	reach.
	"""
	fields = ASSET_UPLOADER_FIELDS.get(doc.doctype)
	if not fields:
		return ""
	if doc.is_new():
		values = {field: doc.get(field) for field in fields}
	else:
		values = frappe.db.get_value(doc.doctype, doc.name, list(fields), as_dict=True) or {}
	for field in fields:
		if values.get(field):
			return values[field]
	return ""


def _asset_read_condition(doctype: str, user: str):
	"""The SQL that keeps an asset row to the account that uploaded it."""
	table = frappe.qb.DocType(doctype)
	member = LiteralValue(frappe.db.escape(user))
	primary, *fallbacks = ASSET_UPLOADER_FIELDS[doctype]
	condition = table[primary] == member
	for fallback in fallbacks:
		# The uploader field is empty on a row that predates it: the standard
		# `owner` then names the uploader.
		empty = table[primary].isnull() | (table[primary] == "")
		condition = Bracket(condition | (empty & (table[fallback] == member)))
	return condition


# Organisation-scoped access
# ---------------------------
#
# An organisation is a client of ConcreteInfo. People belong to one through a
# membership row that carries a role, so one person can be the Admin of one
# organisation and a Supervisor of another. The two Frappe roles below are the
# coarse capability grant -- what the roles may open at all -- while the
# membership row is the scope: which organisation, and with which authority.

ORGANISATION_ADMIN_ROLE = "LMS Organisation Admin"
ORGANISATION_SUPERVISOR_ROLE = "LMS Organisation Supervisor"
ORGANISATION_ROLES = (ORGANISATION_ADMIN_ROLE, ORGANISATION_SUPERVISOR_ROLE)

# The authority a membership row carries in an organisation.
ORGANISATION_ADMIN = "Admin"
ORGANISATION_SUPERVISOR = "Supervisor"
ORGANISATION_LEARNER = "Learner"

# The ConcreteInfo staff who run the LMS for us: they place courses and batches
# in an organisation on a client's behalf, so they may name any organisation.
CONCRETEINFO_STAFF_ROLES = ("Moderator", "Course Creator", "Batch Evaluator")


def organisation_memberships(user=None) -> list:
	"""The user's active membership rows: organisation, role, window and creation,
	newest first.

	A row is active when its `active` flag is set and its window covers today: a
	membership that has not started or has expired grants nothing.
	"""
	user = user or frappe.session.user
	if not user or user == "Guest":
		return []

	rows = frappe.get_all(
		"LMS Organisation Member",
		filters={"member": user, "active": 1},
		fields=["organisation", "role", "from_date", "to_date", "creation"],
		order_by="creation desc",
	)

	today = getdate()
	active = []
	for row in rows:
		if row.from_date and row.from_date > today:
			continue
		if row.to_date and row.to_date < today:
			continue
		active.append(row)
	return active


# The memberships that give a person a say over an organisation's other people.
ORGANISATION_STAFF_ROLES = (ORGANISATION_ADMIN, ORGANISATION_SUPERVISOR)


def user_organisations(user=None) -> list[str]:
	"""The organisations the user is an active Admin or Supervisor of.

	A Learner's membership does not count. A learner belongs to an organisation
	and holds no say over its people: counted here, that membership opened every
	check built on this function to each of them (the course and batch dashboards,
	and the organisation screens with those), which a learner of a client
	organisation showed on the request path on 08-12-2026.
	"""
	return sorted(
		{row.organisation for row in organisation_memberships(user) if row.role in ORGANISATION_STAFF_ROLES}
	)


def organisation_role_of(user, organisation: str | None) -> str | None:
	"""The user's authority in one organisation: "Admin", "Supervisor" or None.

	Admin wins over Supervisor: a person who is an Admin of an organisation is an
	Admin of it whatever else they are there.
	"""
	if not organisation:
		return None
	roles = [row.role for row in organisation_memberships(user) if row.organisation == organisation]
	if ORGANISATION_ADMIN in roles:
		return ORGANISATION_ADMIN
	if ORGANISATION_SUPERVISOR in roles:
		return ORGANISATION_SUPERVISOR
	return None


def is_organisation_admin(user=None) -> bool:
	"""The user administers at least one organisation."""
	return any(row.role == ORGANISATION_ADMIN for row in organisation_memberships(user))


def is_organisation_supervisor(user=None) -> bool:
	"""The user supervises at least one organisation."""
	return any(row.role == ORGANISATION_SUPERVISOR for row in organisation_memberships(user))


def administered_organisations(user=None) -> list[str]:
	"""The organisations the user administers: an Admin membership row each."""
	return sorted(
		{row.organisation for row in organisation_memberships(user) if row.role == ORGANISATION_ADMIN}
	)


def _members_of(organisations) -> list[str]:
	"""The active members of these organisations, their window honoured."""
	if not organisations:
		return []
	rows = frappe.get_all(
		"LMS Organisation Member",
		filters={"organisation": ("in", list(organisations)), "active": 1},
		fields=["member", "from_date", "to_date"],
	)
	today = getdate()
	return sorted(
		{
			row.member
			for row in rows
			if not (row.from_date and row.from_date > today) and not (row.to_date and row.to_date < today)
		}
	)


def organisation_learners(user=None) -> list[str]:
	"""The people of the organisations the user belongs to: their learners.

	Both roles count. A Supervisor observes the people of their organisation, so
	their records are in their reach just as an Admin's are.
	"""
	return _members_of(user_organisations(user))


def administered_learners(user=None) -> list[str]:
	"""The people of the organisations the user administers."""
	return _members_of(administered_organisations(user))


def can_view_learner(member: str | None, *, user: str | None = None) -> bool:
	"""The caller observes this learner: they belong to one of the caller's organisations."""
	user = user or frappe.session.user
	return bool(member) and member in organisation_learners(user)


def can_manage_learner(member: str | None, *, user: str | None = None) -> bool:
	"""The caller administers this learner: they belong to one of the organisations
	the caller administers. A Supervisor observes a learner but changes nothing."""
	user = user or frappe.session.user
	return bool(member) and member in administered_learners(user)


def can_view_organisation(organisation: str | None, *, user: str | None = None) -> bool:
	"""The caller belongs to this organisation, in either role."""
	user = user or frappe.session.user
	return bool(organisation) and organisation in user_organisations(user)


def can_view_course(course: str | None, *, user: str | None = None) -> bool:
	"""The caller belongs to the organisation that owns this course, so they may read it.

	A course that names no organisation belongs to ConcreteInfo and is not any
	organisation's to see.
	"""
	user = user or frappe.session.user
	organisation = organisation_of_course(course)
	if not organisation:
		return False
	return can_view_organisation(organisation, user=user)


def can_read_course_records(
	course: str | None, member: str | None = None, *, user: str | None = None
) -> bool:
	"""Whether the caller may read the learner records of a course.

	Without a member it answers whether the caller may read the course's learner
	records at all: the course's own instructors, or the organisation that owns it.

	With a member it also asks that the learner is one of the caller's own people,
	which is what the organisation's staff may read and no further.
	"""
	user = user or frappe.session.user
	if can_author_course(course, user=user):
		return True
	if not can_view_course(course, user=user):
		return False
	return member is None or can_view_learner(member, user=user)


def organisation_of_course(course: str | None) -> str | None:
	"""The organisation that owns a course, or None for a ConcreteInfo-owned course."""
	if not isinstance(course, str) or not course:
		return None
	return frappe.db.get_value("LMS Course", course, "organisation")


def organisation_of_batch(batch: str | None) -> str | None:
	"""The organisation that owns a batch: its own field, else the organisation of the
	first of its courses that names one -- a batch inherits the organisation of any of
	its courses."""
	if not isinstance(batch, str) or not batch:
		return None

	own = frappe.db.get_value("LMS Batch", batch, "organisation")
	if own:
		return own

	courses = frappe.get_all(
		"Batch Course",
		filters={"parent": batch, "parenttype": "LMS Batch"},
		fields=["course"],
		order_by="idx asc",
	)
	for row in courses:
		organisation = frappe.db.get_value("LMS Course", row.course, "organisation")
		if organisation:
			return organisation
	return None


def can_manage_organisation(batch_or_course, *, user: str | None = None) -> bool:
	"""The user is an Admin of the organisation that owns this course or batch.

	Admins manage; Supervisors observe. A course or batch that belongs to no
	organisation -- a ConcreteInfo-owned one -- is nobody's to manage.
	"""
	user = user or frappe.session.user
	organisation = organisation_of(batch_or_course)
	if not organisation:
		return False
	return organisation_role_of(user, organisation) == ORGANISATION_ADMIN


def organisation_of(batch_or_course) -> str | None:
	"""The organisation of a course or a batch, named or passed as a document."""
	if batch_or_course is None:
		return None

	doctype = getattr(batch_or_course, "doctype", None)
	if doctype == "LMS Course":
		return organisation_of_course(batch_or_course.name)
	if doctype == "LMS Batch":
		return organisation_of_batch(batch_or_course.name)

	if isinstance(batch_or_course, str):
		# A course name is a slug of its title and a batch name is not, so the two
		# do not collide; the course is looked for first all the same.
		if frappe.db.exists("LMS Course", batch_or_course):
			return organisation_of_course(batch_or_course)
		if frappe.db.exists("LMS Batch", batch_or_course):
			return organisation_of_batch(batch_or_course)
	return None


def can_manage_batch(batch: str | None, *, user: str | None = None) -> bool:
	"""The user administers the organisation that owns this batch, so they may run it."""
	user = user or frappe.session.user
	organisation = organisation_of_batch(batch)
	if not organisation:
		return False
	return organisation_role_of(user, organisation) == ORGANISATION_ADMIN


def can_view_batch(batch: str | None, *, user: str | None = None) -> bool:
	"""The user belongs to the organisation that owns this batch, so they may read it."""
	user = user or frappe.session.user
	organisation = organisation_of_batch(batch)
	if not organisation:
		return False
	return can_view_organisation(organisation, user=user)


def organisation_batch_names(user=None) -> list[str]:
	"""The names of the batches that belong to the organisations the user administers.

	The same rule as :func:`organisation_of_batch`: a batch that names an
	organisation of its own belongs to that one, one that names none belongs to
	the organisation of its courses.
	"""
	organisations = administered_organisations(user)
	if not organisations:
		return []
	batch = frappe.qb.DocType("LMS Batch")
	condition = organisation_batch_condition(batch.name, user, organisations=organisations)
	rows = frappe.qb.from_(batch).select(batch.name).where(condition).run(as_dict=True)
	return [row["name"] for row in rows]


def organisation_of_enrollment(enrollment: str | None) -> str | None:
	"""The organisation an enrolment belongs to: the batch it came from, else its course."""
	if not isinstance(enrollment, str) or not enrollment:
		return None
	row = frappe.db.get_value("LMS Enrollment", enrollment, ["course", "enrollment_from_batch"], as_dict=True)
	if not row:
		return None
	if row.enrollment_from_batch:
		return organisation_of_batch(row.enrollment_from_batch)
	return organisation_of_course(row.course)


def can_manage_batch_roster(batch: str | None, member: str | None, *, user: str | None = None) -> bool:
	"""The caller may add this member to this batch, or take them out again: they
	administer the organisation that owns the batch, and the member is one of
	their people.

	A Supervisor observes a roster and changes nothing.
	"""
	user = user or frappe.session.user
	if not can_manage_batch(batch, user=user):
		return False
	return can_manage_learner(member, user=user)


def can_view_batch_roster(batch: str | None, *, user: str | None = None) -> bool:
	"""The caller may read this batch's roster: they belong to the organisation
	that owns the batch."""
	user = user or frappe.session.user
	return can_view_batch(batch, user=user)


def can_view_batch_dashboard(batch: str | None, *, user: str | None = None) -> bool:
	"""Whether the caller may read the batch's dashboard: the batch's own staff, or
	one of the organisation that owns it.

	A Supervisor observes the dashboard of their own organisation and changes
	nothing in it, which is why this is a read rule and
	:func:`can_manage_batch_dashboard` is the write one.
	"""
	user = user or frappe.session.user
	if evaluator_role_reads_batch(batch, user=user) or can_author_batch(batch, user=user):
		return True
	return can_view_batch(batch, user=user)


def can_manage_batch_dashboard(batch: str | None, *, user: str | None = None) -> bool:
	"""Whether the caller may run the batch's dashboard: its own staff, or the Admin
	of the organisation that owns it."""
	user = user or frappe.session.user
	if can_author_batch(batch, user=user):
		return True
	return can_manage_batch(batch, user=user)


def can_manage_course_dashboard(course: str | None, *, user: str | None = None) -> bool:
	"""Whether the caller may run the course's dashboard: its own instructors, or the
	Admin of the organisation that owns it."""
	user = user or frappe.session.user
	if can_author_course(course, user=user):
		return True
	return can_manage_organisation(course, user=user)


def can_certify_course_learner(course: str | None, member: str | None, *, user: str | None = None) -> bool:
	"""Whether the caller may certify this learner of this course: the course's own
	authors, or the Admin of the organisation that owns it, and the learner is one
	of the caller's own people."""
	user = user or frappe.session.user
	if can_author_course(course, user=user):
		return True
	if not can_manage_organisation(course, user=user):
		return False
	return can_manage_learner(member, user=user)


def can_manage_learner_enrollment(doc, *, user: str | None = None) -> bool:
	"""The caller may enrol this person in this course, or take them out again: they
	administer the organisation that owns the course, and the person is one of
	their people.

	A saved row is judged by its stored member and course, so a save cannot move
	an enrolment into a course or a person the caller may not touch.
	"""
	user = user or frappe.session.user
	if not administered_organisations(user):
		return False

	if doc.is_new():
		member, course = doc.get("member"), doc.get("course")
	else:
		stored = frappe.db.get_value(doc.doctype, doc.name, ["member", "course"], as_dict=True)
		if not stored:
			return False
		member, course = stored.member, stored.course
		if doc.get("member") != member or doc.get("course") != course:
			return False

	if not can_manage_learner(member, user=user):
		return False
	organisation = organisation_of_course(course)
	return bool(organisation) and organisation in administered_organisations(user)


def is_own_organisation_target(batch_or_course, *, user: str | None = None) -> bool:
	"""The course or batch belongs to one of the organisations the caller administers.

	So the caller's reach over it is their own organisation's and not the site's.
	"""
	user = user or frappe.session.user
	organisation = organisation_of(batch_or_course)
	if not organisation:
		return False
	return organisation in administered_organisations(user)


def can_enrol_member(batch_or_course, member: str | None, *, user: str | None = None) -> bool:
	"""Whether the caller may put this person into this course or batch.

	An organisation Admin enrols only the people of their own organisation, and
	only into their own organisation's course or batch. Everybody else keeps the
	right they had: the site's staff and the author of a course or a batch may
	enrol anyone.
	"""
	user = user or frappe.session.user
	if not is_own_organisation_target(batch_or_course, user=user):
		return True
	return can_manage_learner(member, user=user)


def can_issue_organisation_certificate(doc, *, user: str | None = None) -> bool:
	"""The caller may issue this certificate: they administer the organisation that
	owns the batch or the course it comes from, and the person it certifies is one
	of their people.

	A certificate names one enrolment. When it names a batch and a course, the
	course has to be one of the batch's own courses - the rule the course's
	authors and the batch's evaluator already live under - or the certificate
	would certify a learner of a course nobody in that batch ever took.

	A Supervisor observes the certificates and issues none.
	"""
	return can_manage_organisation_record(doc, user=user)


def can_manage_organisation_record(doc, *, user: str | None = None) -> bool:
	"""The caller may act on this learner record: they administer the organisation
	that owns the batch or the course it comes from, and the person it concerns is
	one of their people.

	Used for the certificate and for the evaluation behind it, which share the
	reach: the Admin who may issue the certificate may record the evaluation.
	"""
	user = user or frappe.session.user
	if not administered_organisations(user):
		return False
	member = doc.get("member")
	if not member:
		return False
	if not can_manage_learner(member, user=user):
		return False
	batch = doc.get("batch_name")
	course = doc.get("course")
	if batch:
		if not can_manage_batch(batch, user=user):
			return False
		# A record that names a batch names one of the batch's own courses.
		return not course or batch_offers_course(batch, course)
	organisation = organisation_of_course(course)
	return bool(organisation) and organisation in administered_organisations(user)


def is_organisation_record(doc, ptype: str, *, user: str | None = None) -> bool:
	"""The caller may act on this learner record, judged by the row as it is stored.

	The scope comes from the stored row, so a record cannot be re-homed onto
	somebody the caller does not manage, or onto a course or batch they do not
	reach.
	"""
	user = user or frappe.session.user
	if ptype == "create":
		return can_manage_organisation_record(doc, user=user)

	stored = frappe.db.get_value(doc.doctype, doc.name, ["member", "course", "batch_name"], as_dict=True)
	if not stored:
		return False
	if doc.get("member") != stored.member:
		return False
	if not can_manage_organisation_record(stored, user=user):
		return False
	return (doc.get("course"), doc.get("batch_name")) == (stored.course, stored.batch_name)


def batch_offers_course(batch_name: str | None, course: str | None) -> bool:
	"""Whether the batch runs the course.

	The certificate's rule: a certificate that names a batch and a course names
	one of the batch's own courses.
	"""
	if not batch_name or not course:
		return False
	return bool(
		frappe.db.exists("Batch Course", {"parent": batch_name, "parenttype": "LMS Batch", "course": course})
	)


def is_concreteinfo_staff(user=None) -> bool:
	"""The staff who run the LMS for ConcreteInfo: a site administrator, a Moderator,
	a Course Creator or a Batch Evaluator.

	They place courses and batches in an organisation on a client's behalf, so
	they may name any organisation.
	"""
	user = user or frappe.session.user
	if is_site_administrator(user):
		return True
	return bool(set(CONCRETEINFO_STAFF_ROLES) & set(frappe.get_roles(user)))


def can_set_organisation(organisation: str | None, *, user: str | None = None) -> bool:
	"""The user may put a document in this organisation.

	ConcreteInfo staff may name any organisation. An organisation Admin may name
	only one they administer.
	"""
	user = user or frappe.session.user
	if not organisation:
		return True
	if is_concreteinfo_staff(user):
		return True
	return organisation_role_of(user, organisation) == ORGANISATION_ADMIN


def validate_organisation_field(doc, *, user=None) -> None:
	"""The `organisation` field of a course or a batch may only be set by someone
	entitled to it, and only onto an organisation that exists and is active.

	ConcreteInfo staff may name any organisation, and may move a document from
	one organisation to another. An organisation Admin may name one they
	administer, but may not move a document: a document that names an
	organisation belongs to it, and the people who run that organisation are the
	ones who decide where it goes.
	"""
	user = user or frappe.session.user
	organisation = doc.get("organisation")
	stored = None if doc.is_new() else frappe.db.get_value(doc.doctype, doc.name, "organisation")

	if organisation:
		if not frappe.db.exists("LMS Organisation", organisation):
			frappe.throw(
				_("Organisation {0} does not exist.").format(frappe.bold(organisation)),
				frappe.ValidationError,
			)
		if not frappe.db.get_value("LMS Organisation", organisation, "active"):
			frappe.throw(
				_("Organisation {0} is not active.").format(frappe.bold(organisation)),
				frappe.ValidationError,
			)

	if is_concreteinfo_staff(user):
		return

	if not organisation:
		if stored:
			frappe.throw(
				_("You cannot remove the organisation of this {0}.").format(_(doc.doctype)),
				frappe.PermissionError,
			)
		if doc.is_new() and administered_organisations(user):
			frappe.throw(
				_("Choose the organisation this {0} belongs to.").format(_(doc.doctype)),
				frappe.PermissionError,
			)
		return

	if organisation_role_of(user, organisation) != ORGANISATION_ADMIN:
		frappe.throw(
			_("You are not allowed to set the organisation of this {0}.").format(_(doc.doctype)),
			frappe.PermissionError,
		)

	if not doc.is_new() and stored != organisation:
		frappe.throw(
			_("You cannot move this {0} to another organisation.").format(_(doc.doctype)),
			frappe.PermissionError,
		)


def organisation_member_filter(user=None) -> dict:
	"""A frappe.get_all filter that keeps LMS Organisation Member rows to the
	caller's own organisations."""
	return {"organisation": ("in", user_organisations(user))}


def _organisation_course_condition(user):
	"""qb: the courses owned by one of `user`'s organisations."""
	organisations = user_organisations(user)
	if not organisations:
		return None
	course = frappe.qb.DocType("LMS Course")
	return course.organisation.isin(organisations)


def organisation_batch_condition(field, user, organisations=None):
	"""qb: the batches owned by one of `user`'s organisations, matched by name so the
	caller's column decides the table -- a batch enrolment names a batch too.

	A batch that names an organisation of its own belongs to that one; one that
	names none belongs to the organisation of its courses. The two branches do not
	overlap, so this answers the same question as :func:`organisation_of_batch`.

	`organisations` narrows the answer to a named set -- the ones the user
	administers, rather than the ones they belong to.
	"""
	organisations = user_organisations(user) if organisations is None else organisations
	if not organisations:
		return None

	batch = frappe.qb.DocType("LMS Batch")
	batch_course = frappe.qb.DocType("Batch Course")
	course = frappe.qb.DocType("LMS Course")

	owned = frappe.qb.from_(batch).select(batch.name).where(batch.organisation.isin(organisations))
	organisation_courses = (
		frappe.qb.from_(course).select(course.name).where(course.organisation.isin(organisations))
	)
	inherited = (
		frappe.qb.from_(batch_course)
		.join(batch)
		.on(batch.name == batch_course.parent)
		.select(batch_course.parent)
		.where(
			(batch_course.parenttype == "LMS Batch")
			& (batch_course.course.isin(organisation_courses))
			& (batch.organisation.isnull())
		)
	)
	return field.isin(owned) | field.isin(inherited)


# The permission types that only read a document. Everything else changes it.
READ_PERMISSION_TYPES = frozenset({"read", "select", "print", "email", "export", "report"})


def organisation_query_conditions(user=None) -> str:
	"""An organisation list shows the caller their own organisations only.

	An organisation is a client of ours: its contact details and its notes are
	not every other client's business. The staff who run the site - a site
	administrator, a Moderator - see all of them.
	"""
	user = user or frappe.session.user
	if is_site_administrator(user) or "Moderator" in frappe.get_roles(user):
		return ""
	organisations = user_organisations(user)
	if not organisations:
		return "1 = 0"
	organisation = frappe.qb.DocType("LMS Organisation")
	return render_condition(organisation.name.isin(organisations))


def organisation_has_permission(doc, ptype="read", user=None) -> bool:
	"""An organisation belongs to a client: the people of that organisation read it.

	The counterpart of :func:`organisation_query_conditions`, so a direct read of
	another organisation's record is refused even though the role carries the
	read permission.

	An organisation's own record is read-only for its staff: who they are and
	what they are studying is theirs to keep, but the record itself is ours -
	our client, our address, our notes. The two roles carry no write permission
	on the doctype, and this hook refuses the mutating operations as well, so
	that a permission granted later cannot open the record up by accident.

	The site's own staff - a Moderator - read every client's record, because
	they run the courses and batches of all of them. They keep the records,
	though: the registry of who our clients are is the superadmin's, so they
	hold no write right over it either.
	"""
	user = user or frappe.session.user
	if is_site_administrator(user):
		return True

	if "Moderator" in frappe.get_roles(user):
		return ptype in READ_PERMISSION_TYPES

	if ptype not in READ_PERMISSION_TYPES:
		return False

	name = doc.get("organisation_name") or doc.get("name")
	return bool(name) and name in user_organisations(user)


def organisation_member_query_conditions(user=None) -> str:
	"""A member list shows the caller the members of their own organisations only."""
	user = user or frappe.session.user
	if is_site_administrator(user) or "Moderator" in frappe.get_roles(user):
		return ""
	organisations = user_organisations(user)
	if not organisations:
		return "1 = 0"
	member = frappe.qb.DocType("LMS Organisation Member")
	return render_condition(member.organisation.isin(organisations))


def organisation_member_has_permission(doc, ptype="read", user=None) -> bool:
	"""A member row belongs to an organisation: the people of that organisation read
	it, and only its Admins change it.

	The site's own staff read every membership, because they run the courses and
	batches of all the clients. The registry of who our clients employ is the
	superadmin's, so they hold no write right over it either.
	"""
	user = user or frappe.session.user
	if is_site_administrator(user):
		return True

	if "Moderator" in frappe.get_roles(user):
		return ptype in READ_PERMISSION_TYPES

	role = organisation_role_of(user, doc.get("organisation"))
	if ptype in ("read", "select", "print"):
		return role is not None
	# write, delete and create: the Admins of that organisation only.
	return role == ORGANISATION_ADMIN


def whatsapp_message_query_conditions(user=None) -> str:
	"""A message list shows the caller their own organisations' messages only.

	The outbox carries a phone number and the text sent to it, so the same
	tenant rule the nudges use applies: site staff read all, an organisation's
	people read its own, everyone else reads none.
	"""
	user = user or frappe.session.user
	if is_site_administrator(user) or "Moderator" in frappe.get_roles(user):
		return ""
	organisations = user_organisations(user)
	if not organisations:
		return "1 = 0"
	message = frappe.qb.DocType("LMS WhatsApp Message")
	return render_condition(message.organisation.isin(organisations))


def whatsapp_message_has_permission(doc, ptype="read", user=None) -> bool:
	"""The document counterpart of the outbox's list rule."""
	user = user or frappe.session.user
	if is_site_administrator(user):
		return True
	if "Moderator" in frappe.get_roles(user):
		return ptype in READ_PERMISSION_TYPES
	return (
		ptype in READ_PERMISSION_TYPES
		and bool(doc.get("organisation"))
		and doc.organisation in user_organisations(user)
	)


def nudge_query_conditions(user=None) -> str:
	"""A nudge list shows the caller the nudges of their own organisations only."""
	user = user or frappe.session.user
	if is_site_administrator(user) or "Moderator" in frappe.get_roles(user):
		return ""
	organisations = user_organisations(user)
	if not organisations:
		return "1 = 0"
	nudge = frappe.qb.DocType("LMS Nudge")
	return render_condition(nudge.organisation.isin(organisations))


def nudge_has_permission(doc, ptype="read", user=None) -> bool:
	"""A nudge records what the scheduler mailed: the people of its organisation read it.

	The site's own staff read every organisation's, because they run the schedules.
	Nobody else writes one by hand, so the roles hold the read right alone.
	"""
	user = user or frappe.session.user
	if is_site_administrator(user):
		return True
	if "Moderator" in frappe.get_roles(user):
		return ptype in READ_PERMISSION_TYPES
	return (
		ptype in READ_PERMISSION_TYPES
		and bool(doc.get("organisation"))
		and doc.organisation in user_organisations(user)
	)


def certificate_query_conditions(user=None) -> str:
	"""A certificate list shows the caller published certificates and, published
	or not, the certificates of the learners of their organisations.

	The counterpart of the certificate doctype's ``has_permission`` read branch,
	as SQL: the same rule every list of certificates is narrowed by, built with
	the query builder so a list of learners needs no hand-escaping.
	"""
	user = user or frappe.session.user
	roles = frappe.get_roles(user)
	if (
		is_site_administrator(user)
		or "Moderator" in roles
		or "Course Creator" in roles
		or "Batch Evaluator" in roles
	):
		return ""
	certificate = frappe.qb.DocType("LMS Certificate")
	learners = organisation_learners(user)
	if not learners:
		return render_condition(certificate.published == 1)
	# The certificates of the learners of the caller's organisation, published or not.
	return render_condition(Bracket((certificate.published == 1) | certificate.member.isin(learners)))
