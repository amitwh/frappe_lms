# Phase 1 — Continuity & Captions Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Learners resume where they paused (including protected HLS video, whose resume is silently broken today), see a cross-course "continue learning" widget on Home, get a completion surface (progress ring + manual next + certificate prompt), and instructors can attach multi-language WebVTT captions that play through the same gated path as video segments — all verified at 360px mobile width.

**Architecture:** Watch-position rows on `LMS Video Watch Duration` are re-keyed by the stable asset name (protected players report via provide/inject instead of the ephemeral `blob:` DOM src) and gain a `last_position` column (last-write-wins) beside the monotonic `watch_time`. Captions are a child table on `LMS Media Asset` served through new playback-token-gated endpoints in `api_media.py`, rendered as native `<track>` elements with a CC menu in the player's custom controls. The Home widget is a new component fed by one new whitelisted API over `LMS Enrollment`.

**Tech Stack:** Frappe v16 DocTypes + whitelisted APIs (Python), Vue 3 + frappe-ui + hls.js (frontend), Vitest for frontend tests, pytest-style bench tests for Python, Playwright for the 360px gate.

**Spec:** `docs/superpowers/specs/2026-12-22-multimedia-ux-design.md` (Phase 1 = items 1–4 of "The four phases").

## Global Constraints

- Permission checks via `lms/lms/permissions.py` helpers; no inline role checks. New guest-GET endpoints need `@frappe.whitelist(allow_guest=True)` + `@rate_limit` and must never serve content the guest cannot open.
- Mutations are POST-only (`@frappe.whitelist(methods=["POST"])`), matching the fork's POST convention.
- Schema changes land as DocType JSON edits; data migration or cleanup needs a patch in `lms/patches/v16_0/` + a `lms/patches.txt` line (format: `lms.patches.v16_0.<name>`, optional trailing `#date`).
- Every user-visible string wrapped in `__()` (Vue) / `_()` (Python). No hardcoded English outside them.
- No learner content served ungated: captions ride the same playback-token gate as segments (`pt` param, `_verify_playback_token`, TTL 300 s).
- Frontend tests in `frontend/src/tests/*.test.ts` (Vitest, jsdom); Python tests under `lms/tests/` (bench). New features need a test that fails without the change.
- Pre-commit runs ruff, prettier, eslint — if a hook changes a file, restage and recommit.
- IST timezone, ₹ / `en-IN` formatting on any displayed number or date.
- Python tests run in the docker bench restored by Task 0 (bind-mount the repo; never copy trees into it).

## Review Focus

- **Caption gating:** a caption URL without a valid `pt` token, or for an asset the user cannot play, must 403 like a segment does — pinned by `test_caption_requires_playback_entitlement` (Task 6).
- **Resume vs skip-guard:** the automatic seek to `last_position` on load must not be clamped by the skip-guard, and `watch_time` (max) must never regress even when `last_position` does — pinned by `test_watch_time_monotonic_last_position_latest` (Task 1) and `resumeSeeksToLastPositionWithoutGuardTrip` (Task 2).
- **Blob regression:** a `<video>` whose `src` is a `blob:` URL must produce no tracking row — pinned by `blobSourcesAreNotTrackedDirectly` (Task 2).
- **Completion prompt honesty:** the certificate button appears only when `membership.certificate` or `membership.purchased_certificate` is set — pinned by `certificatePromptOnlyWithCertificate` (Task 5).
- **Parallel-tab last-write:** last_position flip-flops between tabs are tolerated; completion never double-counts — pinned by `test_get_video_details_returns_last_position` shape + `markProgress` guard already in Lesson.vue (asserted in Task 2's suite).

---

### Task 0: Restore the local test bench

**Files:**
- Create: nothing in the repo (infrastructure only)

**Interfaces:**
- Produces: a running docker bench that later tasks use as `docker exec <bench> bench --site <site> run-tests ...`; export its names as `BENCH_CONTAINER`, `TEST_SITE` in the plan executor's environment notes.

- [ ] **Step 1: Create an isolated network + mariadb and redis containers**

```bash
docker network create lms-test
docker run -d --name lms-test-mariadb --network lms-test \
  -e MARIADB_ROOT_PASSWORD=test -e MARIADB_DATABASE=lms_test \
  mariadb:10.6 --character-set-server=utf8mb4 --collate-server=utf8mb4_unicode_ci
docker run -d --name lms-test-redis --network lms-test redis:6.2
```

- [ ] **Step 2: Start a bench container with the repo bind-mounted (never copied)**

Use a frappe v16-appropriate bench image; mount the checkout read-write at the path bench expects:

```bash
docker run -d --name lms-test-bench --network lms-test -p 8013:8000 \
  -v /mnt/dev/apps/frappe_lms:/home/frappe/frappe-bench/apps/lms \
  -e DB_HOST=lms-test-mariadb -e REDIS_HOST=lms-test-redis \
  frappe/bench:latest sleep infinity
```

Inside it: `bench init frappe-bench --frappe-branch v16.62.0` if the image lacks a bench (skip when the image ships one), then `bench new-site lms.test --db-host lms-test-mariadb --redis-cache redis://lms-test-redis:6379 --redis-queue redis://lms-test-redis:6379/1`, `bench get-app lms /home/frappe/frappe-bench/apps/lms` (or symlink the mount into `apps/`), `bench install-app lms`, `bench use lms.test`.

- [ ] **Step 3: Verify the bench runs an existing test**

Run: `docker exec lms-test-bench bench --site lms.test run-tests --app lms --test lms/tests/test_video_watch_duration.py 2>/dev/null || docker exec lms-test-bench bench --site lms.test run-tests --module lms.lms.api`
Expected: the chosen existing test module runs (pass or pre-existing-fail is fine — the point is the harness works). Record the working invocation verbatim in the executor notes; every later Python-test step uses it.

- [ ] **Step 4: Commit nothing** (infrastructure only — note the container names in the executor log instead)

---

### Task 1: Backend — asset-keyed watch tracking with `last_position`

**Files:**
- Modify: `lms/lms/doctype/lms_video_watch_duration/lms_video_watch_duration.json` (add field)
- Modify: `lms/lms/api.py` (`track_video_watch_duration` ~line 3450, `track_new_watch_time` ~line 3485)
- Modify: `lms/lms/utils.py` (`get_video_details` ~line 2352)
- Create: `lms/patches/v16_0/prune_blob_watch_rows.py`
- Modify: `lms/patches.txt` (append one line)
- Test: `lms/tests/test_video_watch_duration.py` (new)

**Interfaces:**
- Consumes: existing `LMS Video Watch Duration` fields (`lesson`, `source` Data, `watch_time` Data, `member`).
- Produces: per-video dict contract `{source: str, watch_time: float, last_position?: float, asset?: str}` accepted by `track_video_watch_duration`; when `asset` is present the stored `source` equals the asset name (e.g. `MA-2026-00042`); `get_video_details` rows gain `last_position` (float, seconds); doctype field `last_position` (Float, default 0); patch `lms.patches.v16_0.prune_blob_watch_rows` deletes rows where `source` starts with `blob:`.

- [ ] **Step 1: Write the failing Python tests** — `lms/tests/test_video_watch_duration.py`

```python
class TestVideoWatchDuration(unittest.TestCase):
    def test_track_by_asset_creates_stable_row(self):
        # track_video_watch_duration(lesson, [{"source": "blob:xyz", "asset": "MA-2026-00042",
        #   "watch_time": 30, "next call same asset": {"watch_time": 10, "last_position": 10}}])
        # assert: one row per member+lesson+asset; its source == "MA-2026-00042"
    def test_watch_time_monotonic_last_position_latest(self):
        # first call watch_time=30; second call watch_time=10, last_position=10
        # assert row.watch_time == 30 (max kept) and row.last_position == 10 (latest kept)
    def test_get_video_details_returns_last_position(self):
        # get_video_details(lesson) rows contain "last_position" key with the float value
    def test_prune_patch_removes_blob_rows(self):
        # insert rows with source "blob:abc" and "MA-2026-00042"; run patch.execute()
        # assert blob row gone, asset row present
```

Write real setUp/tearDown with created lesson + user fixtures following `lms/tests/test_discussion_topics.py`'s pattern; users must be created by the test (AGENTS.md).

- [ ] **Step 2: Run to verify failure**

Run: `docker exec lms-test-bench bench --site lms.test run-tests --app lms --test lms/tests/test_video_watch_duration.py` (Task 0's recorded invocation)
Expected: FAIL — `last_position` unknown column / asset not honored.

- [ ] **Step 3: Implement**

- JSON: add `last_position` (Float, default `0`, label `Last Position`) to `lms_video_watch_duration.json` field_order after `watch_time`.
- `track_video_watch_duration`: accept `asset`/`last_position` keys; when `video.get("asset")` is set, use it as the match/store `source`; update branch sets `last_position` unconditionally (latest wins) and `watch_time` only on increase (keep the existing `flt` compare); insert branch (`track_new_watch_time`) sets both.
- `get_video_details`: fetch list gains `"last_position"`.
- Patch `prune_blob_watch_rows.py`: `frappe.db.delete("LMS Video Watch Duration", {"source": ["like", "blob:%"]})`; append `lms.patches.v16_0.prune_blob_watch_rows #22-12-2026` to `lms/patches.txt`.

- [ ] **Step 4: Run tests to verify pass** (same invocation) — Expected: PASS (4/4)

- [ ] **Step 5: Commit**

```bash
git add lms/lms/doctype/lms_video_watch_duration lms/lms/api.py lms/lms/utils.py lms/patches/v16_0/prune_blob_watch_rows.py lms/patches.txt lms/tests/test_video_watch_duration.py
git commit -m "feat(lms): key watch tracking by asset and remember the pause point"
```

---

### Task 2: Frontend — player reports watch progress and resumes at the pause point

**Files:**
- Modify: `frontend/src/components/ProtectedVideoPlayer.vue` (inject tracker; throttled report; resume seek)
- Modify: `frontend/src/pages/Lesson.vue` (provide tracker; merge player reports; skip blob sources in DOM scan; resume wiring)
- Test: `frontend/src/tests/protectedVideoResume.test.ts` (new)

**Interfaces:**
- Consumes: Task 1's `{source, watch_time, last_position}` rows (arrive via `get_video_details` into `lesson.data.videos`).
- Produces: injection key `"lessonVideoTracking"` (exported const `LESSON_VIDEO_TRACKING` from `frontend/src/pages/Lesson.vue` is NOT importable by the player — export it from a new tiny module `frontend/src/utils/lessonVideoTracking.ts`) with shape `{ report(asset: string, position: number, seconds: number): void; resumeFor(asset: string): number; watchedFor(asset: string): number }`; `ProtectedVideoPlayer` injects it optionally (no-op default), calls `report` on `timeupdate` at most every 5 s + on pause + on `ended`, and seeks to `resumeFor(asset)` once after the manifest/`loadedmetadata` fires, through `allowSkipUpTo(target, watchedFor(asset))`.

- [ ] **Step 1: Write the failing Vitest spec** — `frontend/src/tests/protectedVideoResume.test.ts`

Cases (names fixed): `playerReportsToTheTrackerOnTimeupdate`, `reportIsThrottledToFiveSeconds`, `playerResumesAtLastPositionAfterManifest`, `blobSourcesAreNotTrackedDirectly` (Lesson.vue's `getVideoDetails` skips `video.src` starting `blob:`), `resumeSeeksToLastPositionWithoutGuardTrip`. Mount `ProtectedVideoPlayer` with a mocked hls.js (pattern: `frontend/src/tests/` has hls-mocking precedents — follow the existing protected-video player test if one exists, else mock `import('hls.js')` via `vi.mock`). Provide the tracker via `global.provide`.

- [ ] **Step 2: Run to verify failure**

Run: `cd frontend && npx vitest run src/tests/protectedVideoResume.test.ts`
Expected: FAIL — tracker not consumed / no resume seek.

- [ ] **Step 3: Implement** — `lessonVideoTracking.ts` exports the key + a `createLessonVideoTracking()` factory; `Lesson.vue` provides it, feeding `resumeFor`/`watchedFor` from `lesson.data.videos` rows whose `source` equals the asset, and `report` merges into the existing `videoDetails` assembly (player rows keyed by asset replace any DOM-scan row for the same asset; DOM scan skips `blob:` sources). Player: `inject(LESSON_VIDEO_TRACKING, null)`; throttle with a `lastReport` ref; resume seek inside the existing `MANIFEST_PARSED` / `loadedmetadata` branch of `attachSource` using `video.currentTime = allowSkipUpTo(resumeFor(props.asset), watchedFor(props.asset))`.

- [ ] **Step 4: Run to verify pass** — Expected: PASS (5/5). Also run the existing player/Lesson suites: `npx vitest run src/tests/protectedVideoResume.test.ts <existing player/lesson test files touched>` — no regressions.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/utils/lessonVideoTracking.ts frontend/src/components/ProtectedVideoPlayer.vue frontend/src/pages/Lesson.vue frontend/src/tests/protectedVideoResume.test.ts
git commit -m "feat(lms): protected video resumes at the pause point and reports watch progress"
```

---

### Task 3: Backend — `get_continue_learning` API

**Files:**
- Modify: `lms/lms/api.py` (new whitelisted method near `get_my_courses` ~line 4464)
- Test: `lms/tests/test_continue_learning.py` (new)

**Interfaces:**
- Consumes: `LMS Enrollment` fields `member`, `course`, `progress`, `current_lesson`; `get_lesson_index` (`lms/lms/utils.py:505`); course title/image from `LMS Course`.
- Produces: `get_continue_learning() -> list[dict]` (whitelisted, session user), up to 4 entries, each `{course, title, course_image, progress, current_lesson}` where `current_lesson` is the gated "chapter-lesson" index string (never a locked lesson — same gate as `get_course_details`:1835-1842), ordered by enrollment `modified` desc, only published courses, only `progress < 100`, entries without a resolvable lesson keep `current_lesson` as `None`.

- [ ] **Step 1: Write the failing tests** — `lms/tests/test_continue_learning.py`: `returnsInProgressEnrollmentsNewestFirst`, `excludesCompletedCourses`, `excludesUnpublishedCourses`, `gatesCurrentLessonToUnlockedLessons`, `capsAtFourEntries`. Fixture pattern: follow `lms/tests/test_discussion_topics.py` (create users, course, chapters/lessons, enrollments).

- [ ] **Step 2: Run to verify failure** (Task 0 invocation) — Expected: FAIL (method missing).

- [ ] **Step 3: Implement** — `@frappe.whitelist()` `get_continue_learning()`; one `frappe.get_all` over LMS Enrollment (filters member/published/progress<100, order_by modified desc, limit 4) joined with course title/image + the lesson gate per enrollment.

- [ ] **Step 4: Run to verify pass** — Expected: PASS (5/5).

- [ ] **Step 5: Commit**

```bash
git add lms/lms/api.py lms/tests/test_continue_learning.py
git commit -m "feat(lms): the continue-learning feed for the learner home"
```

---

### Task 4: Frontend — Continue Learning widget on StudentHome

**Files:**
- Create: `frontend/src/components/ContinueLearning.vue`
- Modify: `frontend/src/pages/Home/StudentHome.vue` (render first, above `<UpcomingEvaluations>` at line 4)
- Test: `frontend/src/tests/continueLearningWidget.test.ts` (new)

**Interfaces:**
- Consumes: Task 3's `get_continue_learning` rows; routes `Lesson` (`{name:'Lesson', params:{courseName, chapterNumber: idx.split('-')[0], lessonNumber: idx.split('-')[1]}}`) and `CourseDetail` (per `CourseCardOverlay.vue:17-40` pattern).
- Produces: component renders nothing when the API returns `[]`; renders up to 4 cards each with title, progress bar (progress value), and "Resume"/"Start" label (`__()`-wrapped) navigating to `Lesson` when `current_lesson` is set, else `CourseDetail`.

- [ ] **Step 1: Write the failing Vitest spec** — cases: `hiddenWhenNothingInProgress`, `rendersCardsWithProgressAndResumeTarget`, `navigatesToTheGatedCurrentLesson`, `capAtFourCards`. Mock `lms.lms.api.get_continue_learning` (mock `@/utils/apiClient`-style call the same way `continueCoursePanel.test.ts` mocks its resource).

- [ ] **Step 2: Run to verify failure** — `npx vitest run src/tests/continueLearningWidget.test.ts` — Expected: FAIL (component missing).

- [ ] **Step 3: Implement** — frappe-ui components first (`ProgressBar`/card classes consistent with `CourseCard`); mount in `StudentHome.vue` above UpcomingEvaluations.

- [ ] **Step 4: Run to verify pass** + the Home suite files touched — no regressions.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/ContinueLearning.vue frontend/src/pages/Home/StudentHome.vue frontend/src/tests/continueLearningWidget.test.ts
git commit -m "feat(lms): continue-learning widget on the learner home"
```

---

### Task 5: Frontend — lesson completion surface

**Files:**
- Modify: `frontend/src/pages/Lesson.vue` (completion panel after `markProgress` success)
- Create: `frontend/src/components/LessonCompleteCard.vue`
- Test: `frontend/src/tests/lessonCompleteCard.test.ts` (new)

**Interfaces:**
- Consumes: `markProgress`'s returned progress (Lesson.vue:737-786), membership fields `certificate`/`purchased_certificate` (shape per `lms/lms/utils.py:232-256`), next-lesson target already computed for `LessonNavButtons`.
- Produces: `LessonCompleteCard` props `{ progress: number, certificateReady: boolean, nextLesson: {chapterNumber: number, lessonNumber: number} | null }`, emits `next`; Lesson.vue shows it on a completed lesson transition, hides once the learner navigates; certificate button only when `certificateReady`, linking to the existing certificate download path (`frontend/src/utils/certificate.js` helper), labeled with `__()` strings; manual click only — no autoplay/countdown.

- [ ] **Step 1: Write the failing Vitest spec** — cases: `showsProgressRingAndNextLesson`, `nextLessonClickEmitsAndNavigates`, `certificatePromptOnlyWithCertificate`, `hiddenWithoutNextLessonShowsCourseLink`. 

- [ ] **Step 2: Run to verify failure** — Expected: FAIL (component missing).

- [ ] **Step 3: Implement** — progress ring as an SVG circle (no new dependency); wire into Lesson.vue's post-`markProgress` flow (show once per completion event).

- [ ] **Step 4: Run to verify pass** + Lesson.vue's existing suites — no regressions.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/LessonCompleteCard.vue frontend/src/pages/Lesson.vue frontend/src/tests/lessonCompleteCard.test.ts
git commit -m "feat(lms): completion card with progress ring, manual next and certificate prompt"
```

---

### Task 6: Backend — caption storage and gated serving

**Files:**
- Create: `lms/lms/doctype/lms_media_caption/lms_media_caption.json` (+ `.py` controller)
- Modify: `lms/lms/doctype/lms_media_asset/lms_media_asset.json` (add `captions` Table field)
- Modify: `lms/lms/api_media.py` (two new endpoints near `get_media_key` ~line 741)
- Test: `lms/tests/test_media_captions.py` (new)

**Interfaces:**
- Consumes: `can_play_media(asset, user)` (api_media.py:484), `_verify_playback_token(asset, pt)` (:635), `_media_response(body, content_type, filename)` (:689), rate-limit constants pattern (:458-461).
- Produces: child doctype `LMS Media Caption` fields `language_code` (Data, reqd, BCP-47 e.g. `en`, `hi`), `label` (Data, reqd), `caption_file` (Attach, reqd); parent field `captions` (Table → LMS Media Caption) on LMS Media Asset; `get_media_captions(asset) -> Response` (guest GET + rate limit `CAPTION_RATE = 3600/h`, JSON body `[{language_code, label, url}]` where `url = /api/method/lms.lms.api_media.get_media_caption?asset=…&lang=…&pt=…`, gated by `can_play_media`); `get_media_caption(asset, lang, pt) -> Response` (guest GET + rate limit, `_verify_playback_token`, finds the child row by `language_code == lang`, reads the attached file from disk, serves `text/vtt` via `_media_response`, 404 when the row or file is missing).

- [ ] **Step 1: Write the failing tests** — `lms/tests/test_media_captions.py`: `caption_listing_requires_entitlement` (PermissionError without access), `caption_list_embeds_tokenized_urls`, `caption_serves_vtt_content_type` (assert `text/vtt` + inline disposition), `caption_requires_valid_token` (bad `pt` → PermissionError), `unknown_language_404s`. Fixture: create asset (Ready), attach a tiny VTT file (`WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nhello`), child row, user entitlements per `can_play_media` branches.

- [ ] **Step 2: Run to verify failure** — Expected: FAIL (endpoints/doctype missing).

- [ ] **Step 3: Implement** — JSON + controller per the shapes above; endpoints follow the `get_media_key` pattern exactly (token query param `pt`); read the attached file via `frappe.utils.file_manager.get_file_path` on the child row's `caption_file`.

- [ ] **Step 4: `bench migrate` then run tests to verify pass** — migrate first (new doctype), then Expected: PASS (5/5).

- [ ] **Step 5: Commit**

```bash
git add lms/lms/doctype/lms_media_caption lms/lms/doctype/lms_media_asset/lms_media_asset.json lms/lms/api_media.py lms/tests/test_media_captions.py
git commit -m "feat(lms): gated multi-language caption tracks for media assets"
```

---

### Task 7: Caption upload endpoint + editor UI

**Files:**
- Modify: `lms/lms/api_media.py` (new POST endpoint `add_media_caption`)
- Modify: `frontend/src/utils/protectedVideo.ts` (edit view gains caption rows)
- Check/Modify: `lms/lms/uploads.py` (ensure `.vtt` passes upload validation — upstream's new chunked upload validator)
- Test: `lms/tests/test_media_caption_upload.py` (new); `frontend/src/tests/protectedVideoCaptions.test.ts` (new)

**Interfaces:**
- Consumes: Task 6's child doctype; `uploadFile` from `frontend/src/utils/chunkedUpload.ts:58` (endpoint `lms.lms.uploads.upload_file`); `createUploadField` pattern from `protectedVideo.ts:121-146`.
- Produces: `add_media_caption(asset, language_code, label, file_name) -> dict` (POST, `can_play_media`-adjacent authoring gate: caller must be asset owner or Moderator — reuse the exact check `init_media_upload` uses), creating the child row pointing at the uploaded private File; editor block's config form gains a caption list (rows: language code, label, file picker accepting `.vtt`) saved onto the asset immediately (asset is the shared store — every lesson using the asset gets the captions).

- [ ] **Step 1: Write the failing Python tests** — `test_caption_upload_creates_child_row`, `caption_upload_rejected_for_non_owner`, `caption_upload_validates_vtt_extension`. Check `lms/lms/uploads.py`'s extension whitelist first; add `.vtt` if absent (test pins it).
- [ ] **Step 2: Run to verify failure** — Expected: FAIL.
- [ ] **Step 3: Implement** backend endpoint + whitelist change.
- [ ] **Step 4: Run to verify pass.**
- [ ] **Step 5: Write the failing Vitest spec** — `frontend/src/tests/protectedVideoCaptions.test.ts`: `editViewListsCaptionsFromAsset`, `uploadingVttCallsAddMediaCaption`, `vttFilesAcceptedByPicker`. Implement the editor rows; run to pass.
- [ ] **Step 6: Commit**

```bash
git add lms/lms/api_media.py lms/lms/uploads.py lms/tests/test_media_caption_upload.py frontend/src/utils/protectedVideo.ts frontend/src/tests/protectedVideoCaptions.test.ts
git commit -m "feat(lms): upload and manage caption tracks from the video block editor"
```

---

### Task 8: Player CC menu and track wiring

**Files:**
- Create: `frontend/src/utils/mediaCaptions.ts` (fetch + state composable)
- Modify: `frontend/src/components/ProtectedVideoPlayer.vue` (CC button between speed select ~line 154 and fullscreen ~line 156; `<track>` elements on the template `<video>` at :9-20)
- Test: `frontend/src/tests/playerCaptionsMenu.test.ts` (new)

**Interfaces:**
- Consumes: Task 6's `get_media_captions`/`get_media_caption`; the player's existing 401/403 remint flow (`mediaClient.ts:13 isAuthFailure`) for list-fetch retries.
- Produces: `useCaptions(asset: string)` returning `{ tracks: Ref<{language_code, label, url}[]>, active: Ref<string | null>, select(lang: string | null): void }`; CC button renders only when `tracks.length`; `<track kind="subtitles" :srclang :label :src>` rendered per track with `:src` set only for the active language (browser fetches on demand — the gated URL does the auth); default off (no track active on load).

- [ ] **Step 1: Write the failing Vitest spec** — cases: `ccButtonHiddenWithoutTracks`, `ccMenuListsLanguages`, `selectingLanguageSetsTrackSrc`, `noTrackActiveByDefault`, `emptyCaptionListFromAssetOmitsMenu`.
- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement** — composable + button/menu + `<track>` wiring (add/remove the active `<track>` element by keying on `active`).
- [ ] **Step 4: Run to verify pass** + existing player suites — no regressions.
- [ ] **Step 5: Commit**

```bash
git add frontend/src/utils/mediaCaptions.ts frontend/src/components/ProtectedVideoPlayer.vue frontend/src/tests/playerCaptionsMenu.test.ts
git commit -m "feat(lms): caption language menu on the protected video player"
```

---

### Task 9: Mobile polish — bounded fixes

**Files:**
- Modify: `frontend/src/pages/Lesson.vue` + `frontend/src/components/ProtectedVideoPlayer.vue` + `frontend/src/components/Modals/QuizInVideo.vue` (sized fixes only)
- Test: `frontend/src/tests/mobileLessonPolish.test.ts` (new, DOM-level assertions)

**Interfaces:**
- Consumes: existing mobile detection (`isMobile` in App.vue:85-86) and lesson layout classes.
- Produces: (a) lesson nav + player control hit targets ≥ 44px on mobile widths; (b) lesson prev/next bar sticky at the bottom on mobile; (c) player controls bar wraps within 360px; (d) QuizInVideo overlay usable in landscape (no control overlap). Each fix carries a DOM/CSS-class assertion in the spec; visual verification happens in Task 10.

- [ ] **Step 1: Write the failing Vitest spec** — mount at `global.innerWidth = 360` (jsdom resize stubs as in existing responsive tests) asserting the classes/min-sizes above.
- [ ] **Step 2: Run to verify failure.**
- [ ] **Step 3: Implement** the four bounded fixes (tailwind classes consistent with the design system; no new deps).
- [ ] **Step 4: Run to verify pass** + the three touched components' suites.
- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/Lesson.vue frontend/src/components/ProtectedVideoPlayer.vue frontend/src/components/Modals/QuizInVideo.vue frontend/src/tests/mobileLessonPolish.test.ts
git commit -m "feat(lms): mobile lesson, player and quiz-in-video polish at 360px"
```

---

### Task 10: Playwright 360px acceptance gate

**Files:**
- Create: `e2e/specs/lesson-mobile-360.spec.ts` (path per existing `e2e/` layout)
- Modify: nothing else

**Interfaces:**
- Consumes: the seeded demo site from the existing `yarn test-local` setup (e2e/README or playwright config's storageState); Tasks 2, 5, 8, 9's surfaces.
- Produces: the spec runs at viewport 360×740 over (1) a lesson page with a protected video — resume chip appears and seek lands at the pause point; (2) the completion card shows after seek-to-end with a working Next; (3) the CC menu opens and switches language; (4) quiz-in-video overlay opens in landscape (viewport 740×360) without overlapping controls. All four are the Phase-1 mobile acceptance criteria.

- [ ] **Step 1: Write the spec** (assertions on visible elements + computed touch-target sizes from Task 9's classes).
- [ ] **Step 2: Run** `yarn test-local` (project root) — Expected: the new spec passes alongside existing suites.
- [ ] **Step 3: Fix what it catches** (bounded: only regressions within Tasks 2/5/8/9 surfaces).
- [ ] **Step 4: Commit**

```bash
git add e2e/specs/lesson-mobile-360.spec.ts
git commit -m "test(lms): 360px mobile acceptance gate for phase 1 surfaces"
```

---

### Task 11: Full verification + deploy note

- [ ] **Step 1:** `cd frontend && npx vitest run` — Expected: full suite green (≥2763 + new).
- [ ] **Step 2:** bench: run the Python test files from Tasks 1/3/6/7 — Expected: green.
- [ ] **Step 3:** `npx --yes yarn build` (frontend) — Expected: green.
- [ ] **Step 4:** `grep -rn "TODO\|FIXME\|placeholder\|stub" <changed files>` — Expected: no matches.
- [ ] **Step 5:** Report; deploy happens through the wrapper `LMS_APP_REV` bump per `docs/superpowers/specs/2026-12-22-multimedia-ux-design.md` constraints — separate from this plan's commits.
