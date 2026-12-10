# Editor package 1 Implementation Plan — SVG block, callouts, super/subscript, quiz export

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship package 1 of the course-editor work: an inline SVG block, a callout block, superscript/subscript inline tools, and a quiz-submission export (xlsx summary + answers sheets).

**Architecture:** New EditorJS block plugins join the fork's existing custom-block pattern (quiz/pdf/audio precedents); SVG passes a new server-side allowlist sanitizer on save (Lesson controller) AND a DOMPurify SVG profile at render; the export mirrors the dashboard-export pipeline (`send_grid`, same access as the Quiz Submissions list).

**Tech Stack:** EditorJS (fork's custom block/inline-tool pattern), DOMPurify, lxml (server sanitizer), openpyxl via `send_grid`, vitest, frappe TestCase.

**Spec:** `docs/superpowers/specs/2026-12-10-editor-svg-quiz-export-design.md`

## Global Constraints

- User-readable strings: `__()` in Vue, `_()` in Python. Never edit `lms/locale/`.
- Every SVG path is sanitized at BOTH layers — server on save (`sanitize_svg`), client at render (`safeSvg` directive, DOMPurify `USE_PROFILES {svg: true, svgFilters: true}`). Neither layer may be skipped or weakened.
- SVG allowlist tags (exact): `svg, g, path, rect, circle, ellipse, line, polyline, polygon, text, tspan, defs, linearGradient, radialGradient, stop, title, desc, symbol, use, marker, clipPath, mask, pattern, filter, feGaussianBlur, feOffset, feBlend, feFlood, feComposite, feMerge, feMergeNode`. Everything else is dropped. `script`, `foreignObject`, `on*` attributes, non-`#`-local `href`/`xlink:href`, non-local `url()`, and `javascript:` anywhere are stripped.
- No DocType schema changes, no patches.txt entries, no new dependencies beyond what's installed (lxml is in the frappe env; DOMPurify and EditorJS are already frontend deps).
- Block data contracts (exact): `svgBlock` → `{markup?: string, file_url?: string, caption?: string}`; `callout` → `{variant: 'info'|'tip'|'warning'|'danger', text: string}`.
- Export: 10,000-row cap, times `dd/MM/yyyy HH:mm` in the site clock, file via `send_grid` + `downloadMethodFile` like the dashboard exports. CSV = Summary sheet only.
- Brand: no font-family or colour-picker tools; callout variants use the design-system tokens.
- Python tests follow `lms/tests/` conventions (frappe TestCase; tests create the users they act as). **No local bench exists** — python test EXECUTION is verified in CI; each python task additionally runs a standalone smoke of its pure function with `frappe` stubbed (exact command in the task).
- Frontend tests: `cd frontend && yarn test <path-to-test-file>` (vitest single run).
- Conventional Commits, one commit per task. Pre-commit runs ruff/prettier/eslint — if a hook changes a file, re-stage and recommit.

## Review Focus

1. A multi-MB pasted SVG must not hang the editor or save — save refuses pastes over 1 MB with a clear message. (Pinned: Task 3 vitest rejects an oversized paste before EditorJS saves.)
2. `svgBlock.file_url` pointing at a missing or non-SVG file must show a one-line fallback in the lesson, never a blank or a crash. (Pinned: Task 3 vitest on the fallback render.)
3. An export whose filters match zero submissions must still download a headers-only file, not error. (Pinned: Task 6 smoke on `quiz_export_rows` with an empty list.)
4. `<sup>`/`<sub>` inside a header or table cell must survive a save-and-reload round trip through both sanitizer layers. (Pinned: Task 5 vitest round-trip through `sanitizeEditorJs`.)
5. Callout text pasted with raw HTML (`<script>`/`<img onerror>`) renders as plain escaped text. (Pinned: Task 4 vitest.)

---

### Task 1: Server-side SVG sanitizer

**Files:**
- Modify: `lms/lms/html_sanitizer.py`
- Test: `lms/tests/test_svg_sanitizer.py` (frappe TestCase, pending-CI)
- Smoke: `/tmp/svg_smoke.py` (standalone, frappe stubbed — verification step, not committed)

**Interfaces:**
- Produces: `sanitize_svg(markup: str) -> str` — parses with `lxml.etree` (`resolve_entities=False`, `no_network=True`, reject huge input >1_000_000 chars with `frappe.throw`), walks the tree, drops non-allowlisted elements/attributes, strips `on*` handlers, reduces every `href`/`xlink:href` to `#`-local values only, drops `url()` refs that don't target an in-document `#id`, removes `javascript:` URIs anywhere, returns serialized SVG markup. Malformed/empty markup returns `""`.

- [ ] **Step 1: Write the failing test** — `lms/tests/test_svg_sanitizer.py`, frappe unittest importing `from lms.lms.html_sanitizer import sanitize_svg`; cases: `<svg><script>alert(1)</script><rect/></svg>` → script gone, rect kept; `onload` attribute stripped; `xlink:href="https://evil"` and `href="javascript:x"` stripped while `href="#a"` kept; `fill="url(#grad)"` kept, `fill="url(https://evil)"` dropped; `<foreignObject>` dropped; `<text>/<tspan>/<linearGradient>/<stop>` kept; markup >1_000_000 chars raises.
- [ ] **Step 2: Standalone smoke (fails first)** — `python3 -I /tmp/svg_smoke.py`: stub `frappe` module in `sys.modules` (`types.ModuleType`, `frappe.throw = raises ValueError`), import `sanitize_svg`, assert the same attack/rehape pairs as the test. Run: `python3 -I /tmp/svg_smoke.py`. Expected: ImportError first (function missing).
- [ ] **Step 3: Implement `sanitize_svg`** in `html_sanitizer.py` per the algorithm above (lxml walker; the allowlist is the spec's exact tag list as a module constant `SVG_TAGS`).
- [ ] **Step 4: Smoke passes** — `python3 -I /tmp/svg_smoke.py` exits 0 on all pairs.
- [ ] **Step 5: `python3 -m py_compile lms/lms/html_sanitizer.py lms/tests/test_svg_sanitizer.py`** — clean.
- [ ] **Step 6: Commit** — `feat(lms): the svg sanitizer the lessons save through`

### Task 2: Sanitize svgBlock data on every lesson save

**Files:**
- Modify: `lms/lms/html_sanitizer.py` (add `sanitize_lesson_svg_blocks`)
- Modify: `lms/lms/doctype/lms_lesson/lms_lesson.py` (`validate` calls it — verify exact path with `grep -rn "class Lesson" lms/lms/doctype | head`)
- Test: `lms/tests/test_lesson_svg_sanitization.py` (frappe TestCase, pending-CI)

**Interfaces:**
- Consumes: Task 1 `sanitize_svg`.
- Produces: `sanitize_lesson_svg_blocks(content: dict | str | None) -> dict | str | None` — accepts the EditorJS JSON as stored on `Lesson.content` (dict or JSON string, preserves input type), walks `blocks`, and for every `type == "svgBlock"` with a `markup` string replaces it with `sanitize_svg(markup)` (empty result drops the block's markup key, keeping the block harmless). Non-svg blocks pass through untouched.

- [ ] **Step 1: Write the failing test** — save-path test: a Lesson whose content JSON carries `svgBlock` markup with `<script>` comes out of `validate` clean; a non-svg block is byte-identical; a JSON-string input returns a JSON string.
- [ ] **Step 2: Standalone smoke of `sanitize_lesson_svg_blocks`** (same stub pattern; include a nested-structure fixture with svgBlock + markdownBlock + codeBlock). Run: `python3 -I /tmp/svg_smoke.py` (extend the file). Expected: fails (function missing).
- [ ] **Step 3: Implement** the walker in `html_sanitizer.py`; call it from the Lesson controller's `validate` on `self.content`.
- [ ] **Step 4: Smoke passes**; **Step 5: py_compile clean**; **Step 6: Commit** — `feat(lms): lessons sanitize their svg blocks on save`

### Task 3: svgBlock editor plugin + learner render

**Files:**
- Create: the `svgBlock` EditorJS plugin — place beside the existing custom block classes (find them: `grep -rn "protected_video" frontend/src/utils | head`; follow that class's exact shape: `static get toolbox`, `render()`, `save()`, `validate()`).
- Create: `frontend/src/components/SvgBlockView.vue` — the one renderer used by editor preview AND learner page: props `{markup, fileUrl, caption}`; renders sanitized inline SVG via the new directive; `file_url` path fetches the file then sanitizes the fetched markup; missing/unfetchable/non-SVG file renders the one-line fallback `__('This diagram could not be displayed.')`; click opens the full-size view in the app's existing dialog pattern.
- Create: `frontend/src/directives/safeSvg.ts` — DOMPurify `USE_PROFILES {svg: true, svgFilters: true}`; register globally beside `safeHtml` (find its registration: `grep -rn "safeHtml" frontend/src/main.ts frontend/src/*.ts | head`).
- Modify: `frontend/src/utils/index.js` — register `svgBlock` in the block list (~lines 141–344); extend `sanitizeEditorJs` (~line 896) so a `svgBlock.markup` string is sanitized with the SVG profile instead of the default profile (the code-block exemption is the precedent); extend the upload-time SVG check (~lines 854–873) only where the paste path needs the 1 MB refusal (upload path keeps its existing blacklist).
- Modify: `frontend/src/components/UploadPlugin.vue:72-81` — add `svg` to allowed extensions.
- Modify: `frontend/src/components/LessonContent.vue` — dispatch `svgBlock` to `SvgBlockView` (follow the audio/pdf dispatch).
- Test: `frontend/src/tests/svgBlock.test.ts`

**Interfaces:**
- Consumes: nothing server-side (the editor emits `{markup?, file_url?, caption?}`; Task 2 sanitizes on save).
- Produces: block type `"svgBlock"` with the data contract above; `SvgBlockView` used verbatim by Task 3's learner path and available for reuse.

- [ ] **Step 1: Write the failing vitest** — cases: paste >1 MB → save refused with the size message; `svgBlock` round-trips `{markup, caption}` through `sanitizeEditorJs` with markup SVG-profile-sanitized (a `<script>` inside markup does not survive) while `caption` keeps default sanitization; `SvgBlockView` renders sanitized shapes for markup; file_url of a non-SVG/404 shows the fallback line; a live `<svg onload=alert(1)><circle/></svg>` renders a `circle` and no `onload`.
- [ ] **Step 2: Run** `cd frontend && yarn test src/tests/svgBlock.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement** plugin, directive, view, registrations, dispatch, upload allowlist.
- [ ] **Step 4: Run again.** Expected: PASS.
- [ ] **Step 5: Commit** — `feat(frontend): the svg block lessons render inline`

### Task 4: Callout block

**Files:**
- Create: `callout` EditorJS plugin (beside svgBlock from Task 3) with a variant picker (four fixed options) and a text input accepting inline markdown.
- Create: `frontend/src/components/CalloutBlock.vue` — one component for editor preview and learner render: styled box, per-variant icon + accent from the design-system tokens, text rendered exactly like the markdown block renders inline content.
- Modify: `frontend/src/utils/index.js` — register the block; extend `sanitizeEditorJs` for `callout.text` (default string sanitization; raw HTML must arrive escaped/plain).
- Modify: `frontend/src/components/LessonContent.vue` — dispatch `callout`.
- Test: `frontend/src/tests/calloutBlock.test.ts`

- [ ] **Step 1: Write the failing vitest** — four variants render their distinct class/icon; text with `<script>alert(1)</script>` and `<img onerror>` renders escaped plain text; bad `variant` value falls back to `info`; round-trip through `sanitizeEditorJs` keeps the text.
- [ ] **Step 2: Run** `cd frontend && yarn test src/tests/calloutBlock.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** **Step 4: Run again.** Expected: PASS.
- [ ] **Step 5: Commit** — `feat(frontend): the callout block lessons use for asides`

### Task 5: Superscript / subscript inline tools

**Files:**
- Create: `frontend/src/utils/inline/Superscript.ts`, `frontend/src/utils/inline/Subscript.ts` — follow the existing custom inline tools' exact class shape (`ls frontend/src/utils/inline/`).
- Modify: `frontend/src/utils/index.js` — register both in the inline toolbar order (~lines 125–135, after strikethrough); extend `sanitizeEditorJs`'s allowed tags with `sup, sub` (verify against its current list first).
- Modify: `lms/lms/html_sanitizer.py` — `sanitize_rich_text`'s allowlist gains `sup, sub` if missing (check `FORM_CONTROL_TAGS` / the tags it passes to the framework sanitizer).
- Test: `frontend/src/tests/supSubInline.test.ts`; `lms/tests/test_sup_sub_sanitization.py` (pending-CI)

**Interfaces:**
- Produces: inline tools wrapping selection in `<sup>`/`<sub>` (EditorJS `save` output), allowed by both sanitizer layers.

- [ ] **Step 1: Write the failing vitest** — round-trip: header-block text `x<sup>2</sup>` and table-cell text `H<sub>2</sub>O` survive `sanitizeEditorJs` unchanged; a `<sup onclick=...>` loses the handler keeping the tag.
- [ ] **Step 2: Run** `cd frontend && yarn test src/tests/supSubInline.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement** the two tools + both allowlist additions.
- [ ] **Step 4: Run again.** Expected: PASS. **Step 5: py_compile + smoke** (extend `/tmp/svg_smoke.py`: `sanitize_rich_text("<sup>2</sup>")` keeps the tag, strips `on` handlers).
- [ ] **Step 6: Commit** — `feat(frontend): superscript and subscript in the lesson toolbar`

### Task 6: Quiz-submission export (server)

**Files:**
- Modify: `lms/lms/downloads.py` — `send_grid(..., extra_sheets: list[tuple[str, list[str], list[list]]] | None = None)`: xlsx gains the sheets after the first; csv ignores them. Existing callers unchanged.
- Create: `lms/lms/dashboard/quiz.py` — `export_quiz_submissions` (whitelisted, decorated exactly like `export_course_students` at `lms/lms/dashboard/course.py:212`) with signature `(quiz: str | None = None, member: str | None = None, course: str | None = None, order_by: str | None = None, order: str | None = None, file_format: str = "xlsx") -> None`. Same access as the Quiz Submissions list (find its check: `grep -rn "LMS Quiz Submission" lms/lms/permissions.py lms/lms/api.py | head`); learners refused.
- Test: `lms/tests/api/test_quiz_submission_export.py` (frappe TestCase, pending-CI — create its own staff + learner users)

**Interfaces:**
- Consumes: `send_grid`, `LMS Quiz Submission` + child `LMS Quiz Result` fields (`member, member_name, score, score_out_of, percentage, passing_percentage, quiz_title, submission_reason, violation_count, creation`; result: `question_name, question_type, answer, is_correct, marks, marks_out_of`).
- Produces: `quiz_export_rows(submissions: list[dict], results_by_submission: dict[str, list[dict]]) -> tuple[list[list], list[list]]` — pure function returning (summary_rows, answer_rows): summary = member, member_name, quiz_title, score, score_out_of, percentage, "Pass"/"Fail" against passing_percentage, submission_reason, violation_count, `dd/MM/yyyy HH:mm` creation; answers = one row per member×question (member, question_name, question_type, answer, is_correct, marks, marks_out_of). Endpoint wires: fetch via the list's filters, cap 10,000, call `send_grid(stem, summary_header, summary_rows, file_format, "Summary", extra_sheets=[("Answers", answers_header, answer_rows)] if xlsx)`.

- [ ] **Step 1: Write the failing test** — staff user exports their quiz's submissions (xlsx: both sheets' headers + a pass and a fail row; csv: summary only); zero matches → headers-only; learner user → refused; sort order respected.
- [ ] **Step 2: Standalone smoke of `quiz_export_rows`** (`python3 -I /tmp/svg_smoke.py` extended; empty list → `([], [])`; pass/fail boundary at `percentage == passing_percentage`). Expected: fails (missing).
- [ ] **Step 3: Implement** `quiz_export_rows` + `extra_sheets` + endpoint.
- [ ] **Step 4: Smoke passes; py_compile clean.**
- [ ] **Step 5: Commit** — `feat(lms): the quiz submission export for staff`

### Task 7: Export button (frontend)

**Files:**
- Modify: `frontend/src/pages/QuizSubmissions.vue` — an Export xlsx/csv control in the toolbar that calls `downloadMethodFile` (`frontend/src/utils/dashboard/export.ts:238`) with the current `filters` + sort + `file_format`.
- Test: `frontend/src/tests/quizSubmissionExport.test.ts`

- [ ] **Step 1: Write the failing vitest** — button visible to staff; click calls `downloadMethodFile` with `lms.lms.dashboard.quiz.export_quiz_submissions` and the current filters; hidden for a learner-role caller.
- [ ] **Step 2: Run** `cd frontend && yarn test src/tests/quizSubmissionExport.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement.** **Step 4: Run again.** Expected: PASS.
- [ ] **Step 5: Commit** — `feat(frontend): the export control on the quiz submissions page`

### Task 8: Whole-change verification

- [ ] **Step 1: Full frontend suite** — `cd frontend && yarn test` — 0 failures (baseline ~2,6xx tests + the new files).
- [ ] **Step 2: Production build** — `cd frontend && yarn build` — green.
- [ ] **Step 3: Python hygiene** — `python3 -m py_compile` on every touched `.py`; `python3 -I /tmp/svg_smoke.py` green; `pre-commit run --files <changed>` clean (ruff hooks re-format → re-stage and recommit if they touch anything).
- [ ] **Step 4: Forbidden-marker grep** — `grep -rnE "TODO|FIXME|XXX|HACK|placeholder|stub|not implemented|for now" <changed files>` — only pre-existing unrelated hits.
- [ ] **Step 5: Report** — the implementer reports DONE / DONE_WITH_CONCERNS / BLOCKED with the suite outputs.
