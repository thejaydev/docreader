# DocReader

<!-- One-line description: what DocReader does and who it is for. -->

## Project Overview

- **Stack:** Backend in `backend/`: Python 3.14, FastAPI, PostgreSQL (Docker Compose) with SQLAlchemy and Alembic, ChromaDB for vectors (local embedded store via `CHROMA_DIR`, no account or key; one `chunks` collection), httpx, Sentence Transformers (all-MiniLM-L6-v2), Ollama through LangChain (`llama3.2:3b` answers, `qwen2.5:7b` judge), Argon2id and JWT auth with admin-created accounts and email-verified sign-up, projects and per-project settings (`/api/v1/projects`), PDF upload with background indexing and chunk search (`/api/v1/documents`; worker in `app/workers/`), chat sessions with streamed, source-cited answers (`/api/v1/chat-sessions`, SSE; model prompts are Markdown files in `app/prompts/`; the `agentic` strategy is a LangGraph loop in `app/services/agent.py`; the `graph` strategy builds a knowledge graph in the background worker (`app/services/graph_build.py`, `graph_search.py`, NetworkX)). pip with pinned requirements. Frontend in `frontend/`: React 19, Vite, strict TypeScript, React Router, TanStack Query, Zod, Tailwind CSS 4, `motion`, Vitest, React Testing Library and MSW, npm with exact pinned versions (auth screens, dashboard, an admin section with overview, users and system status, and projects in the sidebar with a page for each project: description, settings dialog, chats with streamed answers, citation tooltips and the agent's steps, sources with PDF upload, a knowledge-graph panel to build the graph for Graph RAG, and a retrieval test).
- **Evaluation:** `backend/app/evaluation/` (admin-only scoring of retrieval, plus optional generated answers with citation checks and RAGAS scores (`ragas_provider.py` is the only RAGAS import; needs `requirements-eval.txt`), over the sample set in `sample/`; tests in `tests/evaluation/`). Nothing else imports it except `main.py` and the Alembic setup.
- **Entry point:** `backend/app/main.py` (`create_app` factory). Setup and routes: `backend/README.md`.

## Commands

Run from `backend/`. Everything backend-related lives there, including `.venv`.
- Install: `python3.14 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt`
- Dev: `.venv/bin/python main.py`, or with reload `.venv/bin/uvicorn app.main:create_app --factory --reload` (needs `.env`, Postgres via `docker compose up -d`, `alembic upgrade head`)
- Test: `.venv/bin/python -m pytest` (unit and API); `.venv/bin/python -m pytest -m integration` (real Ollama, Postgres including the race tests, embedding model)
- First admin: `.venv/bin/python -m scripts.create_admin --email you@example.com` (needs `alembic upgrade head` and `JWT_SECRET` in `.env`)
- Lint/format: `.venv/bin/ruff format . && .venv/bin/ruff check . && .venv/bin/mypy main.py app tests scripts migrations`
- Build: none for the backend yet.

Frontend commands run from `frontend/` (Node 22.13+, details in `frontend/README.md`):
- Install: `npm install`, then `cp .env.example .env` and fill every variable (names only in the example)
- Dev: `npm run dev` (needs the backend running; `/api` is proxied to `BACKEND_ORIGIN`)
- Check: `npm run check` (format, lint with zero warnings, strict type check, tests, production build); tests alone: `npm test`

The hooks below look for tools in a repo-root `.venv`, so they do nothing for `backend/`. Run the lint, type check and tests above by hand until the hooks are updated.

## Rules

Detailed rules live in `.claude/rules/` and are loaded automatically:

- `code-style.md` — naming, structure, errors/logging, comments
- `testing.md` — TDD workflow, what and how to test
- `architecture.md` — module dependencies, project organization
- `git-workflow.md` — branches, conventional commits, hooks, PRs
- `security.md` — secrets, input validation, access, crypto, rate limiting
- `api.md` — API design, validation, versioning, documentation
- `database.md` — migrations, seeding, backups, access
- `operations.md` — config, logging, monitoring, shutdown, deployment
- `frontend-react.md` — approach, TypeScript, structure, components, hooks, state (loads for `.tsx`/`.jsx`)
- `frontend-data.md` — API client, UI states, requests and mutations
- `frontend-ui.md` — design system, accessibility, performance
- `frontend-security.md` — untrusted content, secrets, data leaks
- `frontend-frameworks.md` — React/Vite and Next.js specific rules
- `frontend-rag.md` — RAG workbench UI rules (citations, retrieval, evaluation)
- `frontend-testing.md` — frontend test workflow, required states, CI order

## Hooks

Configured in `.claude/settings.json`, scripts in `.claude/hooks/`. If a tool call is blocked, read the message and fix the cause. Never work around a hook.

- Before Bash: blocks `rm -rf`, force-push, `--no-verify`, `git add -A` and `git add .`, and non-Conventional-Commit messages.
- Before Write or Edit: blocks secrets files (`.env`, keys, certificates), `.git/`, and secrets in content.
- Before `git commit`: a headless Claude agent runs the security review on staged changes and blocks the commit on high or medium issues. Skip once with `DOCREADER_SKIP_SECURITY_REVIEW=1`.
- After Write or Edit: runs the project's formatter and linter on the file.
- When Claude stops: runs the type check and tests if source files changed.
- Hooks do not run end-to-end tests, accessibility checks, or the production build. Run these before declaring work done.

## Definition of Done

Before delivering frontend work, confirm each item and report anything not run:
- Real functionality, no dummy success data.
- Strict type check and lint pass, with no unexplained suppressions.
- API integration follows the existing contracts.
- Loading, empty, error, and retry states verified.
- Keyboard behavior and responsive layout verified.
- Untrusted content handled safely.
- Relevant tests and the production build ran.
- New dependencies or architecture changes are justified.
- Docs updated where behavior changed.

## General Guidelines

- Make the smallest change that solves the task; no unrequested refactors or features.
- Read existing code before editing and follow its conventions.
- Ask before destructive or hard-to-reverse actions.
- Update this file when commands, stack, or conventions change.
