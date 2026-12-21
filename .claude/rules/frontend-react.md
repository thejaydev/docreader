---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
---

# Frontend: React and TypeScript

## Approach
- Before changing code, identify whether the repo uses React with Vite or Next.js. Apply only the matching section in `frontend-frameworks.md`.
- Read the existing components, API contracts, and tests first.
- Keep the existing architecture, dependencies, package manager, and conventions. Don't migrate frameworks, swap the UI library, or add a dependency without a justified requirement.
- Choose the simplest reliable solution. No abstractions for hypothetical reuse and no needless global stores or wrapper components.
- Never present mock data, hardcoded success states, or unimplemented controls as working behavior. Remove dummy controls.

## TypeScript
- Keep strict mode on and the type check passing. Never disable type or lint rules to get a build through.
- Type component props, function boundaries, API request and response contracts, and error shapes. Let inference handle obvious local variables.
- Avoid explicit `any`, unsafe `as` assertions, and non-null `!`. If one is unavoidable at a narrow boundary, add a one-line comment explaining why.
- Treat external input as `unknown` until validated. Validate at runtime at trust boundaries (API responses, route params, form submissions, imported files, persisted settings) with a schema library. TypeScript types do not validate runtime data.
- Model mutually exclusive states with discriminated unions, not combined booleans: `{ status: "loading" } | { status: "error"; error: AppError } | { status: "ready"; data: Document }`.
- Name components and types in PascalCase, hooks with a `use` prefix, everything else in camelCase. Use domain names (`DocumentUploadForm`, not `Box2`).

## Project Structure
Organize by feature. This layout is a guide; don't rename existing files to match it.

```text
src/
  app/ or pages/ or routes/   # routes only; compose features
  features/<name>/            # api/ components/ hooks/ schemas/ types/ utils/ tests/
  components/ui/              # reusable primitives, no business logic
  components/layout/          # app shell, navigation
  lib/api/                    # shared client, error normalization, auth
  lib/config/                 # validated environment config
  styles/                     # design tokens, global styles
  test/                       # shared test setup and fixtures
```

- Keep UI primitives independent of feature logic.
- Separate presentation, orchestration, network access, domain logic, and validation. Route and page modules only compose features.
- Keep domain decisions, security enforcement, document processing, model calls, and evaluation calculations on the backend. Frontend validation is for usability, not security.
- Colocate a feature's components, hooks, schemas, and tests. Move code to shared modules only when a second feature needs it.
- No circular imports. Never import another feature's internals; expose a stable public interface (for example `index.ts`).
- Use the existing path aliases consistently.

## Components and Hooks
- Use function components. Keep render pure: no mutating props or state, no subscriptions, no requests or writes during render.
- Follow the Rules of Hooks: call hooks only at the top level of components or custom hooks, never in conditions, loops, or plain functions.
- Never mutate state directly. Use immutable updates, and a functional setter when the next value depends on the previous one.
- Use stable record IDs as list keys. Never use array indexes for items that can reorder.
- Prefer small focused components and composition. Extract a custom hook only to encapsulate reusable stateful behavior.
- Derive values from canonical state during render. Don't copy props or derived values into state.
- Use `useEffect` only to sync with external systems or subscriptions. Put user actions, form submission, filtering, and calculations in event handlers or render, not effects.
- Declare correct effect dependencies. Clean up subscriptions and timers, and cancel or ignore obsolete requests. Code must work under React Strict Mode.
- Add `React.memo`, `useMemo`, or `useCallback` only for measured expensive work or when a consumer needs a stable identity.
- Implement real click, keyboard, form, and navigation behavior for every control.

## State
Choose the owner by kind of state:

- Local input, modal open, expanded section: `useState`, or `useReducer` for meaningful transitions.
- Shared view state: nearest common parent, or context for cross-tree values.
- Remote server data: the framework's data fetching, or TanStack Query or SWR.
- Shareable filters, sort, pagination, selected item: URL search params.
- State shared across features: the project's existing store (Zustand or Redux Toolkit), only when needed.
- Forms: native forms, or React Hook Form with schema validation for complex forms.

Rules:
- Keep one authoritative copy of each value. Derive counts, filtered lists, and status labels.
- Don't copy server collections into a global store.
- Keep state close to where it is used. Lift it only when sharing requires it. Reset it explicitly when switching to a different entity.
- Never persist credentials, source documents, chat content, or sensitive API data in browser storage.
- Treat persisted state as untrusted input and validate it on load. Persist only approved preferences.
