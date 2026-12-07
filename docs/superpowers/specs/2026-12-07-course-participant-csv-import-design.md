# Design: Bulk course participants via CSV import (create + enroll)

Date: 2026-12-07 · Branch: `cilms/customizations` · Status: approved (design settled in conversation; Amit picked create-and-enroll)

## Intent and why

Organisation admins have participant lists as spreadsheets (contact exports: email, name, phone…).
Today the Enroll dialog only accepts emails of people who already have platform accounts; unknown
emails fail per-row with "No user found". The import must add participants to a course by uploading
a CSV, **creating accounts** for first-timers, putting them in the course's organisation, enrolling
them, and emailing each one a set-your-password link.

## Goals

- Upload a CSV file in the existing Enroll form (course page → Enroll) alongside search/paste.
- Unknown emails: create `Website User` + `LMS Organisation Member` (Learner) in the course's org
  + `LMS Enrollment` — atomically per row (existing per-row savepoint pattern).
- Per-row preview before confirm (reuses the preview table): `will_create`, existing, disabled,
  invalid email, refused.
- Org scoping exactly as today: org admins only into their own org's course/people.
- Per-row result summary after import (added / created / failed rows stay visible).

## Non-goals

- Batch (cohort) enrollment CSV — possible follow-up, siblings untouched this round.
- Frappe `Contact` doctype — not part of course membership; "contacts" here means people/learners.
- Editing users, roles other than Learner, or paid-certificate/payment columns via CSV.

## Anti-goals

- No user creation for callers without org power: a plain course author importing strangers must
  keep today's skip-with-error behavior (no arbitrary account creation).
- No silent partial success: failed rows surface in UI and result dict.

## Constraints

- Reuse `can_enroll_others` + per-member gates; `organisation` on enrollment stays server-stamped.
- Cap 500 rows/file (raise over paste's 50); ignore unknown columns; accept `name` alias for
  `full_name`; `email` required; header row required.
- CSV parsed server-side (Python `csv` module); frontend posts file text, not a File doctype doc.
- Welcome email with set-password link goes through the fork's editable mail-template system
  (new "participant invited" notification type).

## Approaches considered

1. **Dedicated server-side CSV endpoints (chosen)** — `preview_course_participants_csv` /
   `import_course_participants_csv` parse rows then feed the existing preview/enroll pipeline.
   Python csv handles quoting robustly; one permission gate; testable end-to-end.
2. Client-side parse + extend `enroll_students_in_course` with `create_missing` flag — rejected:
   browser CSV parsing is fragile (quoted commas), validation duplicated in two layers, and
   mutating the existing endpoint's contract risks the paste flow.
3. Desk Data Import — rejected: no user creation, no org scoping, separate UI away from the course.

## Decided

- New whitelisted methods take `(course, csv_content)` strings; row cap 500; ~1 MB body cap.
- Create branch only when caller passes `can_manage_organisation` for the course's org; derived
  from `sign_up`'s user-creation pattern (`lms/lms/user.py:39-99`).
- Frontend: file input in `EnrollStudentsForm` step 1 → same preview table → same confirm path;
  new `will_create` status badge in `EnrollStudentTable`.
- **CSV template**: a "Download template" button beside the file input generates a small CSV blob
  client-side — header `email,full_name` plus two sample rows — so admins see the expected shape.

## Left to builder

- Exact template slug/subject wording in the mail-template system; UI microcopy; test fixtures
  (follow `test_helpers.py`, create users the tests act as).
