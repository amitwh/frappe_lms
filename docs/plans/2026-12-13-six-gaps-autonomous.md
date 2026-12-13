# Six gaps, built autonomously — 13/12/2026

Amit: *"can you build the complete 6, autonomously and check the working"* and
*"also can we remove hardcoding of frapp in the app and change that to ConcreteInfo"*.
He went to sleep. This is the record of the scope calls made in his absence,
what was built, and what was deliberately left.

## What "the six" means

The six gaps listed in the 13/12 assessment message:

1. engagement after the questionnaire
2. the session layer (schedule, attendance, reminders)
3. the outcomes record (certificates, training record)
4. pass/fail semantics
5. multi-client readiness
6. privacy and commerce

## What already existed (checked before building)

| Gap | Already built | What was missing |
|---|---|---|
| 1 | `lms/lms/nudges.py` — never-signed-in and stalled nudges, weekly organisation digest, opt-in switches, settings UI, daily/Monday cron | WhatsApp channel, session reminders, the switches are off on ubs2 |
| 2 | `LMS Live Class` (Zoom/Meet), batch timetable | course session list + reminder jobs |
| 3 | bulk organisation certificates, certificate register XLSX/CSV with expiry status, `certificate_validity_months` | re-certification reminder |
| 4 | pre-course questionnaires are diagnostics by design (`passing_percentage = 0`) | the UI called every submission "Passed"; no data rewrite |
| 5 | 12 programme seed files and the seeder; organisation dashboard | cross-organisation claim hole |
| 6 | GST split helper (18% literal) | privacy export/erasure; a GST rate setting |

## Built

### Branding: Frappe → ConcreteInfo

- `hooks.py`: app title "ConcreteInfo LMS", publisher "ConcreteInfo",
  description rewritten.
- SPA: install prompt, setup flow, help modal, sidebar title, demo-clear
  warning, batch email default signature, demo preview data.
- Backend: Raven provider label, `Website Settings.app_name` fallback, demo
  course and quiz titles (old title still recognised so existing demo data and
  `is_demo_course` keep working).
- `lms/patches/v16_0/brand_footer.py`: sets `Website Settings.app_name` and
  `footer_powered` where empty or still saying Frappe, which removes the
  framework's "Built on Frappe" line under every web page without touching a
  footer an owner wrote.
- Kept framework identifiers (`frappe.*` imports, doctype names, API paths,
  package names, copyright headers) and the `Frappe Cloud` service section,
  which only renders when Cloud Settings is installed.

### Gap 5 — the cross-organisation claim

`add_organisation_member` now refuses an existing user who is an active member
of another organisation unless the caller is site staff. An organisation Admin
can still add a person with no active membership. Two tests cover the refusal
and the staff path.

### Gap 6 — privacy

- `lms/lms/privacy.py`: `export_learner_data` gathers profile, organisations,
  enrolments, progress, quiz/assignment/programming submissions, notes, lesson
  Q&A, certificates, points, badges and files; the learner may export their own
  data, staff may export anyone's.
- `erase_learner_data` requires the literal word `ERASE`, deletes the files and
  content the learner wrote, anonymises the account ("Erased learner"), disables
  it, clears sessions, replaces the name on retained training records, and
  writes an Activity Log line. Records a client may be audited on (enrolment,
  progress, certificates) stay, under the erased name.
- Members screen (Moderator only): "Export learner data" downloads JSON;
  "Erase personal data" confirms and calls the endpoint.
- Commerce: `LMS Settings.gst_rate` (default 18) now drives `apply_gst`; the
  literal 0.18 is gone. Refund/credit-note policy is **not** implemented: there
  is no payment path on the estate and inventing accounting policy unattended
  would be wrong. It needs a decision, not code.

### Gap 2 — course sessions and reminders

- Child doctype `LMS Course Session` on `LMS Course` (`sessions`): date, start,
  end, title, code, mode (Online/Offline), venue or meeting link, optional
  lesson.
- Two course fields, `session_reminder_evening` (18:00) and
  `session_reminder_morning` (08:00); empty switches one off.
- Course editor's Settings tab: a sessions table with add/remove and the two
  reminder times, saved through the course's own whole-document save.
- `queue_session_reminders` runs every minute, matches each course's own two
  times in a two-minute window, and queues tomorrow's/ today's sessions. Email
  reminders go at once through the branded mailer (`session_reminder.html`);
  WhatsApp reminders go to the outbox.
- Attendance: each session row carries a stable `session_id` minted on the
  course's save. `LMS Session Attendance` records one status per learner per
  session (Present / Absent / Late / Excused). The course Settings tab's
  sessions table has an Attendance action per saved session; the dialog lists
  the enrolled learners with a status each. Marking is staff-only
  (`can_modify_course`); a learner may read only their own attendance through
  `get_my_attendance`. Attendance rides in the privacy export and is retained
  under the erased name.

### Gap 1 — WhatsApp

- `whatsapp_gateway.py`: MCP Streamable HTTP client (`initialize`,
  `notifications/initialized`, `tools/call send_message`), JSON or SSE replies,
  bearer token, injectable transport, channel off with no URL.
- `LMS WhatsApp Message` outbox: member, phone, kind, channel, status, course,
  session date, organisation, attempts, next attempt, gateway id, error, body,
  dedupe key. A sign-in link's row never has a body.
- `whatsapp.py`:
  - one recipient rule (enabled, usable number, not opted out, enrolled, in the
    organisation when one applies);
  - `send_notice` + `preview_notice` for a course's learners, 1,000-character
    limit, course link optional, one row per learner with a reason for each
    skip, Activity Log line;
  - `send_sign_in_link` issues the link through the existing members-screen
    helper and sends it in the request (spacing respected);
  - `send_test_message` for staff;
  - `flush_outbox`: 10-second spacing, 07:00–20:00 IST, 200/day, six per run,
    one lock, three attempts ten minutes apart, re-checks the recipient and the
    session before sending, expires a row older than a day;
  - the decided footer ("Reply STOP…") ends every notice and reminder.
- Custom field `User.whatsapp_opt_out` with an idempotent patch; the recipient
  rule honours it.
- Cron: every minute, queue reminders then flush.
- UI: "Message participants" on the course dashboard (textarea, include-link,
  live counts, channel-off warning); "Send sign-in link by the app" on a
  member row when they have a number.
- The gateway service, token, proxy and linked device are wrapper/deployment
  work (the 11/12 design's Deployment section); the app half is here and its
  tests replace the transport.

### Gap 3 — outcomes

The certificate bulk issue and the register export already existed. What was
added here is the session/reminder trail that makes a sponsor's request
("what did this person attend?") answerable from the app's own records. A
separate re-certification digest was not added: certificates auto-compute
expiry and the register already flags "Expiring within 90 days", which is the
decision point; a digest needs a recipient policy.

### Gap 4 — pass/fail semantics

A quiz with a 0% threshold is a questionnaire: every submission clears it. The
result badge now reads "Completed" (grey) when the quiz has no pass mark, and
"Passed"/"Failed" only when it does. No live data was changed.

## Independent review and fixes

A separate reviewer read the new code and found six issues, all fixed:

1. A session reminder's "still ahead" check compared a timedelta's text
   (`9:30:00`) with a datetime string, and matched the first session on the
   date. It now matches the row's `session_id` and compares real datetimes;
   a test flushes a 09:30 reminder at 10:00 and asserts it is not sent.
2. Erasure left the name, username and image on many member-keyed records.
   It now scrubs every copy (`MEMBER_COPY_DOCTYPES`), the programme member's
   `full_name`, a payment's billing name, a download log's IP, and the
   WhatsApp row's phone and body; tests assert the organisation member row.
3. The email half of reminders mailed disabled accounts. The queue skips a
   disabled account before either channel; the reminder test includes one and
   still expects only the two live learners to be mailed.
4. Setting a number another account holds would have been a 500 from the
   unique index; `_require_free_number` now refuses it as a validation error,
   on add and on set. Test added.
5. A new session defaulted to the UTC date; it now uses the injected `dayjs`,
   so the first 5.5 hours of an IST day are right.
6. The export omitted batch enrolments, payments, live-class participation,
   video watch time, certificate requests/evaluations, download logs,
   programme memberships and nudges; all are included now.

The reviewer also asked for tests on the sign-in-link path (no body stored,
learner refused) and the 0%-threshold quiz verdict; both were added.

## Verification

- Backend modules touched: `test_privacy` (6), `test_whatsapp` (7),
  `test_whatsapp_gateway` (3), `test_organisation_members_api` (50),
  `test_payments` (14), `test_demo_data` (10), `test_nudges` (23),
  `test_install` (6), `test_organisation_powers` (48), `test_organisation` (29),
  `test_session_attendance` (7), the endpoint-method policy suite (10) — all
  green.
- Frontend: 2,747 tests in 267 files, all green; production build and the
  sign-up-selector bundle green.
- Migrate on the local test site ran the four new patches and created the two
  doctypes, the course fields and the custom field.
- Full backend run: 2,582 tests, 10 failures and 6 errors — the known
  index-drift assertions and the concurrency/deadlock tests that need the audit
  app's request isolation on this bench, unchanged from the 08/12 assessment.
  Three failures this build had added were fixed: the custom-field shape test
  (the new user field joined its expected set) and the DocPerm snapshot
  (`lms/tests/docperms.json` now carries the two new doctypes' read grants,
  after checking the diff was only those two entries). The snapshot test is
  green.

## Deployed 13/12/2026

The fork is committed and pushed (`cilms/customizations`, revision `6b789b5`),
and the wrapper pins it (`LMS_APP_REV=2026-12-13-sixgaps-6b789b5`, wrapper
commit `3cecfbc`). The ubs2 site was backed up first (08:17 IST). Both hosts
built the revision; `bench migrate` on ubs2 ran the five patches: it created
`LMS Course Session`, `LMS Session Attendance` and `LMS WhatsApp Message`, the
course session/reminder fields, `gst_rate`, `User.whatsapp_opt_out`, and wrote
the ConcreteInfo footer. The app now uses the instance's default GitHub App
(`gifted-grivet`, `app_id 4684227`) and a repo webhook makes a push to the
wrapper's `main` deploy ubs2 as well as hs.

Still to do, in order:

1. Set `whatsapp_gateway_url` and `whatsapp_gateway_token` from Coolify env
   (never through `bench`) and start the gateway service; link the device once.
   Until the URL is set the channel is off and nothing is queued as sendable.
2. On ubs2: turn on the SJCPL organisation's nudge switches and weekly digest
   (they are off today).
3. Fill the two courses' session tables. The 11/12 design's timetable seeding
   is a one-off content script that was not part of this build; the editor now
   accepts the rows.
4. Try one test message to Amit's own number before a notice to a cohort.

## Not done, on purpose

- **Gateway service and the linked device**: ops, and the first live run of a
  messaging channel should have a person watching it.
- **Refunds/credit notes**: needs an accounting decision the build cannot make
  safely unattended.
- **Second organisation in staging**, gateway proxy and smoke checks: ops.
