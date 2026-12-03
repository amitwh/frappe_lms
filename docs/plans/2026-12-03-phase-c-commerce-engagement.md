# Phase C — Access Windows, Points & GST Invoice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Three spec gaps closed natively: per-enrollment access windows (`access_until`, fail-closed at expiry), a points ledger with badges/leaderboards, and a GST-compliant invoice print path on LMS Payment.

**Architecture:** C1 adds one nullable Datetime to `LMS Enrollment` (JSON + patch for existing sites) enforced lazily at every access choke point (no state machine — expiry is a comparison, always evaluated). C2 adds two doctypes (`LMS Point Rule` settings-single + `LMS Point Event` append-only ledger) with award hooks wired through `doc_events` on existing inserts, plus a leaderboard API. C3 computes the CGST/SGST split from `amount_with_gst` (GST-inclusive @ 18%: taxable = amount/1.18, split 9%+9%) and renders a branded Jinja print format mirroring the fork's certificate print format conventions; seller identity lives in new `LMS Settings` fields.

**Tech Stack:** Frappe DocTypes, hooks, patches, print formats. Zero new dependencies.

**Spec:** `/home/amith/apps/concreteinfo_lms/docs/superpowers/specs/2026-12-01-lms-platform-design.md` §5-1e (lifetime + window), §6.12 (gamification), §6.8 + §5-1d (GST), §6.14 (audit on enrollment changes). Existing fields reused: `LMS Payment.gstin/pan/amount_with_gst/billing_name` (verified present in `lms_payment.json`), print-format precedent `lms/lms/print_format/certificate/`.

## Global Constraints (every task implicitly)

- Branch `cilms/customizations`; Conventional Commits ending `Amit Haridas`; ruff clean; no forbidden markers.
- Schema changes touching existing sites (`access_until`, LMS Settings fields, new doctypes) get patches in `lms/patches.txt` (one line each, patch files under `lms/patches/`, following the existing patch file naming).
- `access_until` semantics pinned: expiry check is `now >= access_until` → closed; `access_until` NULL → lifetime; IST datetimes; all comparisons in `frappe.utils.now_datetime()`.
- Points ledger is append-only: no update/delete API; controller raises on `db_update` attempts; every award carries `ref_doctype`+`ref_name` and is idempotent per (member, event, ref_name) unique constraint.
- `__()` on user-visible strings; no locale edits; upstream-file edits limited to: `lms_enrollment.json` (one field), `lms_settings.json` (one field block), `patches.txt` (append), `hooks.py` `doc_events` (append entries — verify current dict shape first).

## Review Focus

1. **Expiry boundary** — `now == access_until` fails closed; one second before passes. *Pinned: C1 clock-injected test.*
2. **No silent window bypass** — a revoked-then-re-enrolled member with a stale `access_until` in the past fails closed even though the enrollment row is active. *Pinned: C1.*
3. **Ledger immutability** — direct `save()` on an existing `LMS Point Event` raises; double-award of the same (member, event, ref_name) is a no-op returning the existing row. *Pinned: C2.*
4. **GST math** — ₹1,180 GST-inclusive → taxable ₹1,000, CGST ₹90, SGST ₹90; rounding at paisa level via `frappe.utils.flt(x, 2)`; zero-GST amount → zero split, not negative. *Pinned: C3.*
5. **No payment-status forgery** — the invoice print path renders ONLY when `payment_received` is set; unpaid payments render an explicit "proforma" watermark header instead. *Pinned: C3.*

---

### Task C1: `access_until` on enrollments

**Files:**
- Modify: `lms/lms/doctype/lms_enrollment/lms_enrollment.json` (one Datetime field `access_until`, label "Access Until", description states NULL = lifetime)
- Create: `lms/patches/v16_3/lms_enrollment_access_until.py` (no-op schema patch marker — field addition rides the migrate; patch exists to record the change per repo convention; follow the pattern of an existing patch file)
- Modify: `lms/patches.txt` (append one line)
- Modify: the single lesson-access choke point the implementer LOCATES (expected: `lms/lms/permissions.py` where membership gates lesson content — find where an enrollment row is fetched for the current user and add the window check; additive function `enrollment_is_current(enrollment_row_or_name) -> bool` in `lms/lms/permissions.py` reused by that choke point)
- Modify: `lms/lms/api.py` admin enrollment-creation path IF it exists (`enroll_students_in_course` etc. — accept optional `access_until` arg, validated IST parseable) — additive only
- Test: `lms/lms/test_access_until.py` (frappe, pending-CI)

**Interfaces (Produces):** `permissions.enrollment_is_current(enrollment: str | dict, now: datetime | None = None) -> bool` — NULL access_until → True; `now >= access_until` → False (clock injectable for tests). Every lesson-content gate that consults an `LMS Enrollment` row for the requesting user consults this function; expired behaves EXACTLY like not-enrolled (403-equivalent) but keeps progress rows and certificate links intact.

**Tests:** boundary (`now == access_until` → False, `now - 1s` → True); NULL → True; gate: expired member denied lesson content, active member passes; re-enroll with past window still denied (Review Focus 2); progress rows untouched after expiry.

- [ ] Steps: failing tests → RED → implement (JSON field + patch + gate) → gates → commit `feat(enrollment): access_until window with fail-closed lazy expiry`

### Task C2: points ledger + leaderboards

**Files:**
- Create: `lms/lms/doctype/lms_point_rule/{__init__.py,lms_point_rule.json,lms_point_rule.py}` — SINGLE doctype (issingle=1): one Int field per event (`points_lesson_complete`=10, `points_quiz_first_pass`=25, `points_assignment_on_time`=40, `points_course_complete`=100, `points_question_accepted`=15 — defaults per spec §6.12)
- Create: `lms/lms/doctype/lms_point_event/{__init__.py,lms_point_event.json,lms_point_event.py}` — member (Link, reqd), event (Select: lesson_complete quiz_first_pass assignment_on_time course_complete question_accepted), points (Int), ref_doctype (Link DocType), ref_name (Dynamic Link), awarded_on (Datetime, defaults now) — autoname hash; unique index (member, event, ref_name) via controller-level duplicate check; controller: `db_update` guard (override `before_save`/`on_update` to raise — inserts only)
- Create: `lms/lms/points.py` — `award(member, event, ref_doctype, ref_name) -> str` idempotent (exists → return existing name, no second row); reads rule values from the single; **no-op when the single does not exist yet** (feature off by default — zero impact until configured)
- Modify: `lms/hooks.py` doc_events — append: `LMS Course Progress` after_insert → lesson_complete; `LMS Quiz Submission` after_insert → quiz_first_pass (only when result passed — the award function checks submission's score vs passing_percentage); `LMS Assignment Submission` on_update → assignment_on_time (status Pass + submitted before due if the assignment has a due date field — verify field exists, else award on Pass); `LMS Certificate` after_insert → course_complete. (Verify each event name/shape against existing doc_events entries first; additive rows only.)
- API in new `lms/lms/api_points.py`: `@frappe.whitelist() get_leaderboard(course=None, batch=None, period="all") -> list` — sum of points per member with filters; period ∈ all|month; capped 50 rows; permission: any logged-in user may view course/batch leaderboards where they are enrolled; global all-time leaderboard requires LMS Student role (any user).
- Test: `lms/lms/test_points.py` (frappe, pending-CI) + `lms/lms/test_points_rules.py` (frappe-free where possible — award idempotency logic factored to a pure function `should_award(existing_rows, member, event, ref_name)`)

**Tests:** idempotent double-award; immutability raises; event hooks fire awards on progress insert (mock-free via frappe test docs); leaderboard sums + period filter + cap; single absent → no rows ever created.

- [ ] Steps: failing tests → RED → implement doctypes + engine + hooks + API → gates → commit `feat(gamification): append-only points ledger, rules single, leaderboards`

### Task C3: GST invoice print format

**Files:**
- Create: `lms/lms/print_format/gst_invoice/{__init__.py,gst_invoice.json,gst_invoice.html}` — mirror the structure/conventions of `lms/lms/print_format/certificate/` (read it first; same field style: no_format edit, standard = Yes where the certificate uses it)
- Modify: `lms/lms/doctype/lms_settings/lms_settings.json` — field block: `gst_section` (Section Break "GST / Seller"), `seller_legal_name` (Data), `seller_gstin` (Data), `seller_state` (Data), `seller_address` (Small Text)
- Create: `lms/lms/gst_utils.py` — `split_gst(amount_with_gst: float, gst_rate: float = 18.0) -> dict` PURE: `{"taxable": flt(a/(1+r/100),2), "cgst": flt(t*r/200,2), "sgst": flt(t*r/200,2), "total": flt(a,2)}` — frappe-free except `flt` (accept a `round_fn` param defaulting to a local flt equivalent so the pure tests run standalone)
- Create: `lms/patches/v16_3/lms_settings_gst_fields.py` + `lms/patches.txt` append
- Test: `lms/lms/test_gst_split.py` (standalone: ₹1,180→₹1,000/₹90/₹90; ₹0→zeros; ₹533.33 rounding stable; rate 0) — runs on this machine

**Content spec for the print format:** header (seller legal name + GSTIN + address, brand orange accent consistent with certificate format), invoice meta (payment `name`, `payment_id`, IST date DD/MM/YYYY from `creation` via `frappe.utils.formatdate`, buyer `billing_name` + `gstin`/`pan` from the payment doc), line item (course/batch title from `payment_for_document_type`+`payment_for_document`), amounts block (original, discount/coupon, amount_with_gst, taxable value, CGST, SGST, total) via `split_gst`; footer: "Tax invoice generated by ConcreteInfo LMS" + proforma banner `{% if not doc.payment_received %}PROFORMA — PAYMENT NOT RECEIVED{% endif %}` (Review Focus 5). Jinja only, no JS; user-visible English text does not need `__()` in print formats (mirror certificate's practice — verify and follow).

**Tests:** pure split function per Review Focus 4; format JSON valid (frappe pending-CI insert test asserting the doctype name + template renders for a seeded payment: run `frappe.render_template` in the test with a fake payment dict and assert CGST/SGST lines present, proforma absent when payment_received=1).

- [ ] Steps: failing pure tests → RED → implement utils + format + settings fields + patch → standalone green + gates → commit `feat(commerce): GST invoice print format with CGST/SGST split`

## Self-Review

- **Spec coverage:** §5-1e (C1), §6.12 (C2 — badges reuse existing `LMS Badge`; leaderboards new), §6.8/§5-1d (C3 — invoice simplification: print-on-payment, no separate invoice doctype/series; ledger ruling: payment_id + FY note in footer, full series deferred), §6.14 audit (enrollment award/change audit = Frappe Version trail; explicit audit doctype deferred — ledger ruling).
- **Step scan:** no TBDs; C1 requires implementer to LOCATE the choke point (bounded: permissions.py, single function) — flagged as the one discovery step.
- **Type consistency:** `split_gst` keys identical in C3 tests and template; `award()` signature consistent across C2 files; `enrollment_is_current` single consumer pattern in C1.
- **Review Focus:** all five pinned.
- **Proportion:** shortest plan of the three; pure functions carry exact arithmetic.
