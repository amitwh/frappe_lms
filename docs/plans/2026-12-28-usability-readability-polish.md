# Usability, readability & presentation polish

Date: 28-12-2026 · Branch: `cilms/customizations` · Deploy target: ubs2 via wrapper `main`

## Goal

Raise the learning platform's everyday polish without changing behaviour or breaking
the protected-media and accessibility guarantees:

1. **Readability** — long-form content (lessons, course/batch overviews, profile bio,
   job details) is currently `prose-sm` at full column width; lift to 16px and cap the
   text measure (70ch) while leaving media/tables full width.
2. **Home presentation** — unify section headings and "See all" links, fix AdminHome's
   loading flash and oversized empty-state gap, and give home cards one surface.
3. **Card polish** — one consistent bordered surface for CourseCard, BatchCard and the
   course overlay; fix CourseCard's mixed 1px/2px borders and `overflow-auto`; add
   hover/focus affordances.
4. **Mobile usability** — the command palette (global search) only exists on desktop;
   mount it app-wide, move the Ctrl/⌘+K listener out of the sidebar, and add mobile
   triggers on Home and the You page.

## Global constraints

- Text in `__()`; frappe-ui components first; Espresso tokens only (no hardcoded colours);
  `text-ink-gray-5` only on icons (`a11y-contrast.test.ts` enforces it).
- Responsive from 360px; touch targets ≥ 44px where new controls are added.
- RTL-safe utilities (`ms-/me-/start/end`, `rtl:rotate-180`).
- Surgical diffs only; no locale edits; keep existing translations and test contracts.
- Each workstream adds a test that fails without its change.
- Workstreams own disjoint files; do not commit until the orchestrator reviews.
