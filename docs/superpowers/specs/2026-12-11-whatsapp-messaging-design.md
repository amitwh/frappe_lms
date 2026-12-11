# WhatsApp messaging: course notices, links and session reminders

*11-12-2026. Amit: "integrate whatsapp messaging in the app and deployment … we have already added the new
Whatsapp and telegram skill and mcp on ubs2 … the one on ubs2 is authenticated and connected". Scope, in his
words: "i only want to send generat course information and the links and automated reminders for sessions".
Sessions: "yes" to a session list on each course. The SJCPL courses start on 09/01/2027.*

## Intent

Half the SJCPL participants never receive mail: their company's gateway holds it. Amit reaches them by
WhatsApp today, by hand — typing a sign-in link into his phone for each person, and forwarding notices.
Every participant's number is now on their account (58 accounts, 11-12-2026), so the app can do three
things by itself, from his WhatsApp number:

1. send a notice he writes to everyone in a course;
2. send a sign-in link to one participant;
3. remind everyone in a course before each session, without anyone remembering to.

Success: a notice to 58 people is one action; nobody needs a link forwarded by hand; every reminder goes
out the evening before and the morning of the session.

## Approaches considered

**How the message leaves the app**

- **A. The linked-device gateway already in use** — `mcp-whatsapp-web` 1.4.2 (Baileys backend), run as an
  always-on service on ubs2 with its own link. **Chosen** (Amit named it). Free, available tonight, sender
  is his own number. Costs: it is not an official API — WhatsApp's terms bar automated and bulk sending and
  can ban the number — and the link ends if his phone stays offline for two weeks.
- **B. Meta WhatsApp Cloud API** — official. Needs a dedicated number, business verification, an approved
  template per message and payment per message, and days of lead time. Not now. The app side below puts the
  sending behind one function so this can be added without touching the rules, the outbox or the reminders.
- **C. A business-solution provider (Gupshup, AiSensy, Interakt)** — B with managed onboarding and a
  monthly fee.

**Where sessions live**

- **A. A session list on each course. Chosen.** Small; enrolments untouched; the reminder job reads it.
- **B. A batch per course using the app's batch timetable.** Rejected for now: it makes the 58 learners
  batch members and changes how they are enrolled.
- **C. Dates read from the lesson titles.** Rejected: titles are text for readers, not a schedule.

## Constraints

- The numbers on the accounts are `91` plus ten digits; the gateway takes `…@s.whatsapp.net`.
- A sign-in link is a live credential: it is never written to the outbox, a log or a mail, and the owner's
  standing copy is never added (as for the link mails).
- Fork rules: permission checks through `lms/lms/permissions.py`; mutating endpoints POST-only and the rest
  listed in `READ_ONLY_ENDPOINTS`; `__()` / `_()` on every line a user reads; frappe-ui controls; every new
  feature has a test that fails without it; long work on the scheduler.
- Wrapper rules (`~/apps/frappe_lms_16_custom/CLAUDE.md`): secrets only in Coolify env vars, never through
  `bench`; a push to `main` deploys hs, so back up first; `tests/test_*.sh` green before a push.
- All times IST; dates `DD/MM/YYYY`.

## Decided limits

Because the channel is unofficial and the number is Amit's, these are part of the build, not options:

| Limit | Value |
|---|---|
| Spacing between two messages | 10 seconds |
| Sending window for notices and reminders | 07:00–20:00 IST (the morning reminder goes at 08:00, before a 09:30 session) |
| Messages per day | 200 |
| Who may receive | an enabled account with a number, enrolled in the course the message is about, not opted out |
| Attempts per message | 3, at least 10 minutes apart |

A single sign-in link or a test message is sent at once, whatever the hour — a person sending one message
at 21:00 is normal behaviour. It still waits for the 10-second spacing.

## Design

### The sending function

`lms/lms/whatsapp_gateway.py`: `send_text(phone: str, text: str) -> str`, returning the gateway's message
id. It reads `frappe.conf.whatsapp_gateway_url` and `whatsapp_gateway_token`; with no URL the channel is
off. The gateway speaks MCP over Streamable HTTP at `/mcp`: `initialize`, `notifications/initialized`,
then `tools/call` of `send_message` with `recipient_jid = "<digits>@s.whatsapp.net"`. One dependency only,
`requests`, which Frappe already needs. A refusal or a timeout comes back as an error with the gateway's
own words; nothing is retried inside this function.

The gateway is `https://github.com/mario-andreschak/mcp-whatsapp-web` at commit `6b3fbb2` (version
1.4.2, the code linked on ubs2; a checkout is at `/mnt/dev/apps/mcp-whatsapp-web`). Its tools are
`send_message` (`recipient_jid`, `message`), `get_backend_status` and `check_auth_status`; its settings
are `TRANSPORT=http`, `MCP_HTTP_HOST`, `MCP_HTTP_PORT`, `WHATSAPP_BACKEND=baileys`,
`BAILEYS_SESSION_DIR` and `WHATSAPP_PAIRING_PHONE_NUMBER`.

### The outbox

A new doctype, `LMS WhatsApp Message`, one row per message to one person:

- `member`, `phone`, `kind` (Notice / Sign-in link / Session reminder / Test), `course`, `session_date`,
  `body` (Long Text; empty for a sign-in link), `status` (Queued / Sent / Not sent / Failed), `attempts`,
  `error`, `gateway_id`, `organisation`, `sent_on`, and the usual `owner`, `creation`, `modified`.

`Not sent` is a refusal by rule (no number, opted out, channel off, not a participant) and is written at
queue time so the sender sees the count. `Failed` is three attempts with an error.

### The flush job

A scheduler cron, every minute: take the oldest Queued rows and send them while all of these hold — inside
the sending window, 10 seconds since the last send, under 200 today (IST), at most six in one run. Two
runs may not overlap (one lock). A failed send puts the row back as Queued until the third attempt. With 58
recipients a notice is delivered in about ten minutes.

A row is checked again just before it is sent, because it may have waited hours: the recipient rule is
re-run (an opt-out in the meantime ends it as `Not sent`), and a session reminder is ended the same way
when its course no longer holds a session on that date starting at that time, or when that session has
already started. A Queued row is never left behind: outside the window it waits, and anything older than
a day is ended as `Not sent`.

### Recipient rule

`whatsapp_recipient(member, course=None, organisation=None)` returns the number to use or the reason there
is none. The rule is one function and every kind uses it, so no caller can widen it by accident.

### The three kinds

1. **Notice.** A button on the course dashboard, *Message participants*: one text (≤ 1,000 characters), a
   tick for *include the course link* (on), and the counts — how many will receive, how many are skipped and
   why. Confirming writes one Queued row per recipient (the text and the link in `body`) and an Activity Log
   line. Who may: whoever may modify the course (`can_modify_course`).
2. **Sign-in link.** An action on the members screen next to *Copy sign-in link*: *Send sign-in link on
   WhatsApp*. It issues a fresh link exactly as `get_member_sign_in_link` does, builds the same message
   `get_member_whatsapp_link` prepares for the hand-off, and sends it inside the request through the same
   spacing rule. The outbox row has no body; the Activity Log line says a link was sent, not what it was.
   Who may: the same as today's members screen actions.
3. **Session reminder.** A scheduler job at each course's two reminder times (default 18:00 and 08:00):
   at the first, every session dated tomorrow; at the second, every session dated today. One Queued row
   per (session, participant, reminder) — a row that already exists is not written twice. The text names
   the course, the session, the date, the time in IST, the mode or venue, and links the session's lesson
   when it has one, else the course. A session added after the first time gets only the second reminder.

Every message ends with one line: `Sent by {app name} for {course title}. Reply STOP to stop these
messages.` A reply lands in Amit's own WhatsApp, on his phone; the app does not read it, and he ticks the
opt-out for that person.

A test message is one more function, `send_test_message(member)`, kind `Test`, sent at once. In this build
it has no button: it is run from a one-off script in the backend container, as the runbook says, and the
first use on ubs2 is a message to Amit's own account.

### Sessions on a course

- A child doctype `LMS Course Session` (on `LMS Course`, field `sessions`): `session_date` (Date, required),
  `start_time` and `end_time` (Time), `title` (Data, required), `code` (Data, e.g. `S3` or `M2-W`),
  `mode` (Select: Online / Offline), `venue` (Data: room or meeting link), `lesson` (Link to a Course
  Lesson of this course, optional).
- Two Time fields on the course, `session_reminder_evening` (18:00) and `session_reminder_morning`
  (08:00); an empty one switches that reminder off for the course.
- In the course editor's Settings tab: a list where a course author adds, edits, removes and reorders
  sessions. The course document is saved the way its other settings are.
- Learners do not see the list on their side in this build.

### Opt-out

A check field on the User, `whatsapp_opt_out`, through `lms/install_data/custom_field.json` and a patch in
`lms/patches/v16_0/` so existing sites get it. The members screen shows it as a toggle, and the recipient
rule honours it. Replies are not read in this build, so stopping is by that toggle.

### Permissions

| Action | Who |
|---|---|
| Send a notice | `can_modify_course(course)` |
| Send a sign-in link, change the opt-out | the members screen's own rule (`_may_manage`, `_require_member`) |
| Edit sessions and reminder times | whoever may save the course |
| Flush, reminders | the scheduler as Administrator, with no request |
| A learner | refused on every action above, even for their own course |

### Deployment

In the wrapper (`~/apps/frappe_lms_16_custom`):

- A compose service `whatsapp-gateway`: an image built from the gateway's public repository at one pinned
  commit (`ARG WHATSAPP_GATEWAY_REV`, listed in `scripts/check_pins.py`), run with `TRANSPORT=http`,
  `WHATSAPP_BACKEND=baileys` and its sign-in folder on a named volume. It joins only the compose-internal
  `cilms` network and publishes no port; the backend reaches it by service name. The token from the
  previous section is checked by a small proxy in front of it, so the gateway's endpoint is not open to
  anything that joins that network.
- `scripts/configure-bench.sh` writes `whatsapp_gateway_url` and the token (through `frappe … set-config`,
  never `bench`) from two Coolify env vars.
- Linking, once: set `WHATSAPP_PAIRING_PHONE_NUMBER` to Amit's number for the first start; the gateway
  prints a pairing code to its log and he enters it on the phone under Linked devices. This is a new
  linked device — the session inside the Claude profiles on ubs2 is never copied.
- The smoke gains two checks: the gateway answers `initialize`, and its status reports a linked account.
- The runbook gains the section: link, rotate, read the outbox, switch the channel off.

ubs2 first (the customer estate); hs gets it afterwards. Each LMS deploy restarts the gateway, which
reconnects by itself.

### Seeding the two SJCPL courses

Each timetable lesson carries a table, *Sections in date order* (Date, Day, Section, Session, Mode, Time
(IST)). Every dated row becomes one session: date, title from the section's chapter title without its
date, code, mode, start and end time, and the chapter's lesson. A one-off script, run once on ubs2 and kept
with the other tools; it is not a patch.

The dates move 28 days so that the first Saturday is 09/01/2027. Two moved dates fall on days the current
timetable closes — the sessions of 06/02/2027 land on 06/03/2027 (Maha Shivaratri) and those of 03/04/2027
on 01/05/2027 (Maharashtra Day). The script seeds them as they fall and lists them; Amit settles those two
Saturdays in the editor. Reminders go only for sessions that exist on the day.

## Non-goals

Telegram; reading replies; pictures and documents; showing sessions to learners; mailing the reminders;
the official WhatsApp API; any estate but ubs2 now; a date for CQMP Section 0 (it has no live session).

## Anti-goals

A message to a number that is not on a participant's account. A sign-in link in any stored text. More than
the decided limits. A reminder for a session that was moved or removed. A learner able to send anything.

## Left to the builder

- The client's handling of the gateway's answers (JSON or an event stream) and its exact timeout — read
  the gateway's own code and tests at the pinned commit and follow them.
- How the flush job keeps two runs apart and how the 10-second spacing is stored.
- The wording of the texts, inside the content given above.
- The layout of the sessions list, the notice dialog and the member action inside frappe-ui.
- The gateway image's base and build steps; the proxy that checks the token.

## Verification

- Python tests: the recipient rule (each refusal), the flush job (window, spacing, daily cap, six per run,
  attempts, no overlap), reminder selection and the no-twice rule, the permission table above, the client
  against a stub server, a sign-in link never reaching `body`, POST-only.
- Frontend tests: the sessions list, the notice dialog's counts, the member action.
- On the test bench, in a real browser, against a stub gateway: a notice to three learners, a sign-in link
  to one, a reminder for a session dated tomorrow; a learner refused on each action.
- On ubs2, after the deploy: a test message to Amit's own number, then one sign-in link to himself; then
  the seeding, with its list of the two holiday dates read back.
