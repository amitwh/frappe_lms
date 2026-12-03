# Phase D — Protected Documents Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Uploaded documents (PDF/DOCX/PPTX/XLSX/images) are viewable only through a per-user watermarked, download-blocked viewer — originals never routable unless `allow_download` is set (audited).

**Architecture:** New `LMS Document Asset` doctype wraps an uploaded File; office kinds get a queued LibreOffice→PDF conversion (idempotent, derivative under private dir). Serving endpoint stamps a per-learner diagonal watermark (reportlab overlay merged via pypdf) with a cached stamped derivative per (asset, user), pruned daily. SPA renders pdf.js canvas + watermark overlay via a `protected_document` block; images render inline with the overlay.

**Tech Stack:** pypdf 7.2.0 + reportlab 5.1.3 (new Python deps — verified latest stable, OSV version-scoped 0 advisories, checked 03-12-2026, see ledger) · soffice headless (added to image in Task D4) · pdfjs-dist 6.5.438 (new frontend dep — verified latest stable, OSV version-scoped 0 advisories, checked 03-12-2026).

**Spec:** `/home/amith/apps/concreteinfo_lms/docs/superpowers/specs/2026-12-01-lms-platform-design.md` §4.4 (office→PDF decision), §5 decisions 3-4 (watermarks, allow_download default false), §6.4 (protected files), §8 rows 6-7 (URL guessing, enrollment lapse).

## Global Constraints (every task implicitly)

Same as Phase B's (branch, commits, ruff, markers, upstream discipline, IST) plus:
- Originals live ONLY under `sites/<site>/private/documents/<asset>/` — no endpoint returns their path; `allow_download=1` serves the original as `attachment` AND writes an `LMS Download Log` row (member, asset, when, IP).
- Stamped derivatives cached under `private/documents/<asset>/stamped/{member_hash}.pdf`, invalidated by File mtime; cache pruning is a `daily` scheduler hook (`documents_cache_sweep`), `STAMPED_CACHE_DAYS` read from `lms.conf` default 30.
- Watermark stamps NEVER contain more than learner full name + email; stamps are gray ~12% opacity diagonal, repeated every ~400px.
- Python deps `pypdf~=7.2` + `reportlab~=5.1` added to `pyproject.toml` with the verification citation in the commit body.

## Review Focus

1. **Original never routable** — no endpoint serves `original_path` for office kinds (PDF originals only via the same stamped path — a PDF original is stampable, so it may serve stamped-only too); `download=1` without the flag → PermissionError. *Pinned: D2.*
2. **Stamp attribution** — two users' stamped bytes differ and each embeds that user's identity (extractable). *Pinned: D2.*
3. **Conversion idempotency + timeout** — derivative exists → no-op; soffice timeout (120s) → status Failed + error, re-enqueue allowed; non-office kinds skip conversion. *Pinned: D1.*
4. **Entitlement fail-closed** — revoked enrollment / unpublished course → 403 on view AND download (even flagged). *Pinned: D2.*
5. **Viewer leaks** — no text layer (canvas only), no download/print UI, watermark identity rendered. *Pinned: D3.*

---

### Task D1: `LMS Document Asset` doctype + conversion job

**Files:**
- Create: `lms/lms/doctype/lms_document_asset/{__init__.py,lms_document_asset.json,lms_document_asset.py}` — fields: `source_file` (Attach, reqd), `original_name` (Data), `kind` (Select: `pdf\nimage\noffice`, read-only, set from MIME), `office_type` (Select docx/pptx/xlsx, read-only), `status` (Select `Converting\nReady\nFailed`, default Converting), `pdf_derivative_path` (Small Text, read-only), `allow_download` (Check, default 0), `error` (Small Text), autoname `format:DA-{YYYY}-{#####}`; mirror `lms_media_asset` structure from Phase B1.
- Create: `lms/lms/document_convert.py` — `build_soffice_cmd(source: Path, outdir: Path) -> list[str]` (PURE: `soffice --headless --convert-to pdf --outdir ...` with `-env:UserInstallation` pointed at a per-job temp dir — soffice cannot run concurrent profiles) and `convert_document(asset_name)` job on queue="long": status guard, skip when derivative exists (idempotent), 120s subprocess timeout, on success set `pdf_derivative_path` + Ready, on failure Failed + error text.
- Create: `lms/lms/api_documents.py` upload half — `create_document_asset(file_url: str, allow_download: int = 0) -> str`: wrap an existing frappe File (uploaded via the standard upload endpoint) into an asset; MIME-sniff decides kind; office → enqueue convert job (after commit).
- Test: `lms/lms/test_document_convert.py` (frappe pending-CI) + command-builder assertions runnable standalone (pure function; no soffice run locally — assert argv shape only).

- [ ] Steps: failing tests → RED → implement → gates → commit `feat(documents): document asset doctype + office→PDF conversion job`

### Task D2: watermark + protected serving (`lms/lms/api_documents.py` serving half)

**Files:**
- Create: `lms/lms/pdf_watermark.py` — PURE core: `build_stamp_pdf(member_name: str, email: str) -> bytes` (reportlab in-memory: diagonal repeated text, grey, alpha) and `stamp_pdf(source_bytes: bytes, stamp_bytes: bytes) -> bytes` (pypdf merge); frappe glue only in `api_documents.py` for caching (`stamped_path(asset, member)` keyed on member hash + source mtime).
- Modify: `lms/lms/api_documents.py` — `get_protected_document(asset: str, download: int = 0) -> None`: entitlement `can_view_document(asset, user)` (same enrollment-join pattern as Phase B5 `can_play_media` — asset→lesson→course enrollment, owner/moderator bypass, fail-closed); `download` AND `allow_download` → serve original attachment + `LMS Download Log` insert; `download` without flag → PermissionError; else serve stamped derivative inline (`Content-Disposition: inline`, `X-Content-Type-Options: nosniff`) — PDFs stamped; images serve original bytes inline (UI overlays watermark); office never serves before Ready.
- Create: `lms/lms/doctype/lms_download_log/{__init__.py,lms_download_log.json,lms_download_log.py}` — member, document_asset, ip_address, logged_at; insert-only.
- Modify: `lms/hooks.py` — append `daily` scheduler entry `documents_cache_sweep` pruning stamped caches older than `lms.conf STAMPED_CACHE_DAYS` (default 30). (One additive line in the daily list.)
- Test: `lms/lms/test_pdf_watermark.py` (STANDALONE — pypdf/reportlab only, runs here: stamp builds, merge changes bytes, extraction contains identity, two users differ) + `lms/lms/test_api_documents_serving.py` (frappe pending-CI: flag blocked download, flagged audited download, revoked enrollment fail-closed, office-not-ready 404-equivalent).

- [ ] Steps: failing standalone tests → RED → implement → standalone green + gates → commit `feat(documents): per-user watermark stamping + download-flagged protected serving`

### Task D3: SPA viewer + block wiring

**Files:**
- Create: `frontend/src/components/ProtectedFileViewer.vue` — props `{asset, kind}`; fetches the document through `get_protected_document` as blob; PDF → pdfjs-dist canvas render (NO text layer, no download/print controls), identity watermark overlay (same pattern as Phase B6 player overlay); images → `<img>` + overlay; office not-Ready → loading state with explanation.
- Modify (additive): `frontend/src/components/LessonContent.vue` (one `protected_document` case) and `frontend/src/utils/index.js` (one tool registration, instructor editor only).
- Test: `frontend/src/tests/ProtectedFileViewer.test.js` — watermark identity + aria-hidden, canvas rendered (pdfjs mocked at worker boundary), no download affordances.

- [ ] Steps: dep installed with citation → failing tests → RED → implement → `yarn test` + `yarn build` clean → commit `feat(documents): protected pdf.js viewer with watermark + protected_document block`

### Task D4: distribution deltas (LibreOffice in image + runbook)

**Files (distribution repo, `main`):**
- Modify: `Dockerfile` backend stage — `apt-get install --no-install-recommends libreoffice-writer libreoffice-impress libreoffice-calc fonts-noto-core` (image grows ~600–800 MB — comment the delta).
- Modify: `docs/runbook.md` §13 append: document pipeline ops (conversion timeout, stamped-cache sweep, backup growth).

- [ ] Steps: edits with rationale → runbook → commit `feat(documents): libreoffice in image for office→pdf conversion`

## Self-Review

- **Spec coverage:** §4.4, §5-3/4, §6.4, §8 rows 6–7 → D1–D4. CSV/DWG kinds from §6.4 explicitly OUT (CSV = pdf-convertable text — deferred with ledger note; DWG has no open-source converter — deferred permanently with note).
- **Step scan:** no TBDs; pure/pure-with-injected-runner separation keeps local verification honest.
- **Type consistency:** `can_view_document` mirrors `can_play_media` naming; `LMS Download Log` referenced by D2 only.
- **Review Focus:** five pinned (D2 ×3, D1, D3).
- **Proportion:** consistent with plans A–C.
