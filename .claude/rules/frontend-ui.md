---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
  - "**/*.css"
---

# Frontend: UI, Accessibility, Performance

## Design System
- Use semantic tokens for spacing, typography, color, border, radius, shadow, and interaction states. Reuse existing primitives before creating new ones.
- Use one styling approach already in the project (for example Tailwind, CSS Modules). Don't mix unrelated styling solutions.
- Build a clear page hierarchy with predictable navigation. No filler text, decorative badges, or repeated headings.
- Support all relevant screen sizes. Use responsive flex or grid, sensible minimum widths, wrapping for long text, and containers that never clip interactive content.
- Provide loading skeletons or progress indicators that match the real layout, plus helpful empty and error states. Never animate fake completion.
- Style focus, hover, active, selected, disabled, loading, and error states. Pair color with text or an icon for status.
- Prefer native semantic elements and existing accessible primitives (modal, menu, table) over custom ones.
- Bundle local assets. Never depend on external images, fonts, or icons that can break; for offline apps, bundle them or use system fonts.
- Never ship debug output, fabricated metrics, or placeholder content in user-facing UI.

## Accessibility (target WCAG 2.2 AA)
- Use semantic HTML: `<button>` for actions, `<a>` for navigation, labeled form fields, headings in order, `<table>` for tabular data.
- Make every interaction work by keyboard with a visible focus indicator.
- Dialogs trap and manage focus, can be dismissed where appropriate, and restore focus on close.
- Meet color contrast requirements and respect `prefers-reduced-motion`.
- Give icon-only buttons an accessible name and informative images a text alternative.
- Announce async status and validation errors with `aria-live` or status roles. Don't announce every streamed token.
- Test with the keyboard and an automated checker. Automated checks alone do not prove compliance.

## Performance
- Measure before optimizing: check network requests, bundle size, and rendering with realistic data.
- Lazy-load secondary routes and heavy optional features (PDF viewer, charts, inspector panels).
- Avoid duplicate requests and unnecessary re-renders.
- Paginate or virtualize very large lists only when needed, and keep keyboard and screen-reader access working.
- Use server-side pagination and filtering for large datasets. Don't block the main thread. Batch or throttle streaming updates.
- Never trade correctness, accessibility, or data integrity for a performance score.
