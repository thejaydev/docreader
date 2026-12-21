---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
---

# Frontend: Framework-Specific Rules

Apply only the section that matches the repo. Check the installed framework version and follow its current docs.

## React with Vite (standalone SPA)
- Use Vite, TypeScript, the existing router, feature-level lazy loading, and an app-shell layout. Don't add Next.js to a client-only app without a demonstrated need.
- Use a server-data library (TanStack Query or SWR) for caching, invalidation, and polling when the app has substantial remote data.
- Configure SPA history fallback for deployed routes. Test direct navigation and page refresh.
- Proxy API requests in development. Make production routing reach the same API paths on purpose.
- Treat `VITE_*` variables as public. Validate required variables at startup and fail with a clear message.
- Add error boundaries for render failures. Handle errors explicitly in event handlers, promises, and requests.
- Verify the production build against the real backend, not just the dev server.

## Next.js
Prefer the App Router for new apps. Keep the existing router in established codebases unless a migration is approved.

- Default to Server Components. Add `'use client'` only where hooks, event handlers, or browser APIs are needed, and keep client boundaries small.
- Never import server-only code or secrets into client modules. Pass Client Components only minimal serializable data. Mark privileged modules `server-only`.
- Choose rendering, caching, and revalidation explicitly for each route and request. Don't assume cache defaults match across versions.
- Never cache personalized or sensitive responses across users. Verify cache scope and freshness for protected records, job status, chat, and evaluation.
- Fetch data in Server Components directly from the approved upstream. Don't route through the app's own Route Handler without a reason.
- Use Route Handlers or Server Actions only for a clear role (BFF, session handling, form mutation, webhook). Don't duplicate an existing backend's domain logic.
- Treat each Server Action and Route Handler as a public endpoint: validate the payload, authenticate and authorize independently, return sanitized DTOs, and handle errors.
- Use `Link`, `Image`, and font optimization only when compatible with deployment and offline needs.
- Add route-level loading UI, error boundaries, and not-found UI where relevant.
- Treat `NEXT_PUBLIC_*` as public. Keep keys and secret-requiring endpoints server-only. Test build and run with production settings.
- Prevent hydration mismatches: keep initial server and client markup identical, isolate browser-only APIs, and fix the cause instead of suppressing warnings.
