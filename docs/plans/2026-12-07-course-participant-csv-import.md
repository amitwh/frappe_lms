# Course Participants CSV Import (create + enroll) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Organisation admins add participants to a course by uploading a CSV; unknown emails are created as users (Learner in the course's organisation), enrolled, and mailed an invitation.

**Architecture:** New server module `lms/lms/participant_import.py` (CSV parsing + preview + user creation) feeding the existing bulk-enrollment pipeline (`bulk_enrollment.py` preview/savepoint mechanics, `enroll_students_in_course` for the enroll phase). Frontend adds a CSV input + downloadable template to the existing Enroll form; no new UI framework.

**Tech Stack:** Frappe/Python (`csv` stdlib), Vue 3 + frappe-ui, Vitest; ruff.

**Spec:** `docs/superpowers/specs/2026-12-07-course-participant-csv-import-design.md`

## Global Constraints

- No `allow_guest=True` on any new endpoint (all authenticated, org-gated).
- User-readable strings wrapped `_()` in Python, `__()` in Vue.
- CSV: header row required, `email` required (per row), `full_name` optional with `name` accepted as alias, unknown columns ignored, cap **500 unique rows**, file cap **1,000,000 bytes**, utf-8 BOM tolerated, quoted fields via `csv.DictReader`.
- Payments, access windows and certificates are non-goals: CSV import uses `purchased_certificate` flag only, never payment args, never `access_until`.
- Creation branch only when `is_own_organisation_target(course)`; otherwise unknown emails behave exactly like today's paste flow (error row, nothing created).
- Existing code is only extended, not restructured: `bulk_enrollment.py` gains no new code; `api.py` gains 2 whitelisted functions; `get_preview`, `enroll_each`, `require_user`, `require_enroll_target`, `can_enroll_others`, `get_target_summary`, `parse_members` keep their current signatures (`lms/lms/bulk_enrollment.py:50,231,268,289,411,418,431`).
- Tests create the users they act as via `lms/lms/test_helpers.py` helpers (`BaseTestUtils`); never rely on `frappe@example.com`.
- Commit style: Conventional Commits (`feat(lms): ...`), each commit message ends with the line `Amit Haridas`.
- **Bench is not available on this machine.** Python verification = `ruff check <files>` + `python3 -m py_compile <files>`. Never claim python tests pass locally; the suite runs on bench/CI. Frontend verification = `cd frontend && yarn test` (vitest, runs locally).

## Review Focus

Failure modes the spec implies that a person uploading a real file will hit; each is pinned by the named test:

1. **Excel-exported CSV (utf-8 BOM)** — first header reads as `﻿email`, whole file rejected. Expect: BOM stripped, normal import. → Task 1 `test_parses_a_bom_prefixed_file`.
2. **Names containing commas/quotes** (`"Khan, Dr. Ravi"`) — naive split breaks rows. Expect: quoted fields parse, name intact. → Task 1 `test_parses_quoted_names`.
3. **File with 501 unique emails** — must refuse the whole call BEFORE any user creation/enrollment. → Task 1 `test_refuses_more_than_500_rows` + Task 2 `test_import_writes_nothing_when_cap_exceeded`.
4. **Email belongs to another organisation's existing user** — must be a refused row; no creation, no enrollment; message parity with paste flow ("You cannot enroll {0} in this course."). → Task 1 `test_preview_refuses_another_orgs_user` + Task 2 `test_import_refuses_another_orgs_user`.
5. **Creation fails mid-row** (e.g. membership row already exists) — the just-created User must roll back with the row; siblings unaffected. → Task 2 `test_a_failed_creation_rolls_back_the_whole_row`.

---

### Task 1: CSV parsing + preview endpoint

**Files:**
- Create: `lms/lms/participant_import.py`
- Modify: `lms/lms/api.py` (add one whitelisted function near the other bulk-enrollment endpoints, ~line 3908)
- Test: `lms/tests/api/test_csv_participant_import.py` (new)

**Interfaces:**
- Consumes: `require_enroll_target(doctype, docname)`, `get_preview(doctype, docname, members, purchased_certificate) -> {"rows": [...], **get_target_summary(...)}` and `get_target_summary(doctype, docname)` from `lms.lms.bulk_enrollment`; `is_own_organisation_target(batch_or_course, *, user=None) -> bool`, `administered_learners(user=None) -> list[str]`, `organisation_of(course) -> str` from `lms.lms.permissions` (permissions.py:2609, 2350, 2406).
- Produces (Tasks 2–4 rely on these exact names):
  - `MAX_CSV_PARTICIPANTS: int = 500`, `MAX_CSV_BYTES: int = 1_000_000`
  - `parse_participant_csv(csv_content: str) -> tuple[list[dict], list[dict]]` — participant dict `{"email": str, "full_name": str | None}`; error dict `{"row": int, "email": str, "error": str}` (row = 1-based data-row number, header excluded). Raises `frappe.ValidationError` (with translated message) on: oversize file, missing/oversize rows (`"A CSV can add at most {0} participants at a time. Split the file."`), missing `email` column (`"The CSV needs an email column."`).
  - `create_scope(course: str) -> str | None` — the organisation to create users into: `organisation_of(course)` when `is_own_organisation_target(course)`, else `None`.
  - `csv_preview(course: str, participants: list[dict], purchased_certificate: bool = False) -> dict` — `{"rows": [...], **get_target_summary("LMS Course", course)}`; each row matches the existing preview row shape (`{"member", "full_name", "user_image", "status", "linkable_payments"}`, bulk_enrollment.py:462-474) with two NEW statuses only this module emits: `"will_create"` (no User exists, caller may create: `full_name` comes from the CSV) and `"refused"` (User exists but is not the caller's org person). All other rows keep existing statuses (`ready`, `enrolled`, `disabled`, `upgrade`, `certificate_purchased`, `no_user`).
  - Whitelisted: `preview_course_participants_csv(course: str, csv_content: str, purchased_certificate: bool = False) -> dict` in `lms/lms/api.py`, plain `@frappe.whitelist()` (same style as `get_bulk_enrollment_preview`, api.py:3908).

**`csv_preview` algorithm** (the one non-obvious body; keep the rest thin):

```
scope = create_scope(course)
emails = [p["email"] for p in participants]
existing = {lower email -> user row}          # one query, User.name/enabled/full_name/user_image
mine    = set(administered_learners()) if scope else None
# rows whose user exists AND (scope is None OR lower(member) in mine):
#   delegate to get_preview("LMS Course", course, those_emails, purchased_certificate)
# every other participant row, in original order:
#   no user   + scope -> status "will_create", full_name from CSV, user_image None, linkable_payments []
#   no user   + no scope -> status "no_user"
#   user, not mine -> status "refused", full_name None (do NOT resolve another tenant's name)
# stitch delegated rows back into original order
```

- [ ] **Step 1: Write the failing tests** in `lms/tests/api/test_csv_participant_import.py`. Class `TestCsvParticipantImport(BaseTestUtils)` (import from `lms.lms.test_helpers`; mirror the setup style of `lms/tests/api/test_bulk_enrollment_api.py` — read its first ~40 lines and its `_create_user`/`_create_course`/`_as` usage). Setup: hash-suffixed admin with an Admin membership row (role `"Admin"`, `active=1`), an org, a course with `organisation` set straight via `frappe.db.set_value` (see `test_organisation_powers.py:_organisation_course`), a learner of the same org, a user of another org, a plain author (Course Creator, no org row). Tests:
  - `test_parses_header_email_and_name` — `email,full_name` → one participant; extra columns (`email,full_name,phone`) ignored.
  - `test_accepts_name_as_alias_for_full_name` — header `email,name`.
  - `test_parses_quoted_names` — `"Khan, Dr. Ravi"` survives intact.
  - `test_parses_a_bom_prefixed_file` — content prefixed `﻿`.
  - `test_reports_an_invalid_email_as_a_row_error` — row error has the row number; valid rows still returned.
  - `test_requires_an_email_column` — ValidationError "needs an email column".
  - `test_dedupes_emails_case_insensitively` — two rows differing in case → one participant.
  - `test_refuses_more_than_500_rows` — 501 unique → ValidationError, message mentions 500.
  - `test_refuses_an_oversize_file` — >1,000,000 bytes → ValidationError.
  - `test_preview_marks_unknown_emails_will_create_for_an_org_admin` — status `will_create`, full_name from CSV.
  - `test_preview_marks_unknown_emails_no_user_for_an_author` — author (no org): status `no_user`.
  - `test_preview_refuses_another_orgs_user` — existing user of another org → `refused`, `full_name` is None.
  - `test_preview_keeps_existing_statuses_for_own_people` — own learner → `ready`; already-enrolled → `enrolled`.
- [ ] **Step 2: Verify.** `python3 -m py_compile lms/lms/participant_import.py lms/tests/api/test_csv_participant_import.py` passes; `ruff check lms/lms/participant_import.py lms/tests/api/test_csv_participant_import.py lms/lms/api.py` clean. (Cannot run the suite locally — say so in the report.)
- [ ] **Step 3: Implement** `participant_import.py` and the whitelisted function in `api.py` per the interfaces above. CSV parsing: `csv.DictReader(io.StringIO(csv_content))`, normalize header keys with `.strip().lstrip("﻿").lower()`, accept `full_name` or `name`, `email` via `frappe.utils.validate_email_address(value)` (falsy → row error "Invalid email {0}.").
- [ ] **Step 4: Verify again** (Step 2's commands). Re-read your diff: no TODO/placeholder/mock markers.
- [ ] **Step 5: Commit**

```bash
git add lms/lms/participant_import.py lms/lms/api.py lms/tests/api/test_csv_participant_import.py
git commit -m "feat(lms): CSV participant import — parsing and preview

A course CSV import starts with a parser and a preview: every row is
validated, deduped and resolved against the users and the organisation's
people before anything is written, and rows that would create a new
account are marked will_create.

Amit Haridas"
```

---

### Task 2: Learner role + participant creation + import endpoint

**Files:**
- Modify: `lms/lms/doctype/lms_organisation_member/lms_organisation_member.json` (role Select options)
- Modify: `lms/lms/permissions.py` (~:2248, add one constant)
- Modify: `lms/lms/participant_import.py` (add creation function)
- Modify: `lms/lms/api.py` (add one whitelisted function after `enroll_students_in_course`)
- Test: `lms/tests/api/test_csv_participant_import.py` (extend)

**Interfaces:**
- Consumes: everything from Task 1; `enroll_students_in_course(course, members, purchased_certificate=False, ...) -> {"added","upgraded","errors"}` (api.py:3791); `enroll_each(members, enroll_one) -> (outcomes, errors)` (bulk_enrollment.py:268 — per-member `frappe.db.savepoint`, one bad row rolls back only its row and returns `{"member": email, "error": str(e)}`).
- Produces:
  - `ORGANISATION_LEARNER = "Learner"` in `permissions.py` next to `ORGANISATION_ADMIN`/`ORGANISATION_SUPERVISOR`; the Select options become `"Admin\nSupervisor\nLearner"`. No other permissions code changes: `_members_of`/`administered_learners` count every active row regardless of role, and `organisation_role_of` naturally returns None for a Learner (no authority).
  - `create_participant(email: str, full_name: str | None, organisation: str) -> str` in `participant_import.py` — creates the User then the membership, returns `user.name`. User fields exactly as `sign_up`'s creation block (`lms/lms/user.py:68-80`): `email`, `first_name=escape_html(full_name or email local part)`, `enabled: 1`, `new_password: random_string(10)`, `user_type: "Website User"`, inserted with `ignore_permissions` + `ignore_password_policy` flags. Membership row: `{"organisation": organisation, "member": user.name, "role": ORGANISATION_LEARNER, "active": 1}` (`member_name` is filled by the controller's `validate`).
  - Whitelisted: `import_course_participants_csv(course: str, csv_content: str, purchased_certificate: bool = False) -> dict` in `api.py`, `@frappe.whitelist(methods=["POST"])`, returning `{"created": [...], "added": [...], "upgraded": [...], "errors": [...]}`.

**Import endpoint algorithm:**

```
same first checks as enroll_students_in_course (api.py:3806-3813: course exists, can_enroll_others, type checks)
participants, row_errors = parse_participant_csv(csv_content)
scope = create_scope(course)
unknowns = [p.email for p in participants if user does not exist]
knowns   = [p.email for p in participants if user exists]
def create_one(email):
    if not scope: frappe.throw(_("Only your organisation's people can be created. Invite them to {0} first.").format(organisation-ish or site name), frappe.ValidationError)
    return "created"   # after create_participant(email, name_from_csv(email), scope)
outcomes, create_errors = enroll_each(unknowns, create_one)      # atomic per row
members = knowns + outcomes.get("created", [])
result = enroll_students_in_course(course, members, purchased_certificate=purchased_certificate)  # internal call, same module
return {"created": outcomes.get("created", []), "added": result["added"], "upgraded": result["upgraded"], "errors": create_errors + result["errors"] + row_errors_as_errors}
```

(row_errors become `{"member": email-or-empty, "error": ...}` entries appended last, so the response shape stays uniform.)

- [ ] **Step 1: Write the failing tests** (extend the Task 1 test class):
  - `test_import_creates_enrolls_and_joins_the_organisation` — unknown email → response `created` has it, `LMS Enrollment` exists, `LMS Organisation Member` row exists with `role="Learner"`, `active=1`, `organisation` = course's org; User is `Website User`, enabled.
  - `test_an_author_cannot_create_users` — author (no org) importing an unknown email → error row, **no User created**; own-org people in the same file still enroll.
  - `test_import_refuses_another_orgs_user` — error row, no membership/enrollment written.
  - `test_a_failed_creation_rolls_back_the_whole_row` — pre-create an active membership row for the incoming email so `create_participant`'s membership insert hits the duplicate check (controller `_validate_no_duplicate`) → error row for it, and **no User row left behind**; a sibling row in the same file still lands.
  - `test_import_writes_nothing_when_cap_exceeded` — 501-row file → ValidationError; user count unchanged.
  - `test_duplicate_emails_enroll_once` — same email twice → one enrollment, response lists it once.
  - `test_a_disabled_user_is_reported_not_recreated` — disabled existing user → error "User {0} is disabled.", no new User.
  - `test_a_learner_row_carries_no_authority` — the created membership does not make its member pass `is_organisation_admin` or `is_organisation_supervisor` (imports from `lms.lms.permissions`).
- [ ] **Step 2: Verify.** py_compile + ruff on all touched files (see Global Constraints; cannot run the suite locally).
- [ ] **Step 3: Implement** — JSON options change, constant, `create_participant`, endpoint.
- [ ] **Step 4: Verify again**; re-read diff for markers.
- [ ] **Step 5: Commit** (`feat(lms): CSV participant import — create and enroll`, attribution line as in Task 1).

---

### Task 3: Invitation mail — settings slot, seed patch, send

**Files:**
- Modify: `lms/lms/doctype/lms_settings/lms_settings.json` (add one Link field)
- Create: `lms/patches/v16_0/seed_participant_invitation_template.py`
- Modify: `lms/patches.txt` (append one line at the end)
- Modify: `lms/lms/participant_import.py` (mail helpers)
- Modify: `lms/lms/api.py` (one call in the import endpoint)
- Test: `lms/tests/api/test_csv_participant_import.py` (extend)

**Interfaces:**
- Consumes: `send_branded_mail(recipients=None, sender="", subject="", template=None, email_template=None, args=None, ...)` at `lms/lms/branded_mail.py:255` — with `email_template` set it renders that `Email Template` (jinja) with `context = {**args, **brand}`; the batch call site (`lms/lms/doctype/lms_batch_enrollment/lms_batch_enrollment.py:245-265`) is the style to copy. Settings slots: five existing `*_template` Link fields on `LMS Settings`; seed style: `lms/patches/v16_0/seed_notification_email_templates.py`.
- Produces:
  - LMS Settings field `participant_invitation_template` (Link → Email Template, label "Participant Invitation Template", next to the existing five slots).
  - Patch `lms.patches.v16_0.seed_participant_invitation_template` in `patches.txt` — seeds `Email Template` "LMS Participant Invitation" (jinja subject + body using `participant_name`, `email`, `course_title`, `site_url`) and sets `LMS Settings.participant_invitation_template` only if empty.
  - `invitation_mail_args(user_name: str, course: str) -> dict` — pure helper: `{"participant_name", "email", "course_title", "site_url"}`.
  - `send_participant_invitations(created: list[str], course: str) -> None` — per user: template name via `frappe.db.get_single_value("LMS Settings", "participant_invitation_template")`; `send_branded_mail(recipients=user email, subject=_("You have been enrolled in {0}").format(course_title), email_template=name or None, args=invitation_mail_args(...))`; when no template is set, pass a plain `message` with the login URL instead. A send failure is logged (`frappe.log_error(title="participant-invitation-mail")`) and the remaining sends continue — it must never fail the import.
- [ ] **Step 1: Write the failing tests**: `test_invitation_mail_args_shape`; `test_send_uses_the_settings_template` (mock `lms.lms.participant_import.send_branded_mail` with `unittest.mock.patch`, set the slot, call `send_participant_invitations`, assert recipients/email_template/args); `test_send_survives_a_mail_failure` (mock raising → no exception, both users attempted); `test_seed_patch_is_registered` (`patches.txt` contains the patch line, patch module exists).
- [ ] **Step 2: Verify** (py_compile + ruff).
- [ ] **Step 3: Implement** (JSON field, patch, helpers, the one call — after phase A creation, before phase B enrollment).
- [ ] **Step 4: Verify again**; diff marker check.
- [ ] **Step 5: Commit** (`feat(lms): participant invitation mail for CSV imports`).

---

### Task 4: Frontend — CSV input, template download, will_create handling

**Files:**
- Modify: `frontend/src/types/enrollment.ts:3` (`EnrollStatus` union)
- Modify: `frontend/src/components/Enrollment/enrollment.ts`
- Modify: `frontend/src/components/Enrollment/EnrollStudentsForm.vue`
- Test: `frontend/src/tests/enrollCsv.test.ts` (new)

**Interfaces:**
- Consumes: `preview_course_participants_csv(course, csv_content, purchased_certificate)` and `import_course_participants_csv(course, csv_content, purchased_certificate)` (Tasks 1–2); `MAX_STUDENTS`, `isEnrollable`, `normalizeResult`, `enrollOutcome`, row/badge flow and the two resources in `EnrollStudentsForm.vue:276-287`; file-input + test-driving precedent `frontend/src/pages/Forms/CourseImportForm.vue:22` and `frontend/src/tests/courseImportForm.test.ts`; vitest setup pattern `frontend/src/tests/enrollSteps.test.ts:1-15`.
- Produces:
  - `EnrollStatus` gains `'will_create' | 'refused'`.
  - `MAX_CSV_STUDENTS = 500` in `enrollment.ts`; `isEnrollable` accepts `'will_create'`.
  - `normalizeResult` carries `created: string[]` (default `[]`); `BulkEnrollResult` gains `created`; `enrollOutcome` mentions created accounts in its description when non-empty.
  - `downloadParticipantCsvTemplate(): void` — client-side Blob (`text/csv`), content exactly: header `email,full_name` + two sample rows, filename `participants-template.csv`.
  - In `EnrollStudentsForm.vue` (course targets only, `target?.doctype === 'LMS Course'`): a CSV block in step 1 — "Download template" link + `<input type="file" accept=".csv,text/csv">`; picking a file reads `await file.text()` into `csvContent` and calls `preview_course_participants_csv`; its rows feed the same preview state the paste flow uses (members = row members); submit routes to `import_course_participants_csv` while `csvContent` is set, else the existing flow; `afterEnroll` clears `csvContent` (leftover failed rows re-preview through the normal endpoint, where created users now resolve). Badge per row: `will_create` → `__('New user')`, `refused` → `__('Refused')`.
- [ ] **Step 1: Write the failing tests** (`enrollCsv.test.ts`, setup copied from `enrollSteps.test.ts:1-15`): `template_download_writes_the_expected_csv`; `picking_a_file_previews_the_csv` (drive `wrapper.find('input[type="file"]')` like `courseImportForm.test.ts`; assert the preview resource was called with the file text); `will_create_rows_are_enrollable_and_badged_new_user`; `submit_goes_to_the_import_endpoint_while_a_file_is_loaded`; `outcome_mentions_created_accounts`.
- [ ] **Step 2: Verify** — `cd frontend && yarn test` → new tests fail.
- [ ] **Step 3: Implement** per interfaces above. frappe-ui components first (Link/Button for template download); file text via `file.text()`.
- [ ] **Step 4: Verify** — `yarn test` → all pass (new + existing suite: `enrollStudentsForm.test.ts`, `enrollSteps.test.ts`, `enrollDialog.test.ts`, `studentPicker.test.ts`, `enrollmentHelpers.test.ts` must stay green).
- [ ] **Step 5: Commit** (`feat(lms): CSV import in the enroll form`, attribution line).

---

### Task 5: Whole-branch gates

**Files:** none new.

- [ ] **Step 1:** `ruff check` every touched Python file; `python3 -m py_compile` each; `cd frontend && yarn test` full green.
- [ ] **Step 2:** grep the whole diff for forbidden markers (`TODO FIXME XXX HACK placeholder stub 'not implemented' 'mock data'`) — none allowed.
- [ ] **Step 3:** `git log --oneline` shows one coherent commit per task; report honestly: **the Python suite has not been executed on this machine** (no bench) — it must run via `bench --site <site> run-tests --app lms` on the next deploy/CI before this ships.
