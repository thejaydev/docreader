---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
---

# Frontend: Security and Privacy

These add to `security.md`.

## Untrusted Content
- Treat user input, model output, Markdown, extracted document text, and API content as untrusted.
- Render text escaped. Never use `dangerouslySetInnerHTML`. If rich HTML is truly required, use a maintained sanitizer with an allowlist and safe URL handling.
- Render Markdown with raw HTML disabled.
- Never execute content embedded in an uploaded document, prompt, or response.

## Secrets and Access
- Never put secrets in source code, client bundles, public env variables (`VITE_*`, `NEXT_PUBLIC_*`), or URLs. Everything in the frontend is public.
- Enforce authorization on the server. Disabled buttons, redirects, and hidden components are not access control.
- Handle sessions with the project's approved auth design. Don't store bearer tokens in `localStorage` by default. For cookie-based auth on mutating requests, the server must provide CSRF protection.

## Data Leaks
- Never leak sensitive data through analytics, console logs, browser storage, clipboard exports, or error messages.
- Confirm destructive actions with a clear description. Show success only after the backend confirms it.
- With the backend team: set a Content Security Policy, use HTTPS in shared deployments, audit dependencies, and give APIs least privilege.
