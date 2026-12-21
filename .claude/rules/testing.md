# Testing

## TDD Workflow
- For new behavior, write a failing test first, then the minimum code to pass it, then refactor.
- For bugs, reproduce with a failing test before fixing.
- Refactor only while tests are green.

## What to Test
- Add or update tests for every behavior change and bug fix.
- Prefer black-box tests: test public behavior (inputs and outputs), not internal structure. Tests must survive refactoring unchanged.
- Use white-box tests only for complex logic with many combinations (for example one strategy at a time) or shared library code.
- Cover edge cases and error paths, not only the happy path.

## Test Types
- Fast tests: test use cases and business logic with I/O (database, network, file reads) mocked. Run them after every change.
- Slow tests (end-to-end): run with real infrastructure (real database, real routes). Run before pushing or deploying.
- Never use an in-memory or embedded database as a substitute for the real one in end-to-end tests.
- For endpoints that accept input, add fuzz-style cases: huge input, unusual unicode, injection strings, malformed files.
- For performance-critical endpoints, add load tests.

## Browser Verification (Full Flow)
- When an integration or feature is complete, verify the whole flow in a real browser with the Claude in Chrome tools, in addition to automated tests.
- Start the app (and its dependencies) first. Never report a UI or integration task as done without running it.
- Procedure:
  1. Call `tabs_context_mcp`, then open a new tab for the app. Don't reuse old tab IDs.
  2. Walk through the main user journey end to end (for example open a document, view it, navigate, search).
  3. Test edge cases: empty state, invalid or corrupt file, large file, unsupported type, and failed requests.
  4. Read console messages (`read_console_messages`) and network requests (`read_network_requests`). Fix any errors or failed calls.
  5. Check that features unrelated to the change still work (regression check).
- Never trigger JavaScript alert, confirm, or prompt dialogs. They block the browser tool.
- If browser calls fail after 2-3 attempts, stop and tell the user what failed. Don't keep retrying.
- If the browser can't be used, say so explicitly instead of claiming the flow was verified.

## Frontend Tests
- Follow `frontend-testing.md` for the frontend workflow, required component states, and tooling.
- Use mock fixtures for unit tests, but test core integration against the real backend.
- Never weaken or delete a test to hide a defect.
- Add a regression test for every fixed bug.

## Test Data
- Use realistic data, not placeholders. Don't use `foo`, `test123`, `asdf`, `lorem ipsum`, or `John Doe`.
- Use realistic documents: real-looking PDFs, DOCX, and text files with multiple pages, headings, tables, images, and varied encodings and languages.
- Use realistic names, emails, dates, IDs, and sizes that match what production would contain.
- Include realistic messy cases: scanned pages, special characters, very long lines, empty pages, and slightly malformed files.
- Generate varied data with a faker-style library or committed fixtures. Keep fixtures small enough to commit.
- Never use real personal data or production data in tests.

## Test Quality
- Keep each test focused on one behavior, with a name that states the expected outcome.
- Keep tests simple and readable. Avoid logic, loops, and heavy setup inside tests.
- Mock only external services and network. Prefer real parsers and files.
- Keep tests deterministic: no reliance on time, ordering, or network.
- Keep fixture documents small and under a dedicated fixtures directory.

## Before Finishing
- Run the full test suite before declaring a task done.
