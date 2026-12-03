# Phase A — Claude Authoring Channel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Claude Code (or any API client) authors complete cilms content — courses, chapters, lessons from Markdown/HTML sources, and MCQ/short-answer/open-ended question papers — through two new whitelisted API methods backed by a frappe-free converter module.

**Architecture:** New module `lms/lms/content_source.py` holds pure-python converters (markdown/HTML → Editor.js block dicts; question-paper markdown → structured questions). New module `lms/lms/api_authoring.py` exposes whitelisted methods that call the converter, then delegate to the app's own `create_lesson` / document-save paths so cleaning, quiz-reference checks and index tables stay in one place. The in-repo agent skill (`skills/frappe-learning/`) gains a reference doc so every agent session discovers the new surface.

**Tech Stack:** Python stdlib only (html.parser, re, json) — **zero new dependencies**. Frappe glue only in `api_authoring.py`.

**Spec:** `/home/amith/apps/concreteinfo_lms/docs/superpowers/specs/2026-12-01-lms-platform-design.md` §6.2 (authoring), §5 decision 1f (ingest path); block shapes from `skills/frappe-learning/reference/courses.md` (in-repo, authoritative); permission model from `lms.lms.api.create_lesson` (`can_modify_course`).

## Global Constraints (every task implicitly)

- **Branch:** all work on `cilms/customizations` (off `version-16`). Conventional Commits, message ends with line `Amit Haridas`.
- **Upstream-file discipline:** new logic goes in NEW files (`content_source.py`, `api_authoring.py`). Only append rows to `skills/frappe-learning/SKILL.md` tables; never edit existing lines there or in `api.py`/`utils.py`.
- `content_source.py` must not import frappe — it runs standalone (`python3 -m unittest lms.lms.test_content_source`) on this machine. Frappe imports only in `api_authoring.py` and the frappe test file.
- IST/DD/MM/YYYY discipline; user-visible text wrapped `__()`; do not edit `lms/locale/`.
- No forbidden markers (TODO/FIXME/placeholder/stub/mock). Ruff clean (`ruff check lms/lms/content_source.py lms/lms/api_authoring.py`).
- Existing tests use plain `unittest.TestCase` (see `lms/lms/test_scorm_security.py`) — follow that pattern.

## Review Focus

1. **Escaping** — markdown text containing `<script>alert(1)</script>` or raw `<` must reach the lesson as escaped text, never executable HTML (paragraph `text` is inline-HTML context). *Pinned: Task A1 `test_md_script_tag_escaped`.*
2. **Conversion shape fidelity** — every emitted block must use the exact `type`/`data` keys from `reference/courses.md` (`codeBox` camelCase; list items `{"content", "items"}`; header level clamped 2–4). *Pinned: Task A1 golden-output tests.*
3. **Malformed question paper fails loudly** — a paper with options but no `[x]` marker, or `type: input` with no `ans:` line, raises a `ValueError` naming the question number; never silently creates a broken quiz. *Pinned: Task A1 `test_paper_missing_correct_option_raises`.*
4. **Permission parity** — the new endpoints gate on exactly what `create_lesson` gates on (`can_modify_course`); a learner calling them gets `frappe.PermissionError`. *Pinned: Task A2 frappe tests.*
5. **Round-trip readability** — converted content must be valid Editor.js JSON whose blocks the SPA renders (block keys known to `getEditorTools`); unknown keys render as `stub`. *Pinned: Task A1 `test_only_known_block_types`.*

---

### Task A1: `lms/lms/content_source.py` — frappe-free converters

**Files:**
- Create: `lms/lms/content_source.py`
- Test: `lms/lms/test_content_source.py`

**Interfaces (Produces):**
- `EDITOR_BLOCK_TYPES: frozenset[str]` — `{"paragraph","header","list","table","image","upload","embed","markdown","codeBox","quiz","assignment","program"}`
- `markdown_to_blocks(md_text: str) -> list[dict]` — subset: ATX headings `#`–`####` → `header` (level clamped to 2–4); `-`/`*` bullets → `list` style `unordered`, `1.` → `ordered`, nested by 2-space indent one level deep (`items[i]["items"]`); fenced code ``` ```lang ``` → `codeBox` `{"code","language"}`; `![alt](url)` alone on a line → `image` `{"url","caption": alt}`; inline `**b**`→`<b>`, `*i*`→`<i>`, `` `c` ``→`<code>`, `[t](u)`→`<a href="u">t</a>`; text nodes HTML-escaped (`&`→`&amp;`, `<`→`&lt;`, `>`→`&gt;`) BEFORE inline formatting is applied; blank-line-separated paragraphs → `paragraph`.
- `html_to_blocks(html_text: str) -> list[dict]` — stdlib `html.parser.HTMLParser`: `h1–h6`→`header` (level clamp 2–4); `p`→`paragraph` (inner inline HTML kept, script/style/on*-attributes/form controls stripped); `ul`/`ol`+`li`→`list` (one nesting level); `pre`→`codeBox` (language `""`); `img`→`image`; `table`→`table` (rows of cell text); blockquote→`paragraph` of its text; any other block-level element: recurse into children (its wrapper is dropped).
- `parse_question_paper(paper_md: str) -> dict` — `{"title": str|None, "passing_percentage": int|None, "questions": list[dict]}` where each question dict is `{"question": str, "type": "Choices"|"User Input"|"Open Ended", "multiple": bool, "marks": int, "options": list[str] (Choices only), "correct": list[int] 1-based (Choices), "answers": list[str] (User Input), "explanation": str|None}`.
  Paper convention (pin exactly): `# Quiz: <title>` sets title; `passing: <n>` sets passing_percentage; `## Q3. <question text> (marks: 2, type: input)` starts a question (`marks` default 1, `type` one of `choices|input|open` mapping to `Choices|User Input|Open Ended`, default choices); `- [x] text` correct option, `- [ ] text` wrong option (Choices); `ans: text` lines are accepted answers (User Input); `> Explanation: ...` optional explanation for any type.
- Raises: `ValueError` with the question number in the message for the Review Focus 3 cases (and any question with zero correct options, `input` with zero answers, unknown `type`, options under an `open` question).

**Tests (`lms/lms/test_content_source.py`, plain unittest, NO frappe import):**
- `test_md_headers_clamped` (`#`→level 2, `###`→level 3, `#####`→level 4)
- `test_md_lists_nested_one_level` (nested bullet lands in `items[0]["items"][0]["content"]`, deeper indent does not nest further)
- `test_md_inline_formatting_and_escaping` — `**b** *i* \`c\` [t](/u)` → `<b>b</b> <i>i</i> <code>c</code> <a href="/u">t</a>`; `test_md_script_tag_escaped` — `<script>alert(1)</script>` in a paragraph becomes escaped text (`&lt;script&gt;`), and `onerror=` attributes in html source are stripped
- `test_md_codeblock_and_image`
- `test_html_to_blocks_full_document` — h1/p/ul/pre/img/table each map to the right block with the right data shape
- `test_only_known_block_types` — every emitted block's `type` ∈ `EDITOR_BLOCK_TYPES` for both converters on a representative document
- `test_paper_mcq_single_and_multiple` — one `[x]` → `multiple=False, correct=[2]`; two `[x]` → `multiple=True`
- `test_paper_input_and_open_types`
- `test_paper_marks_and_passing_defaults` (marks default 1; title/passing None when absent)
- `test_paper_missing_correct_option_raises`, `test_paper_input_without_answer_raises`, `test_paper_unknown_type_raises` — messages contain `Q<n>`

- [ ] Step 1: write the failing tests (assertions above are the contract)
- [ ] Step 2: run `cd /mnt/dev/apps/frappe_lms && python3 -m unittest lms.lms.test_content_source -v` → FAIL (module missing). If the import of `lms.lms` itself pulls frappe, stop and report BLOCKED.
- [ ] Step 3: implement per Interfaces (stdlib only)
- [ ] Step 4: run → PASS; `ruff check lms/lms/content_source.py lms/lms/test_content_source.py` clean
- [ ] Step 5: commit `feat(authoring): frappe-free markdown/html/question-paper converters`

### Task A2: `lms/lms/api_authoring.py` — whitelisted authoring endpoints

**Files:**
- Create: `lms/lms/api_authoring.py`
- Test: `lms/lms/test_api_authoring.py`

**Interfaces:**
- Consumes: `lms.lms.api.can_modify_course`, `lms.lms.api.create_lesson`, `lms.lms.api._clean_lesson_title` (same module, import, do not duplicate); `content_source.markdown_to_blocks / html_to_blocks / parse_question_paper`.
- Produces:
  - `@frappe.whitelist(methods=["POST"]) def upsert_lesson_from_source(chapter: str, title: str, source_format: str, source: str, lesson: str | None = None) -> str` — `source_format` ∈ `{"markdown","html"}` else `frappe.throw` VALIDATION-style `frappe.ValidationError`; converts via the matching converter; builds `{"time": int(time.time()*1000), "version": "2.29.0", "blocks": blocks}`; when `lesson` is None: resolve chapter→course, `can_modify_course` gate, then delegate to `api.create_lesson(chapter=chapter, title=title, content=json.dumps(doc))` and return its docname. When `lesson` given: verify lesson's chapter→course chain, gate, load `Course Lesson` doc, set `doc.content` (string), `doc.save()`, return lesson. (Save path runs the app's own cleaning + assessment checks — do not bypass.)
  - `@frappe.whitelist(methods=["POST"]) def create_quiz_from_paper(course: str | None = None, paper: str, max_attempts: int = 1, shuffle: bool = False) -> str` — parse paper; permission: when `course` given → `can_modify_course(course)`, else require `frappe.has_role("Moderator")` else `PermissionError`; create each `LMS Question` (fields per `reference/courses.md`: `question` (HTML, escaped paragraph-style — wrap plain text in `<p>` when it contains no tag), `type`, `multiple`, `marks` NOT on question (marks live on the quiz row), options into `option_1..option_N`+`is_correct_N`, `possibility_1..N` for User Input, `explanation` field for explanation); then create `LMS Quiz` `{"title": paper title (required — ValueError from parser if absent → frappe.throw), "passing_percentage": parser value or 0, "course": course or None, "questions": [{"question": <name>, "marks": <q marks>]} (max_attempts, shuffle when supported by schema)}`; return quiz name. Creation order: questions first; if any question insert fails the whole method raises (frappe request rollback covers atomicity — do not catch).
- Question numbering in error messages uses the paper's `Q<n>` numbering.

**Tests (`lms/lms/test_api_authoring.py`, frappe integration — follows `test_helpers.py` conventions, creates its own users, runs only under bench/CI):**
- `test_upsert_creates_lesson_with_blocks` — markdown source with a header, paragraph, list, codeBox → lesson content JSON parses; block types/keys exact; lesson appended to chapter's Lesson Reference
- `test_upsert_updates_existing_lesson` — second call with `lesson=<name>` replaces content, no new Lesson Reference row
- `test_upsert_rejects_learner` — user with only LMS Student → `frappe.PermissionError`
- `test_upsert_rejects_bad_source_format` — `source_format="rst"` → ValidationError
- `test_quiz_from_paper_creates_questions_and_quiz` — 3-type paper → 3 LMS Question docs with correct type/options/is_correct/possibility rows, quiz `questions` table marks match paper marks, `total_marks` computed by save
- `test_quiz_from_paper_links_course_and_gates` — with course: course creator (instructor row) passes; without course: learner → PermissionError, moderator passes
- `test_quiz_atomic_on_bad_paper` — paper where Q2 is malformed → ValidationError raised, NO LMS Question docs exist afterwards (frappe rollback)

- [ ] Step 1: failing tests (these assertions are the contract; use `lms/lms/test_helpers.py` user factories)
- [ ] Step 2: run under bench if available: `bench --site <site> run-tests --app lms` — **not available on this machine**; run `ruff check` and `python3 -c "import ast; ast.parse(open('lms/lms/api_authoring.py').read())"` as local gates, mark bench tests as pending-CI in the report
- [ ] Step 3: implement per Interfaces
- [ ] Step 4: local gates pass
- [ ] Step 5: commit `feat(authoring): whitelisted upsert_lesson_from_source + create_quiz_from_paper`

### Task A3: agent-skill documentation (in-repo discoverability)

**Files:**
- Create: `skills/frappe-learning/reference/authoring-sources.md`
- Modify (append only): `skills/frappe-learning/SKILL.md` — one row each in the §3 table for `upsert_lesson_from_source` and `create_quiz_from_paper`, and a pointer line to the new reference file in the Reference section.

**Interfaces:** Consumes Task A1/A2 signatures. Produces: the doc every Claude session reads before driving the API.

**Content spec for `authoring-sources.md`:** the two methods with argument tables; the paper markdown convention verbatim (same grammar as Task A1 Interfaces); a worked example per format (markdown lesson, HTML lesson, 3-type question paper); the "use these instead of hand-writing Editor.js JSON" guidance; the rate-limit + ask-before-publish/ask-before-delete traps restated from SKILL.md §4.

- [ ] Step 1: write the reference doc + SKILL.md rows
- [ ] Step 2: verify SKILL.md diff is append-only (`git diff` shows no removed lines from that file)
- [ ] Step 3: commit `docs(authoring): agent reference for source-format authoring`

### Task A4: content-bot provisioning (distribution repo, prepared-not-run)

**Files:**
- Create: in `/home/amith/apps/frappe_lms_16_custom`: `scripts/create-content-bot.sh`
- Modify: `docs/runbook.md` — new §12 "Content bot" (append; do not touch existing sections)

**Interfaces:** Consumes fork function `lms.install.create_content_bot` (added in this task). Produces: one-command bot provisioning for the operator.

**Content spec:**
- Fork file `lms/install.py` (check it exists first — if the fork has no `install.py`, create it and add `after_install` hook — VERIFY whether hooks.py already references an install hook before editing hooks.py; if hooks.py edit is unavoidable, append one line inside the existing dict) — `create_content_bot(email="content@concreteinfo.co.in") -> dict` idempotent: create-if-missing User (System User unchecked, send welcome email off, `user_type` = Website User? VERIFY against how LMS creates members in `lms.lms.api.add_member` and mirror it), add `Moderator` + `LMS Student` roles, generate API key/secret (`user.api_key`/`api_secret`), return `{"email","api_key","api_secret"}` (api_secret readable only because freshly set; if key already existed, rotate).
- `create-content-bot.sh`: runs `docker exec` into `cilms-backend` (pattern from runbook §3.4 backup command), invokes `bench --site cilms.concreteinfo.co.in execute lms.install.create_content_bot --kwargs '{}'`, captures output to root-only file `/root/cilms-content-bot.txt` (mode 600), prints only the file path. No secrets on argv (bench execute kwargs via `--kwargs` is argv — instead use `echo '{}' | bench --site ... console` pattern? — implementer must verify which bench path avoids argv secrets and use `python -m frappe.utils.bench_helper` console with stdin per runbook §10; document the chosen mechanism in the script header).
- Runbook §12: purpose, the one command, where the secret lands, how the operator imports it into a frappectl profile on the workstation (`frappectl profile add cilms …` per frappectl docs or manual profile file — document the manual file layout), note that the script is prepared but NOT yet run.
- **This task does NOT execute the script against the live site.**

- [ ] Step 1: verify `add_member`'s user-creation pattern in the fork; implement `create_content_bot` mirroring it; local gates (`ruff`, `ast.parse`)
- [ ] Step 2: write the shell script + runbook §12
- [ ] Step 3: commit (fork) `feat(authoring): idempotent content-bot provisioning` and (distribution repo, separate commit) `feat(scripts): content-bot provisioning command + runbook §12`

## Self-Review

- **Spec coverage:** §6.2 authoring (A1–A2), §5-1f ingest (A1–A3), Claude-connect requirement incl. bot provisioning (A4). Videos/documents upload path = existing `frappectl file upload` + `upload` block (documented in A3), chunked protected upload deferred to Phase B plan.
- **Step scan:** every step names files, signatures, or exact assertions; no TBDs.
- **Type consistency:** `parse_question_paper` keys used identically in A1 (produce) and A2 (consume); block dict shapes match `reference/courses.md` everywhere.
- **Review Focus:** all five pinned to named tests in A1/A2.
- **Proportion:** plan ≈ half the length of the code it describes; no function bodies except the pinned paper grammar.
