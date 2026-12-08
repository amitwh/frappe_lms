# ConcreteInfo LMS — assessment, 08/12/2026

Scope: the fork `cilms/customizations` (140 commits over upstream v16.6.0), the distribution repo
`frappe_lms_16_custom`, and the live estate ubs2 (`lms.concreteinfo.online`, the one with a paying
customer). Written overnight on 07–08/12/2026. hs (`cilms.concreteinfo.co.in`) was read but not
changed.

Each statement says how it is known: **live** (read from the running estate, counts only), **code**
(read in the repository), **test** (a test was run), **browser** (seen in a real browser against the
local test site), or **review** (reported by a reviewer and not re-read line by line — a lead).

## 1. What matters most

| # | Finding | Known by | State |
|---|---|---|---|
| 1 | **41% of the first cohort never signed in.** 27 of 66 enrolled learners have never logged in; they type passwords, fail, and had no way in. | live | Path built tonight; 25 of them still need a link by hand (§8) |
| 2 | **Two organisation-member write endpoints accepted GET**, so a cross-site link opened by an organisation admin could deactivate memberships or add a member (CSRF). Nothing runs the test suite on a push to the fork's branch, so nobody saw it. | test, code | Fixed and tested |
| 3 | **The audit trail recorded the proxy's own address as the learner's for 45% of sign-ins.** | live, code | Fixed in the proxy settings |
| 4 | **Backups sit on the same disk as the site.** No off-site copy and no restore drill since 02/12. | live | Wrong as written — corrected the same day (§7): a 6-hourly copy to the hs machine has existed since 05/12, and the LMS was restored from it on 08/12 |
| 5 | **Three mails were stuck in permanent Error**, and no mail had gone through the queue since the 23:36 deploy on 07/12, so the owner-copy fix was unproven on live. | live | Open — resend after checking |
| 6 | **The server test suite fails at the deployed revision**: 29 failing methods, most of them stale tests or tests that need the audit app installed; nobody sees them. | test | 10 repaired tonight, 19 left (§5) |
| 7 | **No inactive-learner automation.** Reminders are one student per click; the digest template has no caller. | code, review | Open — the next value-add (§6) |
| 8 | **Switching the API namespace on would have broken every signed-in call of the app.** Found only in a browser rehearsal: the smoke checks and the unit tests both passed. | browser | Fixed before it reached anyone (§3) |

## 2. The live estate (ubs2), 00:40 IST

| Measure | Value |
|---|---|
| Enrolled | 66 (48 CCQS, 18 CQMP) |
| Never signed in | 27 (15 of 37 Gmail, 12 of 31 `@sjcpl.in`) |
| Pre-course questionnaire submitted | 35 (53%): CCQS 23 of 48, CQMP 12 of 18 |
| Certificates, batches, payments, programmes, media assets | 0 |
| Learner questions asked / answered | 1 / 0 |
| Failed sign-in attempts / people | 101 / 31 (22 of them got in later) |
| Sign-in attempts by device (fail / ok) | Android 74 / 39, iOS 17 / 23, Windows 12 / 43 |
| Mail since 07/12 10:00 | 263 sent, 3 in Error |
| Errors since 07/12 10:00 | 95: 59 throttle (fixed), 16 sender refused (fixed), 11 mail failures of the owner-copy bug (last at 22:18; the fix went live 23:36) |
| Scheduled jobs since 07/12 | 417 complete, none failed |

Reading: the product is being used as "enrol, then answer a questionnaire". Everything the fork
built for the later journey — video, documents, batches, certificates, points, analytics — has never
run against this customer. iOS is not the problem: every iOS user eventually signed in, and Android
fails more.

**The Administrator password has not diverged.** The in-container smoke login succeeded at 23:36 on
07/12; only the workstation file `~/.concreteinfo-cilms-admin` no longer matches. Re-record it.

## 3. Sign-in failures: diagnosis and what was done

Three causes, none of them a framework bug.

1. **Setup never completed.** Invitations went out without a setup link (fixed 07/12 23:36 for new
   mails); the "add member" screen still mailed "use Forgot Password" with no link.
2. **The audit trail's trusted-proxy list was IPv4-only** while the Docker network is dual-stack. When
   nginx reached the backend over IPv6 the resolver — correctly — ignored `X-Forwarded-For` from a
   peer it did not trust and stored the proxy's address: 97 of 215 rows, 24 people flipping between
   two addresses seconds apart. Reproduced by calling the resolver with both peers.
3. **The lock that bites is the audit trail's**: 5 failures per (email, IP) in 15 minutes locks for 15
   minutes. Those numbers are the `ci-audit-trail` standard and were left alone. The lock rarely
   fired only because cause 2 split each person's failures across two "addresses" — so fixing cause 2
   without a recovery path would have made sign-in harder.

### Changes made tonight

| Change | Where | Effect |
|---|---|---|
| Trust `fc00::/7` and `::1/128` | wrapper `compose.yaml`, and the env var on ubs2 | Audit rows name the learner, not the proxy |
| A completed password update ends the lock | wrapper, vendored audit trail | Someone who just set a new password is not still locked |
| The audit trail calls `after_login_locked` hooks; its refusal says why and how to get back in | wrapper, vendored audit trail | The app can react; the page shows a toast, not a bare "Too many requests" |
| Guided message on every failed password sign-in; a setup link is mailed only when the account holds none that is still valid (once per 15 min) | fork `lms/lms/sign_in.py` | Learners are told what to do; a link sent by WhatsApp is never killed by an automatic mail |
| Sign-in policy as a patch: 3-day setup links, 20 attempts per 60 s on Frappe's per-address tracker; only off the stock values | fork `lms/patches/v16_0/sign_in_policy.py` | A new site, and hs, no longer carry the 20-minute trap |
| Members screen: "Signed in" column, "Never signed in" badge and filter, **Copy sign-in link** and **Resend invite**; welcome mail with a one-click link; both write endpoints POST-only | fork | The admin can unblock the 27 without a script; the CSRF hole is closed |
| Sorting on every grid: the audit page's four grids (server-side, with an email/status filter on login activity), every settings grid, and the main list pages | wrapper, fork | See §6 |
| The framework's name out of the SPA's requests: `/api/method/ci.<x>` and a matching CSRF header, behind a build switch (`VITE_API_NAMESPACE`) | wrapper, fork | Off unless `VITE_API_NAMESPACE` is set at build time; on for ubs2 since 03:07 (§8) |
| Smoke checks 8–13: proxy trust, audit list ordering, the API namespace (read, CSRF mapping on the alias and on the app's own methods), the sign-in message | wrapper `scripts/smoke.sh` | Each deploy proves the above |

### What only a real browser showed

The unit tests mock the browser's transport and the smoke checks speak curl, so three defects were
invisible to both and surfaced in a rehearsal on the local test site:

- The sign-in page printed the new guidance in its banner **and** opened a blocking dialog with the
  same text, because Frappe's page script shows every server message unless it is marked as a toast.
  Now a toast.
- With the API namespace on, **every call of the app's own methods failed the CSRF check**: the SPA
  renames the token header on all requests and the proxy mapped it back only on the alias. Now mapped
  on both.
- A settings column used a border colour the design system does not define (caught by the token test
  on the full run).

That rehearsal — development web server, a reverse proxy carrying the same rules, Chromium — is the
one piece of tonight's method worth keeping; the recipe is in the project memory.

Not done, needs a decision: enabling Frappe's built-in **email sign-in link** (System Settings →
`login_with_email_link`). It is a one-setting switch and would take passwords out of the path for
everyone whose mail arrives; it does nothing for a domain that blocks the site's mail.

## 4. Security and access

Read in code tonight:

- **Owner copy on mails that carry credentials.** `send_branded_mail` copies the owner on every mail.
  Mails that carry a one-click setup link (the CSV invitation since 07/12 23:36) put live credentials
  for the whole cohort in one mailbox. The new mails skip the copy (`copy_owner=False`); the
  invitation keeps today's rule until you decide.
- **An organisation Admin can add any existing site user to their organisation.** `add_organisation_member`
  checks that the user exists and is enabled, not that they are free to join; the insert then makes
  that person's tenant the newest membership. Harmless with one organisation, a tenant-isolation
  problem with the second client. The new sign-in-link endpoints do not have this hole: they require
  the person to be a member of the caller's organisation.
- **A sign-in link is a credential.** Whoever holds one sets that member's password. Copy link and
  Resend invite are the organisation Admin's and the Moderator's alone, each issued link is noted in
  the Activity Log, and each new link replaces the one before it.
- **Default seed password in the repository.** `lms/lms/superadmin.py` holds a default for the owner
  account. ubs2 overrides it with `SUPERADMIN_SEED_PASSWORD`, so it is not in use there; any estate
  that forgets the variable gets a password that is in a private repository.
- **Solid:** playback tokens, path containment, the upload pipelines, the organisation layer on
  enrolment and certificates, and the frozen guest surface all have tests and read soundly. The
  audit list ordering added tonight reaches the query only through a fixed list of column names
  (tested with a column name and an SQL fragment as input).

Reported by the review, to verify before quoting: the user directory is readable by any course author
(`search_users`); instructor HTML is served inline as `text/html` on the main origin; the programming
exercise runner defaults to an external endpoint and is not wired in.

## 5. Engineering health

- **No test runs on a push to `cilms/customizations`.** The workflows inherited from upstream trigger
  on pull requests, on upstream's branches, or on Frappe's infrastructure (`gh run list` on the fork
  shows no runs). Several would misfire in the fork: `patch.yml` on a pull request into the fork's
  branch, `build.yml` on any tag (it builds upstream's code), `vouch-check-pr.yml` auto-closes pull
  requests.
- **The server suite fails at the deployed revision** (dev bench, test site migrated first): main run
  2,340 tests, 24 failures, 8 errors, plus 3 index assertions. Tonight repaired 10 of the 29 failing
  methods: the 2 of the security baseline (the real defect in §1) and 8 that had been red since the
  owner-copy rule was added on 07/12. The 19 that remain are the concurrency tests (they need the
  audit app's request isolation, which the dev bench does not have installed) and index drift on the
  test site.
- **The local test site was two days behind the code** (missing fields and role options), which turned
  most of the suite red until it was migrated. Its database grant had also gone missing.
- **Frontend:** 2,581 tests in 255 files, all green, and the production build green with the namespace
  off and on.
- **No fork feature has a UI test.** 11 Playwright tests, all upstream flows.
- **Patches:** fork-added patches are idempotent and data-only; none rewrites learner data.
- **The vendored audit trail is a copy** of the `ci-audit-trail` skill's Frappe adapter. Four of
  tonight's changes are in that copy; they belong in the skill too.

## 6. Product gaps and value-adds, in order

Done tonight, in answer to "make the data grids sortable": the audit page (audit log, login activity,
alerts, my sessions — click a header for ascending, again for descending, a third time for the list's
own order; the order follows paging and the exports), every settings grid (server-ordered where the
list is paged, in the browser where every row is loaded), and the main list pages (quizzes, quiz
submissions, questions, assignments and their submissions, programming exercises and their
submissions, job applications, data imports).

For a provider selling technical training to companies:

1. **Get people in and moving** — never-signed-in nudges by mail and WhatsApp, a weekly digest for the
   organisation admin, reminders for those who started and stopped. Nothing automated exists.
2. **An organisation dashboard** — progress per member across all of the organisation's courses,
   exportable. An organisation Admin can already open the dashboard of each course the organisation
   owns (`lms/lms/dashboard/course.py:558`); what is missing is the one view across courses, which is
   what a sponsor asks for.
3. **Certificates and records as a workflow** — bulk issue, expiry and re-certification rules, a
   training-record export a client can file. Expiry is a hand-typed date today.
4. **Multi-client readiness** — the cross-organisation claim above, one programme as a reusable
   template (organisation + courses + import + invitations), and a second organisation in staging.
5. **Assessment depth** — pre/post gain per learner (the pre-course questionnaire is already there),
   numeric marking and rubrics for assignments, a working question bank.
6. **Live classes beyond Zoom and Google Meet** (Teams is what this customer's IT runs).
7. **Privacy** — export and erasure of a learner's data; India's DPDP rules make this a duty, and
   there is no path today.
8. **Commerce, if courses are ever sold directly** — refunds, an accounting invoice behind the GST
   print format, tax rates other than a flat 18%.

Domain ideas worth a conversation, not yet validated: a training-records matrix per client site for
their audits; the same records exposed to ConcreteInfo's other apps through the existing REST and MCP
channel; WhatsApp as a first-class delivery channel for links and reminders, since that is already
how this cohort is being unblocked.

## 7. Operations

- ubs2 is one machine shared with eleven other applications; the shared MariaDB is flagged public in
  Coolify (its port is published on the host — it did not answer on the site's public address from
  the LAN, but the host firewall should be confirmed from outside); the app has no Coolify health
  check (it shows `running:unknown`); memory limits are unset.
- **Correction (08/12/2026, 10:20 IST).** The paragraph this replaces said no off-site copy existed
  and called it the top operational risk. That repeated the LMS runbook's open gap from 02/12
  without checking it. In fact the estate has pulled the whole of ubs2 to the hs machine every six
  hours since 05/12 (`/mnt/backup/Backup_SW/OS/ci-ubs2`, Docker volumes by rsync plus a dump of the
  shared MariaDB, 12 generations), and the LMS's sites volume and database are in it. On 08/12 the
  LMS was rebuilt from the 05:30 generation in a scratch stack — files, database, boot, sign-in as
  Administrator, one read, one write, row counts equal to live — in 15 seconds; the drill is kept as
  `bin/lms-restore-drill.sh` in that repo. What remains open is real but smaller: hs itself has only
  its nightly on-host sets, and both machines stand in the same room.
- The nightly backup still writes next to the site (02:30 IST, 14 sets) and a manual set was taken
  before the deploy; one set was copied by hand to the operator's workstation
  (`~/backups/cilms-ubs2/`, owner-readable only).
- A diagnostic command printed the audit trail's chain-key variable into this session's output (the
  redaction filter did not cover `*_KEYS`). It was not used or repeated; rotate it if session
  transcripts are considered sensitive.
- hs still carries the 20-minute setup-link expiry, the GET-writable endpoints and the IPv4-only
  proxy trust until the wrapper branch is merged and deployed there (§8).

## 8. State at the end of the night (03:10 IST)

**Live on ubs2** (`lms.concreteinfo.online`): fork `01f264a7a` (13 commits over `f4469579d`), wrapper
`50dc73b` on the branch `ubs2/sign-in-recovery`. Two deploys: 02:49 with the API namespace off, 03:07
with it on. Each took ten minutes, the pre-deploy migration was clean, and the post-deployment smoke
is 13 of 13. Zero errors in the log since, all scheduled jobs complete, and the signed-in screens were
read in a real browser with every call answering.

- **The 25 who never signed in are one click away each.** Settings → Organisation → the switch
  "Never signed in: 25" → the row's Actions → Copy sign-in link → send it by WhatsApp. I did not
  issue a link or send a mail to any real learner: that is yours to do (or to order).
- **The API namespace is on for ubs2.** In the browser's network panel the framework's calls now read
  `/api/method/ci.client.get_list`, `ci.apps.get_apps` and so on, and the CSRF header goes out as
  `X-ci-CSRF-Token`. The app's own calls keep their `lms.` names (no framework name in them), and the
  original URLs still answer. Not covered: Frappe's own website pages (the sign-in page) still load
  the framework's scripts by name, and anything that builds a framework URL outside the SPA.
  To turn it off: clear `VITE_API_NAMESPACE` on the ubs2 application in Coolify and deploy.
- **What changed in Coolify on ubs2:** the application now tracks the wrapper branch
  `ubs2/sign-in-recovery` instead of `main`; `TRUSTED_PROXY_CIDRS` gained `::1/128` and `fc00::/7`;
  `VITE_API_NAMESPACE=ci` was set (build time).
- **hs is untouched** and still on the old code: 20-minute setup links, the GET-writable endpoints,
  the IPv4-only proxy trust. To bring it in line, in this order:
  1. Back up hs (runbook §3.4).
  2. `cd ~/apps/frappe_lms_16_custom && git checkout main && git merge --ff-only ubs2/sign-in-recovery`.
  3. On the hs application in Coolify set `TRUSTED_PROXY_CIDRS` to
     `127.0.0.0/8,::1/128,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,fc00::/7` if it holds its own value.
  4. Push `main` (hs deploys by webhook); check its smoke; then point the ubs2 application back to
     `main`. Until then a redeploy of ubs2 from `main` would put the old code back.
- **Rollback:** image rollback in Coolify (two images are kept), or clear `VITE_API_NAMESPACE` and
  deploy for the namespace alone. Data: backup sets on the host from 02:30, 02:37 and 02:56 on 08/12,
  and the 02:37 set in `~/backups/cilms-ubs2/20261208_023718-pre-deploy/` on the workstation.
- **Not done, by choice or for lack of a decision:** the three stuck mails; re-recording the
  Administrator password file; an automatic off-site backup and a restore drill; CI on the fork's
  branch; the owner copy on mails that carry a link; the cross-organisation claim; enabling Frappe's
  email sign-in link; the four audit-trail changes upstream in the `ci-audit-trail` skill.
- **Where everything is:** the fork (pushed); the wrapper branch (pushed; `main` unchanged); this
  document under `docs/assessments/`. The local test bench is running with the ERPNext local-test
  database and cache it shares (they were down since the reboot; starting them also made that stack
  healthy again).

## 9. Method and limits

- Live data was read as counts and de-identified summaries from inside the backend container; the
  only writes to the estate were the deploy itself, its backup, one environment variable, the
  application's branch, and the failed sign-ins the smoke check makes with a made-up address.
- The browser used for verification carries Amit's own signed-in sessions on both estates, so it was
  only pointed at signed-in pages for reading; every write was rehearsed on the local test site.
- Capability gaps (§6) come from a reviewer's pass over routes, doctypes and pages; the items in
  §1–5 marked code, test or browser were read, run or seen directly.
- Subagents ran on glm-5.3-flash under a cap of four, as asked; their work was reviewed line by line
  before it was committed, and two of their results were changed on review (a Request copy written to
  suit a test shim, and production code bent to keep four old assertions).

## 10. The same day, afternoon: what was built and what the rehearsal found (08-12-2026)

On "add and fix all as per your recommendation", and on a later request for a per-session involvement
and completion report per training.

**Learners.** At 09:35 the 14 Gmail learners who never signed in were each mailed a fresh setup link
through the product's own "Resend invite" (14 of 14 sent). The 10 on `@sjcpl.in` cannot be reached by
mail and hold no phone number in the LMS or in the customer's contact sheets; the members screen now
takes a phone number and prepares a WhatsApp message, so each is a number typed once and one tap.

**Built (fork `d057961bf`, wrapper `b0c3e75`):**

| What | Where it shows |
|---|---|
| The organisation's progress: every member against every course, counts, filters, sorting (name, role, stage, sign-in, activity, nudge, each course), paging, Excel and CSV exports, a bulk certificate issue per course | Settings → Organisation progress |
| The session report of one training: every person against every session (a course's lessons by chapter; a batch's live classes first), involvement in each, completion; export | From a course column of the progress page, and beside Export analytics on the course and batch dashboards |
| Certificates: an expiry taken from the course (`certificate_validity_months`), a bulk issue, a training-record export with the verification code in its own column | The progress page; the course record |
| Scheduled nudges (never signed in; stalled) and a weekly digest to the organisation's Admins — opt-in per organisation, nothing mailed until switched on | Settings → Organisation progress, "Automated nudges" |
| Phone numbers on members and the WhatsApp hand-off; an optional phone column in the CSV import | Settings → Organisation |
| Settings opens for an organisation's own Admin or Supervisor (two items only) | The user menu |
| CI on the fork's branch: Ruff, the frontend's tests and production build (blocking), the server suite (reporting) | `.github/workflows/cilms.yml` |

**What the rehearsal found (none of it visible to the unit tests):**

1. **A learner of an organisation could read the staff's records over HTTP** — the course dashboard and
   its student list, the batch dashboard and its student list (every fellow participant's name and
   email), and, once built, the organisation screens. The cause was one function at the root of the
   permission layer, `user_organisations`, which counted a Learner's membership as "belonging". It was
   live on ubs2 for every enrolled learner. Fixed at the root (`b95d368c2`); a new security test calls
   every staff read and write as a learner of the organisation.
2. The new readers were GET-only and the screens ask with POST: 403 on everything.
3. The nudge settings refused every save from a browser (day counts arrive as text).
4. The settings dialog asked for the site's settings document in the name of a person who may not read
   it; the member column of the grid collapsed to nothing; the digest linked to a route that does not
   exist; the WhatsApp message carried a wrong day ("345/12/2026") and HTML-escaped names.

**Tests at the end:** frontend 258 files, 2,626 tests; server suite 3,131 tests with the 19 known
failures (concurrency and index tests that need the audit app's site) and none new. CI on the pushed
head: Ruff and frontend green; the server suite reports 13 failures of the same concurrency family on
the clean runner.

**Method note.** Four backend tasks and two frontend tasks were built by subagents on the requested
small model, at most four at once, each in its own worktree with its own test site. Every result was
reviewed line by line and changed where it was wrong (three fixes in the first four). The defects that
mattered, items 1–4 above, were found only by calling the real request path as the wrong person and by
opening the pages in a browser; that rehearsal is now part of the recipe.
