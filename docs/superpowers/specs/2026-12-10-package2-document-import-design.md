# Package 2: document→lesson import and quiz-paper import UI

*10-12-2026. Amit: "go ahead with package 2". Design conditioned on the recon of `document_convert.py` (DOCX→PDF only, not reusable for authoring) and `content_source.py` (markdown/HTML→blocks + quiz-paper parser already exist, frappe-free).*

## Intent

Course prep's assembly bottleneck: material already exists as DOCX manuals, HTML pages and SVG diagrams, and quiz papers exist as markdown — none of it reaches a lesson or quiz without hand-building blocks. Package 2 makes the editor accept the material directly.

## Approaches considered

- **A. mammoth→HTML→the existing pipeline** — DOCX→HTML via `mammoth`, then `content_source.html_to_blocks` (already ships) produces the blocks. **Chosen**: ~50 lines of new conversion code reusing a 700-line finished pipeline.
- **B. stdlib OOXML walker** (zipfile + XML → blocks directly): no dependency, but ~500 lines of style/table/list/image plumbing to re-derive what mammoth does. Rejected — the maintenance cost outlives the dependency-avoidance win.
- **C. No DOCX support; copy-paste only**: rejected — it is the ask.

## Dependency decision

`mammoth~=1.13` in `pyproject.toml`. Verified 10-12-2026: latest 1.13.1 (PyPI release 2026-12-05, requires Python ≥3.7); OSV holds two directory-traversal advisories (GHSA-rmjr-87wv-gf87, PYSEC-2026-1603) fixed in 1.11.0 — 1.13.1 is unaffected.

## Design

### SVG in imported HTML

`content_source.html_to_blocks` currently drops `<svg>` (text children leak as paragraphs). It gains: an `<svg>` element becomes an `svgBlock` with `{markup: <raw svg html>}` — package 1's block contract; the save-time server sanitizer (`CourseLesson.validate` → `sanitize_lesson_svg_blocks`) already sanitizes that markup. `authoring-sources.md:91` (doc drift: "svg/video are stripped") is corrected for svg.

### DOCX / HTML → blocks (the import is dry; the form persists)

- New frappe-free module `lms/lms/content_source_docx.py`: `docx_to_html(data: bytes) -> tuple[str, list[tuple[str, str]]]` — `mammoth.convert_to_html` with embedded images captured as `cid:<n>` placeholders in the HTML and `(placeholder, content_type)` pairs returned alongside. Input capped at 10 MB.
- One new whitelisted POST `document_to_blocks(chapter, source_format, source=None, file_url=None, lesson=None) -> dict` in `api_authoring.py`: `source_format` ∈ {html, docx} (paste HTML, or a DOCX File resolved through the `_require_upload_permission`/`_file_for_url` gate pattern from `create_document_asset`, kind-checked by the `office_type_of` zip sniff, 10 MB cap). DOCX runs `docx_to_html`; captured images are saved as Files attached to the lesson (the same private-File convention the lesson image upload uses — the URLs must work for the learner page) and their `cid:<n>` placeholders are rewritten to the file URLs; the HTML then goes through the existing `html_to_blocks`. Returns `{"content": <EditorJS JSON string>}` — it does NOT save a lesson. Permission: `can_modify_course(chapter→course)`. The LessonForm renders the returned blocks into its editor (`editor.render(sanitizeEditorJs(...))`) and its existing autosave persists them — one save path, no double-save race. SVG blocks are sanitized by the existing save hook. This endpoint deliberately replaces the design's earlier `import_document_to_lesson` apply-endpoint and the shared save-tail refactor: the form already owns persistence.
- Embedded DOCX SVGs arrive as their PNG fallback image (Word's own dual encoding) — noted as a known simplification.

### Quiz paper import

Two thin whitelisted POST endpoints over the existing parser (`parse_question_paper`, regex grammar unchanged):

- `parse_question_paper_preview(paper)` → the parsed structure for UI preview; parser `ValueError`s (they already name `Q<n>` and the problem) surface as validation errors. Paper capped at 100 KB.
- `import_paper_into_quiz(quiz, paper)` → gate: `can_modify_course(quiz.course)` or moderator (the same gate `create_quiz_from_paper` applies); reuses `_create_question`; appends the parsed questions to the open quiz's `questions` child rows and saves (quiz `validate` keeps enforcing the no-open+objective mixing and the option caps). Creating a brand-new quiz from a paper keeps using `create_quiz_from_paper` unchanged.

### UI

- **LessonForm**: an "Import from document" control above the main BlockEditor (the form has no toolbar; this is its first form-level action row). Dialog with two modes: paste HTML, or upload a `.docx`. On result: confirm when replacing non-empty content, then `editor.render(sanitizeEditorJs(returned blocks))` + `markDirty` (the existing programmatic-render path `addLessonContent` uses) — the form's own autosave then persists, exactly as if the author had typed the blocks. Instructor notes are not an import target in this package.
- **QuizForm**: an "Import paper" button beside "New question" (mirroring the dashboard-export button's visual form). Dialog: paste textarea + optional `.md`/`.txt` upload; Preview renders question cards (text, type, marks, options with correct marked) from the preview endpoint; then "Add to this quiz" or "Create new quiz" (which routes to the new quiz, titled from the paper's `# Quiz:` line).

### Non-goals

No DOCX quiz-paper parsing (papers stay markdown), no PDF/slide-deck import, no instructor-content import target, no new rate limits (staff-gated POSTs; size caps instead: 10 MB docx, 100 KB paper, 2 MB pasted HTML).

## Verification

Python smokes build a real minimal DOCX with stdlib `zipfile` and run the real `docx_to_html` on it; preview/into-quiz smokes cover the parser wrapper and the child-row append; vitest covers both dialogs (mode switching, preview cards, replace-confirm, apply paths); the whole suite must hold the package-1 baseline; the vite build must stay green (bench-config shim technique from package 1).
