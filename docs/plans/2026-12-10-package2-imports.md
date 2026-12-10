# Package 2 Implementation Plan — document→lesson blocks and quiz-paper import

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship package 2: `document_to_blocks` (paste HTML / upload DOCX → EditorJS blocks incl. svgBlocks and uploaded images) driving the LessonForm's import dialog, plus quiz-paper import (preview endpoint + add-to-quiz endpoint) driving a QuizForm import dialog.

**Architecture:** Reuse `lms/lms/content_source.py` (html_to_blocks, parse_question_paper — frappe-free, stdlib) as the conversion spine; DOCX enters the spine as HTML via `mammoth` (new dep, verified: 1.13.1, advisory-fixed ≥1.11.0); imports are DRY — they return blocks, the LessonForm's existing autosave persists; quiz apply reuses `_create_question` and appends child rows.

**Tech Stack:** mammoth~=1.13 (new, pinned), stdlib html.parser/zipfile, BeautifulSoup (present), vitest, frappe TestCase.

**Spec:** `docs/superpowers/specs/2026-12-10-package2-document-import-design.md`

## Global Constraints

- User-readable strings: `__()` in Vue, `_()` in Python. Never edit `lms/locale/`.
- Size caps (exact): DOCX/file 10_000_000 bytes; pasted HTML 2_000_000 chars; paper 100_000 chars. Over-cap → `frappe.throw` (server) / client-side message (frontend).
- Import endpoints are POST-only whitelisted, gated `can_modify_course` (chapter→course lookup) for lessons; quiz-paper gates mirror `create_quiz_from_paper` (`can_modify_course(quiz.course)` or `has_moderator_role()`).
- `svgBlock` data contract from package 1: `{markup?, file_url?, caption?}` — imported svgBlocks carry `markup` only.
- No schema changes, no patches.txt entries. New dependency: only `mammoth~=1.13` (advisory-cleared in the spec).
- Content_source stays frappe-free (stdlib only) — it is the bot-reusable module; frappe glue belongs in `api_authoring.py`.
- Python tests: `lms/tests/` conventions, create their own users, pending-CI (no local bench); each python task additionally extends `/tmp/svg_smoke.py` (or a sibling `/tmp/pkg2_smoke.py`) with a stubbed-frappe run of its pure logic.
- Frontend: `npm test -- <file>` from `frontend/` (no yarn on PATH); your gate is your file green — the suite's 17-file pre-existing failure set is the baseline, never a regression target.
- Conventional Commits, one commit per task; pre-commit rewrites → re-stage and recommit.

## Review Focus

1. A DOCX whose media parts have hostile filenames (`../../x.png`) must not let those names reach the filesystem or a file URL — placeholders are sequence tokens (`cid:1`), filenames derived only from content-type. (Pinned: Task 2 smoke crafts such a part and asserts the placeholder token.)
2. An imported HTML with an `<svg>` carrying `<script>` must arrive as an svgBlock whose markup the existing save hook sanitizes — the import must not bypass it. (Pinned: Task 1 unit test asserts raw markup preservation + Task 3 test asserts the stored lesson content post-validate contains no script.)
3. `import_paper_into_quiz` on a quiz that already has an open question must surface the quiz's own validation error, not silently mix types. (Pinned: Task 4 test with a mixed paper.)
4. The lesson import dialog must not save the lesson itself — applying may only render into the editor; the form's autosave is the sole writer. (Pinned: Task 5 vitest asserts no save/insert call from the dialog path, only `editor.render` + markDirty.)
5. Preview of a malformed paper must show the parser's own `Q<n>` message verbatim in the dialog, not a generic error. (Pinned: Task 6 vitest.)

---

### Task 1: `<svg>` → svgBlock in html_to_blocks

**Files:**
- Modify: `lms/lms/content_source.py` — `_BlockParser` (~line 581): an `<svg>` element currently falls through to `_ContainerFrame` and its text leaks. Route svg elements to a `svgBlock` block whose `data` is `{"markup": "<svg ...>...</svg>"}` — the raw serialized element HTML, whitespace-trimmed; svg inside a `<p>`/container is hoisted to its own block at the current position. Add `"svgBlock"` to `EDITOR_BLOCK_TYPES` (lines 18–33).
- Modify: `skills/frappe-learning/reference/authoring-sources.md:91` — correct the doc drift (svg is no longer stripped; video still is).
- Test: the existing content_source unit tests (find: `grep -rn "html_to_blocks" lms/tests | head -3` — extend that file, same style).

**Interfaces:**
- Produces: `html_to_blocks("<p>a</p><svg xmlns='...'><rect/></svg>")` → blocks `[{paragraph a}, {type: "svgBlock", data: {markup: "<svg xmlns='...'><rect/></svg>"}}, ...]` — svgBlock must not use the quiz/embed contract. Nothing else changes for existing tags.

- [ ] **Step 1: Write the failing tests** (extend the existing file): svg after a paragraph becomes an svgBlock with the raw markup (assert `"<rect"` in markup); svg with a `<script>` inside is preserved RAW here (the save hook sanitizes — assert the test pins the raw pass-through, with a comment naming `CourseLesson.validate` as the sanitizer); svg inside a `<p>` is hoisted; a document with no svg is unchanged (regression).
- [ ] **Step 2: Run** the file — FAIL. **Step 3: Implement** in `_BlockParser`. **Step 4: Run** — PASS.
- [ ] **Step 5: Update the authoring-sources doc line.** **Step 6: Commit** — `feat(lms): imported html keeps its svg drawings as svg blocks`

### Task 2: mammoth dependency + `content_source_docx.py`

**Files:**
- Modify: `pyproject.toml` — add `mammoth~=1.13` to dependencies, with a comment citing the spec's verification (1.13.1, advisory GHSA-rmjr-87wv-gf87 fixed in 1.11.0).
- Create: `lms/lms/content_source_docx.py` — frappe-free, stdlib+mammoth only.
- Test: `lms/tests/test_content_source_docx.py` (new, pending-CI).
- Smoke: extend `/tmp/pkg2_smoke.py` (new, not committed) — `pip install --user mammoth` first (local verification only).

**Interfaces:**
- Produces: `docx_to_html(data: bytes) -> tuple[str, list[tuple[str, str]]]` — `len(data) > 10_000_000` → `ValueError`; a stream without the `word/document.xml` zip entry → `ValueError("not a docx")`; else `(html, [(f"cid:{n}", content_type), ...])` where every embedded image in the html carries `src="cid:<n>"` (1-based, in document order) and the corresponding content_type is captured. Implementation choice is yours: mammoth's custom-image-conversion hook, or letting mammoth inline data-URIs and post-processing them into `cid:` tokens — either is acceptable; the smoke pins the behavior, not the mechanism. Hostile zip member names must never reach a path or filename (placeholders are sequence tokens).

- [ ] **Step 1: Write the failing test + smoke** — the smoke BUILDS a minimal DOCX in memory with stdlib `zipfile` (`[Content_Types].xml`, `_rels/.rels`, `word/document.xml` with a heading + paragraph + one tiny PNG part + `word/_rels/document.xml.rels`, plus a part named `../../evil.png` that nothing should touch), then asserts: heading/paragraph present in html; one `cid:1` placeholder; `("cid:1", "image/png")` in the pairs; `evil` appears nowhere in the output; over-cap bytes → ValueError; a zip without `word/document.xml` → ValueError.
- [ ] **Step 2: Run smoke** — FAIL (module missing).
- [ ] **Step 3: Implement** `content_source_docx.py`.
- [ ] **Step 4: Run smoke** — PASS (print SMOKE OK with case count).
- [ ] **Step 5: py_compile + commit** — `feat(lms): the docx to html converter the import runs on`

### Task 3: `document_to_blocks` endpoint

**Files:**
- Modify: `lms/lms/api_authoring.py` — add `document_to_blocks` (whitelisted POST) + the image-Files save helper.
- Test: `lms/tests/api/test_document_to_blocks.py` (new, pending-CI; users via `BaseTestUtils`, chapter via the `test_csv_participant_import`-style course/chapter creation).

**Interfaces:**
- Consumes: Task 1 `html_to_blocks` (with svgBlocks), Task 2 `docx_to_html`.
- Produces: `document_to_blocks(chapter: str, source_format: str, source: str | None = None, file_url: str | None = None, lesson: str | None = None) -> dict` returning `{"content": <EditorJS JSON string>}`. Behavior: gate `can_modify_course` on the chapter→course; `html` mode: source ≤ 2_000_000 chars → `html_to_blocks`; `docx` mode: resolve the File via the `_require_upload_permission`/`_file_for_url` pattern (`lms/lms/api_documents.py:264–310`), kind-check via the `word/document.xml` zip sniff, read bytes ≤ 10 MB cap, `docx_to_html`, save each captured image as a File attached to the lesson (or the chapter when lesson is None) following the SAME is_private convention the lesson image upload uses (find it: `grep -rn "is_private" lms/lms/api.py | head -5` and match the lesson-image path), rewrite each `cid:<n>` src to the saved file's URL, then `html_to_blocks`. Both modes wrap blocks in the EditorJS envelope exactly like `upsert_lesson_from_source` lines 58–63. Does NOT create or save a Lesson.

- [ ] **Step 1: Write the failing tests**: html paste (with an inline svg) → svgBlock in returned content; docx (built in-test via zipfile with a PNG part) → image block whose src is a File URL + a File document attached; learner refused; oversized source refused; missing file_url in docx mode refused.
- [ ] **Step 2: Extend `/tmp/pkg2_smoke.py`**: the cid→URL rewrite + envelope-building glue as a pure helper `_build_blocks_document(html, url_by_cid) -> str` (extract that helper so it's stub-testable) — assert rewrite and envelope shape. FAIL first.
- [ ] **Step 3: Implement.** **Step 4: Smoke PASS + py_compile.** **Step 5: Commit** — `feat(lms): the document to blocks import endpoint`

### Task 4: quiz-paper endpoints

**Files:**
- Modify: `lms/lms/api_authoring.py` — `parse_question_paper_preview(paper)` and `import_paper_into_quiz(quiz, paper)` (whitelisted POST, both). Extract nothing from `create_quiz_from_paper` except reusing `_create_question` directly.
- Test: `lms/tests/api/test_quiz_paper_import.py` (new, pending-CI).

**Interfaces:**
- Consumes: `content_source.parse_question_paper` (ValueErrors already name `Q<n>`), `_create_question`, the `LMS Quiz.questions` child-row shape `{"question": <name>, "marks": <n>}`.
- Produces: `parse_question_paper_preview(paper: str) -> dict` — paper > 100_000 chars → `frappe.throw`; gate: `has_moderator_role()`; returns the parsed structure verbatim. `import_paper_into_quiz(quiz: str, paper: str) -> dict` returning `{"quiz": <name>, "added": <count>}` — gate: `can_modify_course(quiz.course)` or moderator; same caps; parse → `_create_question` per question → append child rows → `quiz.save()` (quiz `validate` remains the mixing/cap authority — a mixed paper surfaces the quiz's own validation error).

- [ ] **Step 1: Write the failing tests**: preview returns the parsed questions for a valid two-question paper; into-quiz appends 2 child rows (assert `quiz.questions` length + marks); a mixed open+choices paper raises the quiz's validation error (mirror how existing tests assert `frappe.ValidationError`); learner (non-moderator, no course) refused on both; oversized paper refused; malformed paper's error message contains `Q1`.
- [ ] **Step 2: Extend smoke** with the pure cap-check + parse-passthrough calls (stubbed frappe). FAIL → **Step 3: Implement** → **Step 4: PASS + py_compile.**
- [ ] **Step 5: Commit** — `feat(lms): quiz paper preview and import into an open quiz`

### Task 5: LessonForm import dialog

**Files:**
- Create: `frontend/src/components/DocumentImportDialog.vue` — pattern: `frontend/src/components/AssessmentPlugin.vue` (Dialog + footer buttons). Two modes (radio/segmented): **Paste HTML** (textarea) / **Upload DOCX** (frappe-ui FileUploader limited to `.docx`). Import button calls `lms.lms.api_authoring.document_to_blocks` with the mode's payload + the chapter (prop). Emits `imported` with the returned `{content}`.
- Modify: `frontend/src/pages/LessonForm.vue` — an "Import from document" button row above the main BlockEditor (~line 128) opening the dialog with the chapter prop; on `imported`: if the editor currently has non-empty blocks show a confirm (the app's existing confirm pattern) then `contentEditor.render(sanitizeEditorJs(parseStoredEditorJs(content)))` + `markDirty()` — REUSE the exact render path `addLessonContent` (lines 511–530) uses; never call save/set_value from this path.
- Test: `frontend/src/tests/documentImportDialog.test.ts` (new).

- [ ] **Step 1: Write the failing vitest** (mount the dialog in isolation + a LessonForm wiring test mocking BlockEditor like `svgBlock.test.ts` does): mode switch swaps textarea/uploader; paste path posts `source_format: "html"` with the textarea content and the chapter; docx path posts `source_format: "docx"` + `file_url`; the dialog itself makes NO save/set_value calls (assert zero); LessonForm on `imported` calls editor render with the sanitized blocks and markDirty; replace-confirm appears when the editor already has a markdown block and not when empty; server error → toast with the server message.
- [ ] **Step 2: FAIL → Step 3: Implement → Step 4: PASS.**
- [ ] **Step 5: Commit** — `feat(frontend): the document import dialog on the lesson form`

### Task 6: QuizForm paper import dialog

**Files:**
- Create: `frontend/src/components/PaperImportDialog.vue` — Dialog: textarea (paste paper) + optional `.md`/`.txt` upload filling it; **Preview** button → `parse_question_paper_preview` → question cards (question text, type chip, marks, options with the correct one(s) checked — reuse the binding style of `QuestionAnswers.vue` for visual consistency, read-only); footer: **Add N questions to this quiz** → `import_paper_into_quiz` → emit `imported`; **Create new quiz** → `create_quiz_from_paper(paper, course)` → route to the new quiz's QuizForm (title from the paper's `# Quiz:` line — the create endpoint requires the quiz to have one; disable the button with a hint when the preview has no title).
- Modify: `frontend/src/pages/Forms/QuizForm.vue` — "Import paper" button beside "New question" in the toolbar (lines 67–104), same visual form as that button; passes `quiz` name + `course`; on `imported`: reload the quiz's question rows (find the resource reload the page already uses after `persistDraft`/`submitQuiz`) so the new questions appear.
- Test: `frontend/src/tests/paperImportDialog.test.ts` (new).

- [ ] **Step 1: Write the failing vitest**: preview renders N cards with correct-marked options; malformed paper renders the server's `Q1` message verbatim (Review Focus 5); add-to-quiz calls the endpoint and emits `imported`; create-new calls `create_quiz_from_paper` with the course and routes; oversize paper (>100_000 chars) shows a client-side message without calling the endpoint; hidden/empty preview state before Preview is pressed.
- [ ] **Step 2: FAIL → Step 3: Implement → Step 4: PASS.**
- [ ] **Step 5: Commit** — `feat(frontend): the quiz paper import dialog`

### Task 7: Whole-change verification

- [ ] **Step 1: Full frontend suite** — `npm test` — assert failures are EXACTLY the pre-existing 17-file/148-test set (no new).
- [ ] **Step 2: Production build** — recreate the bench shim (`/mnt/dev/sites/common_site_config.json` with `{"socketio_port": 9002}`) then `npm run build` — vite green (the copy-html step's exit-127 is the known yarn-PATH artifact).
- [ ] **Step 3: Smokes + compile** — `/tmp/svg_smoke.py` (25 cases) + `/tmp/pkg2_smoke.py` green; `python3 -m py_compile` on all touched python files.
- [ ] **Step 4: Marker grep** on changed files — benign only.
- [ ] **Step 5: Report** DONE / DONE_WITH_CONCERNS / BLOCKED with outputs.
