# DocReader frontend

React, Vite and TypeScript (strict) single-page app for the DocReader backend.

## Pages

| Address            | Who                                             | What                                                                                                                                                                                                                                                                                                          |
| ------------------ | ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/login`           | signed out                                      | Sign in; every error is a toast, field mistakes stay inline                                                                                                                                                                                                                                                   |
| `/register`        | signed out                                      | Two steps: email and password, then the 6-digit code emailed to that address. The account is created only when the code is entered. Only available when the backend has registration and email switched on; otherwise it says registration is closed                                                          |
| `/forgot-password` | signed out                                      | Ask for a reset link by email; only when the backend has email configured                                                                                                                                                                                                                                     |
| `/reset-password`  | anyone with the emailed link                    | Choose a new password; the token is read from the link's `#token=` part and removed from the address bar at once                                                                                                                                                                                              |
| `/change-password` | forced on first sign-in or after an admin reset | Choose a new password                                                                                                                                                                                                                                                                                         |
| `/`                | any user                                        | Dashboard: your account details, the state of the service and its models, and your workspace counts (projects, documents, chat sessions). **Your account** and **Change password** open as dialogs from the account card; there is no separate account page or profile icon                                   |
| `/system`          | administrator                                   | Readiness checks with fix text, models, settings                                                                                                                                                                                                                                                              |
| `/admin`           | admin                                           | Administrators land here instead of the dashboard: totals, the ten newest users and their own account card. The menu shows Overview, Users and System status                                                                                                                                                  |
| `/evaluation`      | admin                                           | Retrieval runs over a sample question set: page precision, recall, F1, hit rate and MRR, with the passages behind each question; question sets from your own PDF (upload, write and approve questions); optionally generated answers with citation checks and time, and RAGAS scores per run and per question |
| `/users`           | administrator                                   | List, create, edit, reset password, unlock, activate and deactivate accounts                                                                                                                                                                                                                                  |

The sign-in page shows "Create an account" and "Forgot your password?" only when the backend's
`GET /auth/options` says those features are switched on, so no link ever leads to a dead end. When
they are off, accounts are created by an administrator on `/users`.

## Stack

React 19, React Router 7, TanStack Query (server data), Zod (runtime validation of every
response), Tailwind CSS 4, shadcn-style components in `src/components/ui` (we own the files)
on Radix, `motion` for animation, lucide icons, Vitest, React Testing Library and MSW.

Design: black and white that follows the system light or dark setting, sharp corners, hard offset
shadows, one red reserved for errors, IBM Plex Mono for all text. Tokens are CSS variables in
`src/styles/index.css`. Fonts and icons are bundled, so the app works offline.

## Setup

Run from this folder. Node 22.13 or newer.

```bash
npm install
cp .env.example .env        # lists names only: give every variable a value
```

`.env.example` explains each variable. Typical values: `VITE_API_BASE_PATH=/api/v1` and
`BACKEND_ORIGIN=http://127.0.0.1:8000`. Variables starting with `VITE_` are public (they end up in
the browser bundle), so never put a secret in them. The app refuses to start, with a message that
names the variable, when one is missing or malformed.

## Run

Start the backend first (see `../backend/README.md`), then:

```bash
npm run dev          # http://localhost:5173, /api is proxied to BACKEND_ORIGIN
```

The proxy keeps the browser and the API on one origin, so the HttpOnly refresh cookie works
without CORS. `npm run build && npm run preview` serves the production build on
http://localhost:4173 through the same proxy.

## Check

```bash
npm run check        # format, lint (zero warnings), strict type check, tests, production build
npm test             # tests only
```

## Layout

```
src/app/          routes, guards, app shell (sidebar, top bar, mobile drawer), startup error screen
src/features/     auth (session, forms), system (readiness), users: api, components, hooks, schemas, tests
src/lib/api/      the one API client, error classes, retry policy
src/lib/config/   validated environment variables
src/lib/motion.ts animation tokens
src/components/    ui (button, input, dialog, table, ...), toast, layout
src/styles/       design tokens
src/test/         shared test setup (MSW server, render helper)
```

## Notes

- API types are written as Zod schemas next to each feature. `openapi-typescript` is not used yet:
  its current release does not support TypeScript 6.
- Playwright and axe-core are added with the first end-to-end test.
- The production bundle is over 600 kB; routes will be split when the chat pages arrive.

## Chat

A chat streams its answer from `POST /chat-sessions/{id}/messages` (read with `fetch` in
`src/lib/api/sse.ts`). Answers are Markdown with raw HTML, images and outside links turned off;
citation numbers such as `[1]` open a tooltip with the file name, page and excerpt. Leaving the
chat or pressing Stop closes the connection and keeps the partial answer.
