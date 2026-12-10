# Course-editor package 1: inline SVG, callouts, super/subscript, quiz-submission export

*10-12-2026. Amit: "complete it on priority" after picking the staged plan (C) with the calls below. Course prep costs time both inside the editor and assembling material that already exists (SVG diagrams, manuals, MCQ banks).*

## Intent

Package 1 closes the four gaps that cost course-prep time today and are learner-visible: diagrams cannot render inline (SVGs are file uploads shown as `<img>`), there is no callout to structure a lesson visually, the inline toolbar cannot set superscript/subscript, and instructors cannot export quiz submissions. Package 2 (document→lesson import, quiz-paper import UI) follows separately; its outline is at the bottom.

## Goals

- An **SVG block** in the lesson editor: paste SVG markup or pick an uploaded SVG file; the lesson renders it inline (crisp at any width), with a full-size view.
- A **callout block**: a styled aside with four fixed variants (info, tip, warning, danger) and short rich text inside.
- **Superscript and subscript** inline tools in the EditorJS toolbar.
- **Quiz-submission export**: from the existing Quiz Submissions page, an xlsx (and csv) of that quiz's submissions as the staff member filtered them.

## Non-goals (package 1)

No arbitrary font-family or colour-picker tools (brand typography stays fixed; callouts carry the emphasis). No H5P, no audio recording, no slide-deck block (package 2 candidate). No schema changes, no patches.

## Approaches considered

- **A. Editor-first** (above + deck block): fastest learner value, assembly pain untouched.
- **B. Pipeline-first** (document import + quiz-paper UI first): kills the manual-assembly bottleneck, everyday editing stays thin.
- **C. Staged both** — package 1 = SVG block, callouts, super/subscript, quiz export; package 2 = document→lesson import, quiz-paper import UI. **Chosen**: each package ships and deploys on its own; package 1 closes the security-shaped gap (SVG) and the missing export first.

## Design

### SVG block

- New EditorJS block `svgBlock` following the fork's custom-block pattern (quiz, pdf, audio blocks are the precedents). Block data: either `markup` (pasted SVG) or `file_url` (an uploaded/picked SVG), plus optional `caption`.
- **Sanitization, two layers.** On save, the editor payload goes through a new server-side allowlist sanitizer `sanitize_svg` in `lms/lms/html_sanitizer.py` (parse, don't regex): keep only the SVG drawing vocabulary (`svg, g, path, rect, circle, ellipse, line, polyline, polygon, text, tspan, defs, linearGradient, radialGradient, stop, title, desc, symbol, use, marker, clipPath, mask, pattern, filter, feGaussianBlur, feOffset, feBlend, feFlood, feComposite, feMerge, feMergeNode`); strip `script, foreignObject, animation elements, handler attributes (on*), external references (`href`/`xlink:href` must be `#same-doc`, `url(...)` must reference in-document ids), `javascript:` anywhere, `<data:>` URLs`. Allow `style` attributes only after dropping `url()` targets that leave the document and any `position`/`expression` content. This extends — not bypasses — the existing `sanitize_rich_text` pipeline (`html_sanitizer.py`), and the whitelisted save path calls it before the JSON reaches `lesson.content`.
- On render, the learner side passes the markup through DOMPurify with the SVG profile (`USE_PROFILES: {svg: true, svgFilters: true}`) inside a new `v-safe-svg` directive beside the existing safeHtml levels (`frontend/src/directives/`), so a value written by any other route still cannot carry script.
- Learner render: inline `<svg>` at container width with `preserveAspectRatio`, caption below, click opens the full-size view in the app's existing dialog/lightbox pattern.
- The upload path uses the existing file upload flow (SVG joins the upload allowlist); the 36 public CQMP SVGs already on the site can be referenced by `file_url` and are fetched + sanitized at render.

### Callout block

- New EditorJS block `callout`: data `{variant: info|tip|warning|danger, text}`; `text` accepts the same inline markdown the markdown block renders. Four fixed variants styled from the design-system tokens (surface + one accent per variant), icon per variant from the existing icon set. Learner render mirrors the editor preview exactly (one component, two contexts).

### Superscript / subscript

- Two custom inline tools beside the existing custom Bold/Underline/Strikethrough (`frontend/src/utils/inline/`), wrapping the selection in `<sup>`/`<sub>`. `sanitizeEditorJs` (client) and `html_sanitizer` (server) gain `sup, sub, br` if not already allowed — verified against the current allowlist during implementation.

### Quiz-submission export

- New whitelisted export in the same shape as the course/batch dashboard exports (`lms/lms/dashboard/course.py:212` precedent): `export_quiz_submissions(quiz, search/filters/sort as the list sends them)` — same access check as the Quiz Submissions list (no new permission surface), 10,000-row cap, `send_grid` from `lms/lms/downloads.py`, file via the existing `downloadMethodFile` frontend path.
- **xlsx carries two sheets**: *Summary* — one row per submission (member, member name, score, score_out_of, percentage, pass/fail against passing_percentage, submission_reason, violation_count, created); *Answers* — one row per member × question (question name, question type, answer text, is_correct, marks, marks_out_of). CSV export = the Summary sheet only (long-form answers don't fit csv's single sheet; the xlsx is the primary deliverable).

## Verification

- Python (docker bench `lms_org_bench_a1`): SVG sanitizer tests (script/foreignObject/on*/external-ref/`javascript:` rejections; shapes/gradients/text survive), export tests (staff-only, cap, sheet shapes, a learner attempt refused), sup/sub surviving both sanitizer layers.
- Frontend (vitest): block save/load round-trips, callout variants, svg directive strips live-markup attacks, export button wiring.
- A real browser pass on the rehearsal stack before deploy: paste an unsanitized SVG, save, confirm clean render; the export opens in Excel with both sheets.

## Package 2 outline (designed when package 1 lands)

Document→lesson import (DOCX/HTML → EditorJS blocks incl. inline SVGs and images) and a quiz-paper import UI in the editor (the content-bot's `create_quiz_from_paper` parsing made interactive). Scope depends on what `lms/lms/document_convert.py` already does — verified before package 2's design.
