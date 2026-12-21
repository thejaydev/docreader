---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
  - "**/*.test.*"
  - "**/*.spec.*"
  - "tests/**"
---

# Frontend Testing

Extends `testing.md`. Test behavior, accessibility, API integration, security, and performance, not only appearance.

## Strategy
- Write many fast unit and component tests, fewer integration tests, and a few end-to-end tests for critical journeys.
- Use the project's existing tools. Default stack when none exists:
  - Vitest for unit tests
  - React Testing Library for components
  - MSW for API mocking
  - Playwright for browser and end-to-end tests
  - axe-core for accessibility checks
  - Lighthouse for performance and accessibility audits
  - Storybook for isolated component states, only if the project already uses it
- Don't add a testing tool without a clear need.

## Workflow for Every Feature
Follow in order:
1. Requirements: list user actions, acceptance criteria, success paths, failure paths, and edge cases.
2. Plan the unit, component, integration, and end-to-end cases before writing code.
3. Build components in isolation and check each state.
4. Write unit and component tests (tests first where practical).
5. Test the API integration against MSW mocks first, then the real backend.
6. Run complete user journeys in a real browser (Playwright, or the Chrome extension per `testing.md`).
7. Check responsive layouts, keyboard navigation, overflow, and accessibility (axe plus manual keyboard pass).
8. Run the full suite to catch regressions. Check performance for heavy features.
9. Release check: lint, type check, all tests, and the production build must pass.

## Required Component States
For every API-dependent component, test each that applies:
- initial, loading, success, empty, error
- validation failure, disabled
- retry, network disconnection
- partial response
- request cancellation, stale response (data from a previous request or ID arriving late)

Example: the upload component must handle an invalid file, an oversized file, an interrupted upload, an indexing failure, and a successful index, not only the success path.

## Coverage by Level (RAG app)
- Unit: file validation, metric formatting, config validation.
- Component: document upload, chat input, source cards, evaluation table.
- Integration: API communication, job polling, query cancellation.
- End-to-end: upload PDF, index, ask a question, verify the citation, evaluate.
- Visual: dashboard layouts, chart rendering, mobile layout.
- Accessibility: keyboard navigation, dialogs, labels, focus management.
- Performance: large document lists, long chat history, streaming responses.
- Security: malicious Markdown, untrusted document text, unauthorized or malformed API responses.

## Folder Structure
```text
frontend/
  src/features/<name>/
    components/  hooks/
    tests/            # unit and component tests for the feature
  tests/
    integration/  e2e/  accessibility/  visual/
    fixtures/     mocks/
  vitest.config.ts
  playwright.config.ts
```
If the project already has a structure, follow it instead.

## CI Order
Install with the lockfile, then run: lint and type check, unit, component, integration, production build, Playwright end-to-end, accessibility and visual checks. Any failure blocks the merge.

Run full performance tests and expensive RAG evaluations (such as RAGAS) separately from pull-request checks.

## Hooks
These checks run automatically, see `CLAUDE.md`:
- After each edit: format and lint.
- When Claude stops: type check and unit/component tests.
- Before `git commit`: security review of staged changes.

Hooks do not run end-to-end tests, accessibility checks, or the production build. Run those yourself before declaring a feature done.
