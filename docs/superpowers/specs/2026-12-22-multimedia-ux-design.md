# Multimedia Tools & Learner Experience — Program Design

Date: 22-12-2026 · Status: awaiting approval · Repo: `cilms/customizations` (fork of frappe/lms v16.8.0)

## Intent and why

The fork already carries a deep media stack: protected HLS/AES video (chunked upload,
ffmpeg ladder, HMAC playback tokens, anti-skip guards), audio playback, SCORM 1.2,
timestamped quiz-in-video, watermark-protected documents, DOCX/quiz-paper import,
dark mode and mobile pages. What it lacks is the layer around that stack — the tools
to *produce* media comfortably, the accessibility and offline affordances to *consume*
it anywhere, and the "pick up where you left off" continuity a Coursera-style
experience expects. Learners are construction professionals on phones, often on
flaky site connections; instructors run compliance-style training with pass-mark
quizzes. The goal: close the eight gaps Amit selected, learner-first, without
regressing the protected-media guarantees.

## Decided (Amit's answers, 22-12-2026)

- **Focus:** both sides, learner-first — learner-facing wins ship before authoring tools.
- **Multimedia gaps:** captions & subtitles · recording tools · SCORM 2004/xAPI · interactive video.
- **UX wins:** resume & continue · offline/PWA · global search · mobile polish.
- **Feel:** Coursera-style — professional, video-first, progress-focused.

## Approaches considered

1. **One big-bang build of all eight features** — rejected: weeks of invisible
   progress, an unreviewable diff on a production-serving fork, and the learner
   value arrives last.
2. **Feature-by-feature, no phasing** — rejected: no coherent learner-visible
   milestone; each feature lands half-connected to the next.
3. **Four learner-first phases (chosen)** — each phase is a shippable,
   deployable increment on its own; learner value lands in phase 1, the heaviest
   build (offline/PWA) stands on the media foundation of phases 1–2, and the two
   most isolated authoring features close the program.

## The four phases

### Phase 1 — Continuity + captions (learner-first)
1. **Resume & continue.** Track where a learner stopped per lesson (video position
   via `lms_video_watch_duration`), and build a **new** learner-facing
   cross-course "continue learning" widget on Home — the existing
   ContinueCoursePanel is the *author* onboarding panel and stays untouched.
   Lesson pages offer "resume at 04:12"; on completion a progress ring with a
   manual **Next lesson** button and a certificate prompt on course completion
   (no autoplay). Last seen = the existing `current_lesson`.
2. **Protected-video resume fix (prerequisite).** Watch-duration rows are keyed
   by the raw `video.src`, which for the protected player is an ephemeral
   per-mount `blob:` URL — resume silently never worked for protected HLS
   (the flagship type) and junk rows accumulate. Re-key tracking by asset name,
   rewire the skip-guard matching in Lesson.vue, and ship an orphaned-row
   cleanup patch in `lms/patches/v16_0/`.
3. **Captions & subtitles.** Multi-language from day one: WebVTT tracks carry
   BCP-47 language + label as children of LMS Media Asset, uploaded in the
   lesson video block, served through a **gated** endpoint (captions leak
   dialogue — same HMAC-token treatment as segments, not plain `/files`), with
   a language menu in ProtectedVideoPlayer and `<track>` wiring for HLS via
   hls.js. Video assets only in Phase 1 (audio transcripts are a different
   render surface, later phase). Guest lessons show captions exactly when the
   guest can play the video (same entitlement check as playback).
4. **Mobile polish.** Bounded acceptance gate, not an open audit: Playwright at
   360px over the lesson page, the protected player and the quiz surfaces
   (lesson quiz page and the quiz-in-video overlay in landscape); touch targets
   ≥ 44px, sticky lesson nav, player controls within thumb reach.

### Phase 2 — Voice + findability
4. **Recording tools.** Instructor audio/video narration recorded in the lesson
   editor straight into the chunked media pipeline (`MediaRecorder` →
   `mediaUpload.ts`); learner spoken answers for audio assignments (the
   assignment type exists; record + re-record + playback, submission flows
   through the upstream chunked upload path).
5. **Global search.** One sidebar search box; server-side search across courses,
   lessons and batches with permission filtering through `lms/lms/permissions.py`
   helpers, debounced results page.

### Phase 3 — Offline
6. **Service worker + offline lessons.** Cache the SPA shell, visited lessons and
   non-protected media; progress/quiz answers queue offline and sync on
   reconnect. **Constraint:** protected HLS stays online-only — segments are
   AES-gated behind 300-second playback tokens, which cannot be minted offline;
   faking that would weaken the DRM posture. This is the biggest build of the
   program and deliberately sits after the media work.

### Phase 4 — Authoring depth
7. **SCORM 2004 / xAPI.** Extend `scorm_bridge.js` with 2004 cmi elements and a
   queued xAPI statement reporter; statements land in a `LMS xAPI Statement`
   DocType (a report surface, **not** a full LRS server — stated scope).
8. **Interactive video.** Chapters menu on the protected player; branching
   (pass/fail jump targets) on quiz-in-video; clickable hotspots as an editor
   block. Beyond today's timestamped quizzes, not a replacement.

## My suggested build order (the "what is your suggestion" answer)

**Phase 1 first, as one build; then 2 → 3 → 4, one phase per design+plan pass.**
Calls made on the builder's open questions, pending Amit's confirmation
(recommendations offered 22-12-2026, unanswered — flip any of them):
resume jumps to **where they paused** (new last-position field + small patch;
furthest-watched stays for completion logic); captions are **multi-language
from day one**; completion guidance is **manual next, no autoplay**.
Rationale: Phase 1 is the highest learner value for the least risk and exercises
three subsystems (progress, media serving, layout) without new browser APIs;
recording (4) shares the upload plumbing captions (2) harden, so it follows
naturally; offline (6) is the largest and benefits from everything before it;
SCORM 2004/xAPI (7) and interactive video (8) are isolated authoring features
that nobody is blocked waiting for. Each later phase gets its own short design
+ plan before code, per the workflow.

## Goals / non-goals / anti-goals

- **Goals:** the eight features above, each with tests that fail without the
  change, shipped to both estates through the wrapper-revision deploy path.
- **Non-goals:** a native mobile app; a standalone LRS server; DRM beyond the
  existing AES/HMAC scheme; live-streaming; course-content generation by AI.
- **Anti-goals (failure even if it works):** captions or any learner content
  served ungated (`/private/files` or public `/files`); a service worker that
  serves stale lessons as fresh; progress that double-counts on reconnect;
  breaking the existing SCORM 1.2 bridge or the upstream chunked-upload path.

## Constraints

- Conventions from `AGENTS.md`: permission checks via `lms/lms/permissions.py`
  helpers; validation in DocType controllers; patches in `lms/patches/v16_0/` for
  schema affecting existing sites; frappe-ui components before custom markup;
  `__()` / `_()` on user-visible strings; desktop and mobile checked together.
- Guest-reachable endpoints need rate limits and must never leak content.
- Deploys reach estates only via a wrapper `LMS_APP_REV` bump + manual ubs2
  deploy (hs auto-deploys on wrapper-main push); batched, smoke-checked.
- IST timezone everywhere; ₹ / `en-IN` number formatting on any new surface.

## Left to the builder

Exact DocType shapes (caption track child table vs sibling doctype), the
service-worker caching strategy (precache vs runtime-first per route class),
xAPI statement schema, the branching model for quiz-in-video, and the phasing of
frontend tests — these are plan-level decisions for the implementing pass, made
under the constraints above.
