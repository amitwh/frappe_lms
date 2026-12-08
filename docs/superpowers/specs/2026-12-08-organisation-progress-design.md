# Organisation progress, nudges and certificate records — design, 08/12/2026

Approved in principle on 08/12/2026 ("add and fix all as per your recommendation"). The choices
below are the builder's, made to be corrected.

## Why

The first client cohort (67 members, 2 courses) is being run by hand: 24 people have never signed
in, each link is copied and sent one at a time, and the sponsor's question ("where is each of my
people?") can only be answered course by course. The fork already has a per-course dashboard with
manual reminders and manual certificate issue (`lms/lms/dashboard/course.py`). What is missing is
the view across an organisation's courses, the same nudges on a schedule, and certificates with an
expiry rule and a record a client can file.

## Goals, non-goals

- Goals: one organisation page with every member against every course; exports of that grid and of
  the certificates; scheduled nudges for people who never sign in or stop; a validity rule for
  certificates and a bulk issue; a WhatsApp hand-off for the sign-in link.
- Non-goals: sending WhatsApp automatically (the estate has no WhatsApp Business API; the product
  prepares the message and a person presses send); a second sign-in method; changing the rule that
  a person may belong to two organisations (tested, deliberate; left as it is).

## Decisions

1. **Nudges are opt-in per organisation.** Nothing is mailed on deploy. An organisation's Admin
   switches each nudge on.
2. **A nudge never overwrites a live sign-in link.** The same rule as the failed-sign-in help: if
   the account holds an unexpired setup link, the never-signed-in nudge is a mail without a link.
3. **Every nudge is a row** (`LMS Nudge`), which gives the interval, the "last nudged" column and a
   record of what was sent to whom.
4. **Certificate expiry comes from the course** (`certificate_validity_months`, 0 = no expiry) and is
   filled in at issue only when no date was given by hand.
5. **Exports reuse the course dashboard's file mechanism** (`send_analytics`); CSV is added for both
   exports because a sponsor's HR often wants a plain sheet.
6. **The owner is not copied on mails that carry a setup link** (the invitation now carries one;
   the password-reset mail was already excepted).

## Backend contracts

### `lms/lms/dashboard/organisation.py`

Access for all three: the caller is a Moderator, or an Admin or Supervisor of the organisation
(the same readers as `get_organisation_members`); anyone else is refused.

```
get_organisation_dashboard(organisation) -> {
  organisation, organisation_name,
  members: {total, signed_in, never_signed_in, active_7d, stalled, completed, certified},
  courses: [{name, title, enrolled, started, completed, certified, total_lessons}],
  certificates: {valid, expiring_90d, expired},
  nudges: {never_signed_in, after_days, stalled, interval_days, weekly_digest}
}
```

- members: active membership rows of the organisation (every role, as on the members screen).
- stalled: signed in, enrolled in at least one of the organisation's courses, last active more than
  14 days ago (`INACTIVE_AFTER_DAYS`) and not finished with every enrolled course.
- certificates: of the organisation, by `expiry_date`: expired, expiring within 90 days, valid.

```
get_organisation_progress(organisation, course=None, stage=None, search=None,
                          start=0, page_length=50, order_by=None, order="asc") -> {
  total,
  courses: [course name, ...],
  rows: [{
    member, member_name, role, stage, last_login, last_active, last_nudge, mobile_no,
    progress: {<course>: {enrolled, lessons_completed, total_lessons, percent,
                         completed_on, certificate, certificate_expires}}
  }]
}
```

- stage, one per member: `never_signed_in` (no last sign-in), `stalled`, `not_started` (signed in,
  enrolled, no lesson done), `in_progress`, `completed` (every enrolled course done), `certified`.
- `order_by` is one of the fixed keys `member_name`, `last_login`, `last_active`, `last_nudge`,
  `progress:<course>`; anything else is refused. Paging as on the settings lists.

```
export_organisation_progress(organisation, course, stage, search, order_by, order,
                             file_format="xlsx" | "csv")
```
The grid of `get_organisation_progress` without the paging limit, one sheet.

### `lms/lms/organisation_certificates.py`

```
issue_organisation_certificates(organisation, course) POST -> {issued, skipped}
export_organisation_records(organisation, file_format="xlsx" | "csv")
```

- The issue runs the per-student issue (`issue_course_certificate`'s rules: certification enabled,
  every lesson done, no certificate yet, the caller may certify that learner) over the
  organisation's active members; a member who fails a rule is counted as skipped, never an error.
- The record has one row per certificate of the organisation: member, course, issue date, expiry
  date, status (Valid / Expiring within 90 days / Expired / No expiry), verification link.
- `LMS Course.certificate_validity_months` (Int, 0 = no expiry). Every path that inserts a
  certificate sets `expiry_date` from it when none is given. `expiry_date` before `issue_date` is
  refused.

### `lms/lms/nudges.py`

```
send_nudges()            daily, 10:00 IST (scheduler_events "cron")
send_weekly_digest()     Mondays, 09:30 IST (scheduler_events "cron")
set_organisation_nudges(organisation, nudge_never_signed_in, nudge_after_days,
                        nudge_stalled, nudge_interval_days, weekly_digest) POST -> the settings
```

- `LMS Organisation` gains: `nudge_never_signed_in` (Check, 0), `nudge_after_days` (Int, 2),
  `nudge_stalled` (Check, 0), `nudge_interval_days` (Int, 7), `weekly_digest` (Check, 0).
- `LMS Nudge`: organisation, member, kind (`Never signed in` / `Stalled`), course, sent_on, note.
- Never signed in: an active Learner on an enabled account with no sign-in, a member for
  `nudge_after_days` or more, no nudge of that kind in the last `nudge_interval_days`, and no
  sign-in-help mail in the last 15 minutes. With no live link: the setup mail with a link (the
  "Resend invite" text, no owner copy). With a live link: `sign_in_reminder`, no link.
- Stalled: a learner inactive for 14 days in one of the organisation's courses and not finished:
  the course reminder (`progress_reminder`), at most one per member and course per
  `nudge_interval_days`; the sender is the organisation.
- The digest goes to the organisation's active Admins: `get_organisation_dashboard` as a mail.
- A failure for one person is logged (`frappe.log_error`) and the job goes on.

### Members (`lms/lms/organisation_members.py`, `lms/lms/participant_import.py`)

- `get_organisation_members` rows gain `mobile_no` and `last_nudge`.
- `set_organisation_member_phone(organisation, member, phone)` POST: a Member or Supervisor may
  set it for their own people; a Moderator for anyone. 6 to 15 digits once spaces, dashes,
  brackets and a leading plus are removed.
- `whatsapp_link(member) -> {"link", "url"}` POST (the caller may manage the organisation): issues a
  sign-in link (the existing `get_member_sign_in_link`, with its Activity Log row) and returns it
  with `https://wa.me/<phone>?text=<message>`. The message: a greeting with the member's first
  name, the link, the day it stops working, and where to sign in.
- The CSV import takes an optional `phone` column, written to the new user's `mobile_no`.
- `send_participant_invitations` passes `copy_owner=False` on both branches.

## Frontend

- **Settings → Organisation progress** (new settings item next to Organisation): four KPI cards
  (members, never signed in, stalled, certificates valid / expiring); filters by course, stage and
  search; the member × course grid with sortable columns (name, last sign-in, last active, last
  nudge, one column per course) and paging; "Export" (grid, certificates) as xlsx or csv; "Issue
  certificates" on a course column; an "Automations" card with the four switches and the two day
  counts, saved through `set_organisation_nudges`.
- **Members screen**: the phone number under each name, a "Set phone" action, "Last nudged" beside
  the sign-in state, and for a member with a phone a "Send link on WhatsApp" action that opens the
  hand-off URL in a new tab.

## Left out on purpose

- Automatic WhatsApp (no business API on the estate).
- Expiring-certificate mails to learners (the dashboard flags them to the Admin first).
- The two-organisation membership rule (see non-goals).

## Added the same day: the session report of one training

Asked for at 10:02 on 08/12/2026: "per session involvement and completion report for people per
training". Read as: for one training — a course or a batch — every person against every session of
that training, with what they did in each and whether they finished; on screen and as a file.

### `lms/lms/dashboard/training_report.py`

```
get_training_report(training_type, training, search=None, start=0, page_length=100,
                    order_by=None, order="asc") -> {
  training, training_type ("course" | "batch"), title, total,
  sessions: [{key, kind ("lesson" | "live_class"), title, group, date, duration, ended}],
  courses: [{name, title}],
  rows: [{member, member_name, email, progress, attendance, certificates,
          sessions: {<session key>: {...involvement...}}}]
}
export_training_report(training_type, training, search, order_by, order, file_format)
```

- Access is the dashboard's own: the course dashboard's check for a course, the batch dashboard's
  check for a batch. The people are the ones that dashboard lists, so an organisation's Admin sees
  their own learners and nobody else's.
- Sessions of a course: its lessons in order, grouped by chapter. Sessions of a batch: its live
  classes by date, then every lesson of each of its courses.
- Involvement in a lesson: complete, in progress or not started, when it was last changed, the
  minutes of video watched, and the result of any quiz, assignment or exercise in it. Involvement in
  a live class: attended (minutes), absent, or not yet held.
- Completion per person: the course figures of the progress grid (lessons done, percent, completed
  on, certificate); for a batch one of those per course, plus sessions held and attended.
- The file has one column per session with a short mark, then the completion columns.
- Left out on purpose: driving the sessions from the batch timetable, and the login-session view of
  the audit page, which already covers who signed in when.

## Decisions made while building (08-12-2026, corrected by a real-browser rehearsal)

- **A seventh stage, `not_enrolled`.** An Admin or Supervisor enrolled in none of the organisation's
  courses stood under "In progress" at 0%. They are "Not enrolled" now.
- **Settings opens for an organisation's own Admin or Supervisor**, with exactly two items
  (Organisation, Organisation progress). Until then the dialog was a Moderators' one, so the people
  the two screens were built for had no way in. The session carries `is_organisation_admin` and
  `is_organisation_supervisor` for it; the dialog does not ask for the site's settings document in
  their name.
- **The session report has two more doors**: beside Export analytics on a course's dashboard and on a
  batch's dashboard. A course's instructors reach it without an organisation role, and a batch had no
  other way to its report.
- **The progress page has the widest dialog (7xl)**, a member column with a floor that stays pinned
  while the grid scrolls, and course columns wide enough for a title beside two actions.
- **Readers take both methods**, as the fork's other readers do: every settings screen asks with a
  POST, and GET-only readers answered 403 to the page built on them.
- **Sorting by role and by stage** is accepted; the stage follows the order the stages are judged in.
- **A learner of an organisation is not its staff.** `user_organisations` counts Admin and Supervisor
  memberships only. It counted a Learner's membership too, which let any learner read the course and
  batch dashboards over HTTP (student lists with addresses). The rehearsal found it because it called
  the new screens as a plain learner; `lms/tests/security/test_learner_has_no_staff_reach.py` holds it.
- **The WhatsApp message is plain text** (no HTML escaping), and its day uses the framework's
  `dd/mm/yyyy` tokens: a capital `DD` is the day of the year.
- **The digest links to `…/lms#settings/organisation-progress`**, the address the settings dialog
  answers; there is no route for it.
- **The certificate records carry the verification code in a column of its own**; the link beside it
  opens the public verify page, where the code is typed.
