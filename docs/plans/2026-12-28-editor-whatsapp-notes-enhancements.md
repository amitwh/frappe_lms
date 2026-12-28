# Course editor options, rich text, notes and WhatsApp enhancements

Date: 28-12-2026 · Branch: `cilms/customizations` · Deploy target: ubs2 via wrapper `main`

## Goal

1. **Editor "+" menu** — add Quote, Divider, Toggle (collapsible) and Checklist blocks to
   the lesson/block editor toolbox, fix the blank Text entry and hide the duplicate
   Paragraph tool, and add an inline Highlight (`<mark>`) tool. Every block renders
   read-only for learners through `mountBlock`, round-trips through `sanitizeEditorJs`
   and the server sanitizer, and has tests.
2. **Rich text + OneNote-style student notes** — add Underline, Highlight colour,
   Task list and Clear formatting to the shared `RichTextEditor` toolbar; add a compact
   notes preset and show the toolbar in `Notes.vue` so the per-lesson "My Notes" tab
   works like a writing surface. Notes remain private to each enrolled student (all
   enrolled students hold the `LMS Student` role and `LMS Lesson Note` permissions;
   preview-only/guest visitors and staff-only accounts do not get a notebook).
3. **WhatsApp module** — expose WhatsApp opt-out controls in Organisation members; make
   the course notice dialog show an accurate preview and character counter, report
   skipped recipients, and show recent delivery status with a Retry action for failed
   WhatsApp rows; add backend APIs and tests for all of it.

## Constraints

- All text wrapped in `__()` / `_()`, translations not edited by hand.
- Espresso/frappe-ui tokens only; `text-ink-gray-5` only on icons.
- Mutating APIs POST-only; permissions through the existing helpers.
- No new dependencies (lucide icons and frappe-ui/editor already ship what we need).
- Disjoint file ownership across the three workstreams; no commits until reviewed.
