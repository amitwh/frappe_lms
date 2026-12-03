# Phase B — Protected Media Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]` syntax for tracking.

**Goal:** Self-hosted course videos become AES-128-encrypted HLS that plays only through a short-lived token minted server-side per request — the master MP4 is never routable — with a branded custom Vue player and per-learner watermark.

**Architecture:** New `LMS Media Asset` doctype tracks upload→transcode state. Chunked upload API writes parts under the site's private dir (`sites/<site>/private/media/<asset>/`); completion concatenates and enqueues a `long`-queue ffmpeg job that renders a 3-rung ladder with per-asset AES-128 keys. Playback: a whitelisted playlist endpoint re-checks entitlement at every mint and rewrites the m3u8 so segment/key URLs carry an HMAC-signed playback token (stdlib only — no new Python dependency); segment and key endpoints validate the token on every hit and stream from the private dir through the backend. The SPA gets a `protected_video` content block rendered by a custom hls.js player (no native controls, drifting watermark). Deployment deltas (ffmpeg in image, queue-long memory, runbook) land in the distribution repo.

**Tech Stack:** ffmpeg/ffprobe (system, added to image) · Python stdlib (hmac, hashlib, base64, json) — zero new Python deps · frontend: hls.js (new — verify latest stable + OSV before adding, cite source+date in report).

**Spec:** `/home/amith/apps/concreteinfo_lms/docs/superpowers/specs/2026-12-01-lms-platform-design.md` §4.1 (approach), §6.3 (pipeline), §7 (serving chain), §8 (threat model — every "Control" row must hold), §13.4 (fail-closed spot checks). Block convention: this phase adds ONE new block type `protected_video` documented in `skills/frappe-learning/reference/courses.md` style.

## Global Constraints (every task implicitly)

- Branch `cilms/customizations`; Conventional Commits ending `Amit Haridas`.
- **Threat-model invariants (each pinned by tests):** master MP4 and key files are NEVER under any URL-routable path (private dir only); segment/key endpoints reject expired/wrong-asset/wrong-signature/anonymous tokens with `frappe.PermissionError`/`ValidationError` (fail closed); playlist mint re-checks entitlement every call (no caching); segment `name` matched `^[A-Za-z0-9._-]+$` (traversal impossible); tokens never logged.
- Secrets: playback HMAC key = the site's existing `encryption_key` (site_config) — never a new secret, never in code.
- Upstream-file discipline: new logic in new files (`lms/lms/api_media.py`, `lms/lms/media_transcode.py`, `lms/lms/ffmpeg_ladder.py`, `lms/lms/playback_token.py`, `frontend/src/components/ProtectedVideoPlayer.vue`). Upstream edits allowed ONLY: the one `protected_video` case in `frontend/src/components/LessonContent.vue`'s block renderer + the one tool registration in `frontend/src/utils/index.js getEditorTools` (both additive).
- IST/DD/MM/YYYY; `__()` on user-visible text; no locale edits; ruff clean on every touched .py; no forbidden markers.
- Memory/transcode discipline: transcode runs ONLY on the `long` queue; jobs are idempotent (status Ready → no-op; crash → status Failed + error text, re-enqueue clears the asset's hls dir first).

## Review Focus

1. **Token forgery/tamper** — flipping one payload byte, or a token whose `exp` has passed, or a valid token used for a different asset → every consuming endpoint rejects. *Pinned: Task B3 tests + B5 endpoint tests.*
2. **Fail-closed on lapsed entitlement** — after enrollment revoke or course unpublish, a NEW playlist mint 403s (old segments die naturally at token exp ≈ 300s — documented). *Pinned: Task B5.*
3. **Upload abuse** — oversize init (>4 GiB), disallowed MIME, size mismatch at completion, chunk `seq` gaps at completion → reject with clear ValidationError; parts never leave the asset's own dir. *Pinned: Task B2.*
4. **Transcode idempotency + failure surface** — re-run on Ready asset = no-op; failed run stores error, clears partial hls tree, allows re-enqueue. *Pinned: Task B4.*
5. **Frontend leaks** — no native controls, contextmenu suppressed, watermark renders learner identity, token re-mint on 401 once then error state. *Pinned: Task B6 vitest.*

---

### Task B1: `LMS Media Asset` doctype + path helpers

**Files:**
- Create: `lms/lms/doctype/lms_media_asset/{__init__.py,lms_media_asset.json,lms_media_asset.py,lms_media_asset.js,test_lms_media_asset.py}`
- Create: `lms/lms/media_paths.py` (frappe-light: resolve base dir from `frappe.get_site_path("private", "media")`; functions `asset_dir(name)`, `hls_dir(name)`, `master_path(name)`, `key_path(name)`, `poster_path(name)`, `parts_dir(name)`, `original_path(name, suffix)`)
- Test: `lms/lms/test_media_paths.py`

**Interfaces (Produces):** doctype fields: `media_file` (Attach), `original_name` (Data, reqd), `mime_type` (Select: video/mp4 video/quicktime video/x-matroska), `status` (Select: `Uploading\nUploaded\nProcessing\nReady\nFailed`, default Uploading), `total_size_bytes` (Int/Long Int), `received_bytes` (Long Int, read-only), `duration_seconds` (Float, read-only), `error` (Small Text, read-only), `owner_user` (Link User) — naming autoname `format:MA-{YYYY}-{#####}`. Controller: no save logic (statuses managed by API/jobs only). `media_paths` functions return Paths; do NOT create dirs implicitly except in `parts_dir`/`asset_dir` (mkdir parents=True).

**Tests:** path composition (asset name sanitized — traversal in `asset_dir` raises), doctype JSON valid (frappe test: insert with mandatory fields, wrong status transition raises nothing — statuses are free strings, asserted in B2/B4 behavior tests). Local-only tests for `media_paths` must be frappe-free — accept a `base: Path` parameter defaulting to the frappe site path so the pure logic is testable (`media_paths` imports frappe lazily inside the default-arg factory only).

- [ ] Step 1: failing tests → Step 2: RED → Step 3: implement → Step 4: green + ruff → Step 5: commit `feat(media): LMS Media Asset doctype + private path helpers`

### Task B2: chunked upload API (`lms/lms/api_media.py` — upload half)

**Files:**
- Create: `lms/lms/api_media.py` (upload functions only; playback lands B5 in the same file)
- Test: `lms/lms/test_api_media_upload.py` (frappe integration; pending-CI evidence acceptable)

**Interfaces:**
- `@frappe.whitelist(methods=["POST"]) init_media_upload(file_name: str, total_size: int, content_type: str) -> str` — MIME ∈ whitelist else ValidationError; `total_size` ≤ 4_294_967_296 else ValidationError; creates asset row (`status=Uploading`, `owner_user=frappe.session.user`); returns asset name. Permission: `frappe.has_role("Moderator")` OR `lms.lms.api.can_modify_course` on any course (content authors) — implement as one `can_upload_media()` helper mirroring `can_modify_course` semantics.
- `@frappe.whitelist(methods=["POST"]) put_media_chunk(asset: str, seq: int) -> dict` — reads raw body from `frappe.local.request.get_data()` when content-type is `application/octet-stream`; chunk ≤ 6 MiB; writes `parts_dir(asset)/part-{seq:05d}` (reject unknown asset, non-owner-or-non-admin, `seq` < 0 or > 100_000, asset status not Uploading); updates `received_bytes` (+len) with a single `db.set_value`; returns `{"received_seqs": [...]}` from dir listing (resume support).
- `@frappe.whitelist(methods=["POST"]) complete_media_upload(asset: str) -> str` — validates no seq gaps (dir listing must equal 0..n-1), concatenated size == `total_size_bytes` (stream concat via `shutil.copyfileobj`, never whole-file in memory), sniff first 64 KiB magic bytes vs claimed MIME (`video/mp4` ftyp box; quicktime ftyp; matroska `\x1a\x45\xdf\xa3`) — mismatch → ValidationError + asset Failed; sets status `Uploaded`, moves file to `original_path`; enqueue `lms.lms.media_transcode.transcode_asset` queue="long" `enqueue_after_commit=True`; returns asset name.
- Multipart fallback: if `frappe.local.request.files` contains a `file`, accept a single-part upload ≤ 6 MiB through the same `put_media_chunk` path (seq from arg).

**Tests:** init validates MIME/size; chunk owner-only; seq-gap completion raises; size-mismatch raises; magic-mismatch raises and marks Failed; happy path → status Uploaded + job enqueued (mock `frappe.enqueue`); `can_upload_media` rejects bare learner.

- [ ] Steps: failing tests → RED → implement → ruff + ast gates (bench unavailable) → commit `feat(media): chunked video upload API with MIME magic validation`

### Task B3: playback tokens (`lms/lms/playback_token.py`)

**Files:**
- Create: `lms/lms/playback_token.py` (frappe-free core)
- Test: `lms/lms/test_playback_token.py` (standalone, runs here)

**Interfaces (Produces):**
- `sign_token(key: bytes, payload: dict, ttl_seconds: int, now: float | None = None) -> str` — payload `{user, asset, sid}`; emits `b64url(payload_json_with_exp).b64url(hmac_sha256(key, payload_bytes))`; `exp` epoch = now+ttl.
- `verify_token(key: bytes, token: str, *, asset: str, now: float | None = None) -> dict` — constant-time HMAC compare (`hmac.compare_digest`); raises `TokenError` (custom exception) on: bad shape, bad signature, expired, `asset` claim mismatch. Returns the payload dict.
- TTL constant `PLAYBACK_TOKEN_TTL = 300`.

**Tests:** roundtrip; tampered payload byte → TokenError; expired (now=+301) → TokenError; wrong asset → TokenError; garbage shape → TokenError; deterministic with fixed `now`; sid uniqueness not enforced here.

- [ ] Steps: failing tests → RED → implement → green + ruff → commit `feat(media): HMAC playback tokens (stdlib, constant-time verify)`

### Task B4: transcode job (`lms/lms/ffmpeg_ladder.py` + `lms/lms/media_transcode.py`)

**Files:**
- Create: `lms/lms/ffmpeg_ladder.py` (frappe-free: subprocess wrapper)
- Create: `lms/lms/media_transcode.py` (frappe glue + job)
- Test: `lms/lms/test_ffmpeg_ladder.py` (standalone where possible; real-ffmpeg integration test optional-marker)
- Test: `lms/lms/test_media_transcode.py` (frappe, pending-CI)

**Interfaces:**
- `ffmpeg_ladder.build_key_material(hls_dir: Path) -> tuple[bytes, Path, str, str]` — 16 random bytes; writes `key.bin` chmod 600 OUTSIDE the hls dir (sibling `keys/{asset}.bin` under private media); returns (key_bytes, key_path, iv_hex, key_info_contents) where key_info references KEYURI placeholder `playback`.
- `ffmpeg_ladder.transcode(original: Path, hls_dir: Path, key_info_path: Path, run: Callable[..., subprocess.CompletedProcess] | None = None) -> dict` — builds the ffmpeg argv (single-pass `-preset veryfast`: 1080p/4500k, 720p/2500k, 480p/900k h264+aac, `-hls_time 6 -hls_playlist_type vod -hls_key_info_file`, master.m3u8 via `-master_pl_publish`/stream_map), poster frame at 1s (`poster.jpg`); accepts injected `run` so tests can fake output files; returns `{"duration_seconds": float}` via ffprobe.
- `media_transcode.transcode_asset(asset_name: str) -> None` — the enqueued job: status guard (Ready → log + return), status→Processing, clear stale `hls_dir`, run ladder, ffprobe duration + poster into asset fields, status→Ready; on ANY exception: status→Failed + `error` text, clear partial hls dir, re-raise (frappe logs).

**Tests:** key material is 16 bytes, mode 600, key-info format `playback,{path},{iv}`; argv builder contains the three rungs + key-info flag + master playlist flag (assert on the built argv list — no real ffmpeg needed); fake-`run` integration: creates expected output files → duration parsed, status transitions asserted via mocked frappe calls; real-ffmpeg test (`@unittest.skipUnless(shutil.which("ffmpeg"), ...)`) on a generated 1s color clip — runs on this machine, asserted as integration evidence.

- [ ] Steps: failing tests → RED → implement → standalone green + real-ffmpeg integration evidence + ruff → commit `feat(media): AES-128 HLS transcode job (idempotent, fail-surfaced)`

### Task B5: playback endpoints (`lms/lms/api_media.py` — serving half)

**Files:**
- Modify: `lms/lms/api_media.py` (append serving functions)
- Test: `lms/lms/test_api_media_playback.py` (frappe, pending-CI) + pure rewrite tests in `lms/lms/test_media_playlist.py` (standalone)

**Interfaces:**
- `@frappe.whitelist() get_media_playlist(asset: str) -> str` — entitlement check `can_play_media(asset, user)` (defined here): True iff asset Ready AND (owner/author OR moderator OR enrolled member of any course whose lesson content references this asset via `protected_video` block OR that lesson has a `preview` marker field `is_preview_asset` on the asset — keep one boolean field `is_preview_asset` (Check, default 0) on the doctype added in B1's JSON) → mint token → rewrite playlist → return m3u8 text. FAILS CLOSED: no caching of the entitlement decision.
- `media_playlist.rewrite_playlist(m3u8_text: str, asset: str, token: str) -> str` (PURE — in `lms/lms/media_playlist.py`): segment URIs → absolute `/api/method/lms.lms.api_media.get_media_segment?asset=<a>&name=<n>&pt=<t>`; `URI="playback"` key line → `get_media_key` URL; returns text.
- `@frappe.whitelist() get_media_segment(asset: str, name: str, pt: str) -> None` — verify token (asset match), name regex `^[A-Za-z0-9._-]+$`, read from `hls_dir`, stream with `frappe.local.response` type `video/mp2t` (use `frappe.utils.file_manager`-style streaming or `frappe.response["file_path"]`).
- `@frappe.whitelist() get_media_key(asset: str, pt: str) -> None` — same verification; 16 raw bytes, `application/octet-stream`, `Cache-Control: no-store` header.
- NO endpoint references `original_path` or `keys/` — grep-enforced in review.

**Pure tests (`test_media_playlist.py`, standalone):** rewrite produces the two URL shapes; non-segment lines untouched; `URI="playback"` rewritten exactly once. **Frappe tests:** anonymous non-preview → PermissionError; enrolled+Ready → playlist contains tokened URLs; revoked enrollment → mint PermissionError; segment wrong-asset token → TokenError surfaced as PermissionError; traversal name (`../key.bin`) rejected; master.mp4 guessable paths absent (grep assertion in test: no api function serves `original_path`).

- [ ] Steps: failing pure tests → RED → implement pure → green; failing frappe tests → implement endpoints → gates → commit `feat(media): token-gated playlist/segment/key serving (fail-closed)`

### Task B6: SPA player + block wiring (frontend)

**Files:**
- Create: `frontend/src/components/ProtectedVideoPlayer.vue`
- Modify (additive only): `frontend/src/components/LessonContent.vue` (one `protected_video` case → renders the player with `{asset}` data)
- Modify (additive only): `frontend/src/utils/index.js` (one tool registration `protected_video` in `getEditorTools`, instructor editor only, class pointing at a minimal block tool — model it on how the existing `video` tool is registered)
- Test: `frontend/src/tests/ProtectedVideoPlayer.test.js` (vitest — follow existing tests dir conventions)

**Interfaces:**
- Player props: `{asset: string, poster?: string, preview?: boolean}`; fetches `get_media_playlist` via the SPA's existing frappe-api helper; watermark overlay = learner name+email from the session/user store (find the store the SPA uses for current user — `stores/`), ~8% opacity, `pointer-events-none`, repositions every 30s among 5 anchored positions, `aria-hidden`; custom controls (play/pause, seek, volume, speed select capped 0.75–2, fullscreen); `oncontextmenu` preventDefault; `disablePictureInPicture`; on player error 401/403 → re-mint playlist ONCE → else error state.
- New frontend dependency hls.js — BEFORE installing: verify latest stable version and OSV.dev/GitHub Advisories status; cite source + date in the report. Install via yarn in `frontend/` (`yarn install` then `yarn add hls.js`); if yarn is unavailable use npm with the same lock discipline and note it.

**Tests (vitest):** `test_watermark_renders_identity_and_aria_hidden`; `test_no_native_controls` (video element has no `controls` attr; contextmenu handler bound); `test_speed_cap_enforced`; `test_remint_on_401` (mock api: first playlist call rejects 401 → second succeeds → hls source swapped; hls.js mocked at class boundary); `test_lessoncontent_renders_protected_video_block`.

- [ ] Steps: dep verification (cite) → failing tests → RED → implement → `yarn test` green + `yarn build` clean → commit `feat(media): protected HLS player with watermark + protected_video block`

### Task B7: distribution repo deltas (ffmpeg in image, queue memory, runbook)

**Files (in `/home/amith/apps/frappe_lms_16_custom`, branch `main`):**
- Modify: `Dockerfile` — backend stage: `apt-get install ffmpeg` (with `--no-install-recommends`), one RUN layer before USER frappe switch-back; builder stage untouched.
- Modify: `compose.yaml` — `queue-long` `mem_limit: 128m` → `1536m` (comment: 1080p libx264 peak ~400–500 MiB, headroom for the ladder).
- Modify: `docs/runbook.md` — new §13 "Protected media" (append-only): storage sizing (≈2.5 GB per video hour under `sites/…/private/media`), the mem rationale, the segment-through-backend ruling (X-Accel deferred as scale-up path; frontend already mounts the sites volume so the option stays open), backup implication (nightly `--with-files` now carries media — watch backup size/retention), smoke check addition plan.

- [ ] Step 1: Dockerfile + compose edits with rationale comments
- [ ] Step 2: runbook §13
- [ ] Step 3: commit `feat(media): ffmpeg in image + queue-long memory headroom for transcodes` (this repo: `Amit Haridas` attribution per its CLAUDE.md)

## Self-Review

- **Spec coverage:** §4.1/§6.3/§7 (B1–B5), §8 threat table rows 1–4 + 6–7 (B3/B5 tests), row 5 watermark (B6), §5-5 chunked upload (B2), §1b scale ruling (B7 mem/queue + backend-streaming ruling documented), §13.4 spot checks (B5). Office/document protection = separate follow-on plan (Phase B2), not silently dropped — ledger records it as deferred.
- **Step scan:** signatures + exact assertions; no TBDs; ffmpeg argv asserted structurally rather than transcribed.
- **Type consistency:** `LMS Media Asset` fields used identically across B2/B4/B5; token claim names (`user/asset/sid/exp`) consistent B3↔B5; `protected_video` block key consistent B5↔B6.
- **Review Focus:** five failure modes pinned (B3, B5, B2, B4, B6).
- **Proportion:** comparable to plan A; no bodies for glue code.
