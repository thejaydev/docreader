# Plan: workspace API (projects, documents + RAG ingestion, settings, chat sessions)

## Context
The frontend dashboard is built and says "Projects, Documents and Chats coming soon" because the
backend has no endpoints for them. This milestone adds them, following the project's own design
(`docs/VNSGU_RAG_Workshop_Technical_Requirements.md` sections 3-8, `database-erd.drawio`).
Chat **messages** are explicitly out of scope; so are Agentic/Graph RAG and Ollama answers.

Decisions already made with you:
- **Ingestion** runs as a background job with status (upload returns 202).
- **Settings** are per project (chunking, top-k, strategy, temperature); a chunking change marks
  documents as needing re-index instead of silently rebuilding.
- **Documents** are owned by the user and linked to projects (one upload, many projects).
- **RAG depth**: ingestion + vector index + a retrieval-check endpoint only.

## What exists and will be reused
- Layering: `schemas/` -> `api/v1/*.py` -> `services/` -> `repositories/protocols.py` +
  `sql_auth.py` + `unit_of_work.py` -> `db/models/`; Alembic head is `0004`.
- `CursorPage[Item]` for scrolled lists (`items`, `next_cursor`; default size set by the backend), `ApiError`, `ApiError` subclasses with fixed public
  messages (`core/errors.py`), `CurrentUser` dependency, `RateLimiters` + `enforce` (`api/dependencies.py`).
- `EmbeddingProvider.embed()` (`providers/embeddings.py`) and `embedding_model_cached`;
  `ChromaStore` (`providers/chroma.py`, ping/close only); lifespan (`core/lifespan.py`);
  `BackgroundTasks` already used for email.
- Test kit: in-memory UoW fakes (`tests/fakes/auth.py`), `FakeVectorStore` (`tests/support.py`),
  `tests/api/conftest.py` `make_app`, real-Postgres race helpers (`tests/integration/support.py`).

## Gaps this plan fills
1. `create_app` never builds an `EmbeddingProvider`; `ChromaStore` has no collection API.
2. `RequestSizeLimitMiddleware` caps every body at `MAX_REQUEST_BYTES` (1 MiB): uploads would 413.
3. No multipart parser, PDF reader or text splitter in `requirements.txt`.
4. No job runner, no storage folder for uploads, no workspace tables.

## Data model (migrations 0005 projects/settings/chat, 0006 documents/jobs, all reversible)
- `projects` (id, owner_id FK cascade, name 1-120, description <=2000, default_strategy, created_at,
  updated_at, deleted_at). Partial unique index on (owner_id, lower(name)) where not deleted.
- `project_settings` (project_id PK/FK, chunk_size, chunk_overlap, top_k, temperature,
  settings_version, updated_at) with CHECK bounds: size 200-2000, overlap 0..size/2, top_k 1-10,
  temperature 0-1. Defaults from the spec: 800 / 120 / 4 / 0.1.
- `documents` (id, owner_id, sha256, original_name, storage_key uuid, size_bytes, page_count, status
  uploaded|indexing|ready|failed, error_code, created_at); unique (owner_id, sha256).
- `project_documents` (project_id, document_id, added_at) PK on both.
- `index_versions` (id, document_id, family='vector', chunk_size, chunk_overlap, embedding_model,
  chunk_count, state building|ready|failed|superseded); unique per (document, size, overlap, model).
- `jobs` (id, owner_id, type, document_id, index_version_id, state queued|running|succeeded|failed,
  stage, completed_count, total_count, attempts, error_code, error_message safe text, created_at,
  started_at, finished_at, heartbeat_at).
- `chat_sessions` (id, project_id FK, owner_id, title 1-200, strategy, created_at, updated_at, deleted_at).

## API (all under /api/v1, login required; another user's resource always answers 404)
| Area | Routes |
|---|---|
| Projects | `POST/GET /projects`, `GET/PATCH/DELETE /projects/{id}` (DELETE is soft; documents are untouched) |
| Project documents | `GET /projects/{id}/documents`, `POST/DELETE /projects/{id}/documents/{document_id}` (link/unlink) |
| Documents | `POST /documents` (multipart PDF, optional `project_id`) -> 202 {document, job}; `GET /documents`, `GET /documents/{id}` (with index versions), `DELETE /documents/{id}`; `POST /documents/{id}/index` (queue or rebuild for a project's settings) -> 202 job |
| Jobs | `GET /jobs/{id}`, `GET /jobs?document_id=` (state, stage, completed/total pages) |
| Settings | `GET/PATCH /projects/{id}/settings` (PATCH reply lists `reindex_required` document ids), `GET /settings/defaults` (limits and defaults) |
| Retrieval check | `POST /projects/{id}/search` {query, top_k?} -> ranked chunks with distance, page, text |
| Chat sessions | `POST/GET /projects/{id}/chat-sessions`, `GET/PATCH/DELETE /chat-sessions/{id}` (title, strategy; soft delete). No messages. |

Rules: duplicate upload (same hash, same user) returns the existing document and queues no new job
unless the project's chunking has no ready index; delete is blocked with 409 while a job runs;
only strategy `simple` is selectable now (agentic/graph return a clear "not available yet" error).

## RAG pipeline (new modules)
- `providers/pdf.py`: pypdf reader. Checks `%PDF-` signature, encrypted/damaged files, page limit,
  per-page text with 1-based page numbers, reports empty pages. Never executes embedded content.
- `services/chunking.py`: `langchain-text-splitters` RecursiveCharacterTextSplitter per page (chunks
  never cross pages); deterministic chunk id = sha256(doc hash, page, index, size, overlap).
- `providers/embeddings.py`: lazy loader, built once in `create_app`, batch size from settings.
- `providers/chroma.py`: add `upsert_chunks`, `query`, `delete_document`; one cosine collection
  with metadata (document_id, index_version_id, page, chunk_index); `where` filters scope searches
  to the project's linked documents and the matching index version.
- `services/ingestion.py` + `workers/job_runner.py`: single worker thread (CPU embeddings, one job at
  a time). Stages parse -> chunk -> embed -> store -> finalize, progress written per batch,
  idempotent (clears that version's vectors first), failures stored as a safe error code. On startup:
  `running` jobs become `failed(interrupted)`, `queued` jobs are re-queued. Job claim is
  `SELECT ... FOR UPDATE SKIP LOCKED` so two workers can never run the same job.
- Storage: `DATA_DIR/uploads/<owner>/<uuid>.pdf`, written to a temp name then renamed; only the
  generated key touches the filesystem; no download endpoint.
- Upload guard: path-aware size limit (`MAX_UPLOAD_MB`=20 only on `POST /documents`, 1 MiB elsewhere),
  streamed SHA-256 and size cap, per-user document cap, upload rate limit.

## New settings (names only in `.env.example`)
`MAX_UPLOAD_MB`, `MAX_DOCUMENTS_PER_USER`, `MAX_PDF_PAGES`, `DEFAULT_CHUNK_SIZE`,
`DEFAULT_CHUNK_OVERLAP`, `DEFAULT_TOP_K`, `DEFAULT_TEMPERATURE`, `EMBED_BATCH_SIZE`,
`UPLOAD_RATE_LIMIT_PER_MINUTE`. New dependencies, pinned: `python-multipart`, `pypdf`,
`langchain-text-splitters` (plus a dev-only PDF generator for test fixtures).

## Pagination
The new lists scroll: `?limit=&cursor=` returns `{items, next_cursor}`, newest first, with the
default page size (20) set in the backend. The existing `/users` list stays offset-paged.

## Projects UI (changed after the first sketch)
Projects are folders in the sidebar (New, Rename, Delete, scroll to load more), in place of a
`/projects` cards page. `/projects/:id` holds Overview and Settings. Chats will nest under each
project when chat sessions are built.

## Flow for every feature
API endpoint plan -> test-case plan with edge cases (reviewed) -> tests -> endpoints and code ->
screen sketch -> frontend in the app's theme -> check in Chrome.

## Build order: one vertical slice at a time (your instruction)
Every slice runs the same loop, and a slice is only finished when it works end to end on the real
backend: **backend with tests -> draw.io sketch of its screens (you approve) -> frontend with
tests -> check against the real backend in the browser.** The sketch is drawn while the backend is
being built, so it is ready for review when the API is.

**Step 0 (first action after approval): save this plan as `docs/architecture/workspace-api-plan.md`**
(the full API plan, same content as this file) and link it from `backend/README.md`. No code yet.

### Slice 1: Projects (+ their settings)
- Backend (migration 0005): `projects`, `project_settings` tables; CRUD routes and
  `GET/PATCH /projects/{id}/settings`, `GET /settings/defaults`; ownership/validation/pagination
  tests, soft delete, race test for the unique project name. (Settings live here because each
  project owns one settings row, created with the project. Say so if you would rather defer them.)
- Sketch (new file `docs/architecture/diagrams/frontend-workspace-wireframes.drawio`, page 1,
  same sketch style as the existing wireframes): Projects list (cards, empty/loading/error states),
  New/Edit project dialog, delete confirmation, project page with Overview and Settings tabs
  (chunk size, overlap, top-k, temperature, strategy; the "re-index needed" notice), desktop,
  tablet, phone.
- Frontend: sidebar item **Projects**, `/projects` and `/projects/:id` routes (title in the header via
  route `handle`), `features/projects` (api, zod schemas, TanStack Query hooks, components, tests),
  toasts for request errors, inline field errors, skeletons. The dashboard's Projects tile becomes
  real (count and link). Search/pagination via URL params.
- Done when: create, rename, edit settings and delete a project in the real browser against the real
  backend, in both themes and at phone width; all checks green.

### Slice 2: Documents and the RAG ingestion pipeline
- Backend: migration 0006 (`documents`, `project_documents`, `index_versions`, `jobs`), upload guard
  and path-aware size limit, PDF provider with generated fixtures (text, empty page, encrypted,
  corrupt, wrong extension, huge, unicode), storage, duplicate detection, link/unlink, job
  endpoints; then chunking, embedding wiring, Chroma methods, job runner with restart recovery;
  retrieval-check endpoint `POST /projects/{id}/search`; fuzz and race tests; one real end-to-end
  test (real MiniLM + real Chroma folder + real Postgres).
- Sketch (page 2): the project's Documents tab: upload area with file picker and drag-and-drop, per-file
  rows (name, size, pages, status chip, progress bar fed by job stage and pages), link/unlink,
  delete confirmation, re-index banner after a settings change, retrieval-check panel with ranked
  chunks, page numbers and distances (no invented confidence percentage), error states per file.
- Frontend: documents tab, upload with client-side checks (type and size, server still decides),
  job polling at a bounded interval that stops on a finished state, re-index action, search panel.
- Done when: upload a real PDF in the browser, watch it index, search it, change chunk size and see the
  re-index notice, delete it.

### Slice 3: Chat sessions (no messages)
- Backend (migration 0007): `chat_sessions`, CRUD routes (soft delete), tests.
- Sketch (page 3): sessions list inside a project, new/rename/delete, empty state saying messages
  are coming, with the ChatGPT-style sidebar layout drawn on the earlier wireframes kept in mind.
- Frontend: sessions list and dialogs in the project page; no message box yet.
- Done when: create, rename and delete sessions in the browser against the real backend.

### Per-slice finish checklist
ruff + mypy + pytest + integration (races repeated 3x); frontend `npm run check`; browser check
against the real backend; README and `.env.example` updated; project memory updated; nothing
committed unless you ask.

## Tests to write
- Unit: chunking (page-bounded, overlap, determinism), PDF provider, settings validation, job state
  machine, ingestion with fake embeddings and fake store, startup recovery.
- API: every route's success, validation (422 field errors), 401, cross-user 404, pagination, soft delete,
  409 conflicts, upload errors (413, 415, 422, quota), no secrets or file paths in any response.
- Integration (real Postgres): races (duplicate simultaneous uploads -> one document; two index
  requests -> one active job; delete vs running job; two workers claiming one job; project-name
  uniqueness), migration up/down and model-drift check; real MiniLM + Chroma end-to-end search.

## Docs and housekeeping
Update `backend/README.md` (API table, new settings, pipeline notes), `CLAUDE.md` (stack/commands),
`.env.example` (names only), the draw.io ERD (add `project_settings`, `jobs`, `auth` tables), and
project memory. Frontend screens are built slice by slice (see Build order), not at the end.

## Verification
- `ruff format`, `ruff check`, `mypy main.py app tests scripts migrations`, `pytest`, `pytest -m integration`
  (repeat race tests 3x).
- Real run: `alembic upgrade head`, start the backend, then with curl as a real user: create a project,
  upload a small real PDF, poll `/jobs/{id}` to `succeeded`, `POST /projects/{id}/search`, confirm a
  chunk with the right page comes back, change chunk size and see `reindex_required`, delete the document.
- Confirm the 1 MiB limit still applies to other routes and a >20 MB upload is rejected with 413.

## Risks and notes
- First ingestion loads MiniLM (about 90 MB, several seconds); load lazily once and report it as a job stage.
- Embedding competes with Ollama for RAM on this machine; the worker runs one job at a time.
- Vectors are never shared between users (dedupe is per user), which keeps privacy simple.
- The spec says SQLite for metadata but the project settled on PostgreSQL; this plan uses PostgreSQL.
