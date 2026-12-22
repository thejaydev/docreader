# DocReader backend

FastAPI service for the RAG workbench. This milestone is the foundation: configuration, error
and logging conventions, health and readiness checks, the Ollama and embedding providers,
PostgreSQL with Alembic migrations, the local ChromaDB store, and authentication with
administrator-managed accounts, optional self-registration, and password reset by email. Documents, jobs and retrieval strategies come next.

## Stack

Python 3.14, FastAPI, PostgreSQL (Docker Compose), SQLAlchemy 2 + Alembic, httpx, Argon2id and
JWT for authentication, Sentence Transformers (`all-MiniLM-L6-v2`, CPU), ChromaDB (local,
embedded), Ollama (`llama3.2:3b` answers, `qwen2.5:7b` judge).

## Setup

Run from this folder.

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt

cp .env.example .env                 # lists names only: give every variable a value, see below
docker compose up -d                 # Postgres on 127.0.0.1:5433
.venv/bin/alembic upgrade head       # apply migrations
.venv/bin/python -m scripts.prepare_models   # one-off embedding model download (needs internet)
.venv/bin/python -m scripts.create_admin --email you@example.com   # first administrator

ollama pull llama3.2:3b
ollama pull qwen2.5:7b
```

`.env.example` contains only variable names; the comments beside each one suggest a typical value.
Fill in every variable in `.env` (the app names any it finds empty). Use one strong password in
`POSTGRES_PASSWORD` and inside `DATABASE_URL`, and set `JWT_SECRET`, which must be a real random
secret of at least 32 characters:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`create_admin` asks for the password twice at the terminal and never accepts it as an argument.
The administrator must change it at first login. Without a terminal (Docker, CI) set
`ADMIN_PASSWORD` in the environment instead.

If Docker Desktop is your default Docker context but the system daemon is the one running, prefix
Docker commands with `DOCKER_HOST=unix:///var/run/docker.sock`.

## Run

```bash
source .venv/bin/activate
python3 main.py
```

`main.py` reads the host, port and log level from `.env`. For auto-reload while developing, use
`uvicorn app.main:create_app --factory --reload` instead. The virtual environment must be active
(or call `.venv/bin/python main.py`); the system `python3` does not have the packages.

Interactive API docs are at http://127.0.0.1:8000/docs.

## API

All routes are under `/api/v1`. Only `health/live`, `auth/login`, `auth/refresh` and
`auth/logout` are public; everything else needs `Authorization: Bearer <access token>`.

| Route | Who | Purpose |
|---|---|---|
| `GET /health/live` | public | Process is up |
| `GET /health/ready` | any login | Data folder, database and schema version, vector store, embedding cache, Ollama, models; 503 when something required is missing, each failure with a fix |
| `GET /models`, `GET /config` | any login | Configured models and their readiness; non-sensitive settings |
| `POST /auth/login` | public, rate limited | Email and password for an access token (15 min) and a refresh cookie |
| `GET /auth/options` | public | Which optional features are on: `registration_enabled`, `password_reset_enabled` |
| `POST /auth/register` | public, rate limited | Step one of sign-up: email a 6-digit code; answers the same for any address; only when `ALLOW_REGISTRATION=true` and email is configured |
| `POST /auth/register/resend` | public, rate limited | Email a new code after a short wait; same answer whether or not one was sent |
| `POST /auth/register/verify` | public, rate limited | Step two: the code creates the account and signs it in |
| `POST /auth/forgot-password` | public, rate limited | Email a one-time reset link; always answers 202 so addresses cannot be probed; 503 when email is not configured |
| `POST /auth/reset-password` | public, rate limited | Set a new password with a valid link; ends every session of the account |
| `POST /auth/refresh` | refresh cookie | Rotate the cookie, get a new access token |
| `POST /auth/logout` | refresh cookie | End this device's session |
| `GET /auth/me` | any login | The current user |
| `POST /auth/change-password` | any login | Change your password; other devices are signed out |
| `POST /users`, `GET /users`, `GET /users/{id}`, `PATCH /users/{id}` | admin | Create, list, read and update accounts |
| `POST /users/{id}/reset-password`, `POST /users/{id}/unlock` | admin | Set a new password; clear a lockout |
| `POST /projects`, `GET /projects` | any login | Create a project; list your own, newest first, by cursor |
| `GET /projects/{id}`, `PATCH /projects/{id}`, `DELETE /projects/{id}` | owner | Read, change and soft-delete a project |
| `GET /projects/{id}/settings`, `PATCH /projects/{id}/settings` | owner | Chunk size, overlap, top-k and temperature |
| `GET /settings/defaults` | any login | Starting values and allowed ranges |

How sessions work:

- The refresh token lives only in an `HttpOnly`, `SameSite=Strict` cookie scoped to
  `/api/v1/auth`. The browser app keeps the access token in memory.
- Refresh tokens rotate on every use. Replaying an old one more than
  `REFRESH_REUSE_GRACE_SECONDS` after rotation is treated as theft and ends the whole session.
  A replay inside that window (a second browser tab) gets `refresh_in_progress`; retry once.
- Five wrong passwords lock an account for 15 minutes. A wrong, unknown, disabled or locked
  account all give the same `invalid_credentials` response.
- A user created by an administrator, or whose password an administrator reset, can only call
  `/auth/me`, `/auth/change-password` and `/auth/logout` until the password is changed.
- Deactivating a user, changing their password, or resetting it signs them out at once. An access
  token already issued stays valid for up to 15 minutes after a logout; the account checks above
  apply on every request.

Password rules (sign-up, changing, resetting, and admins creating or resetting accounts): 12 to 128
characters including at least one lowercase letter, one uppercase letter, one number and one
special character (not a letter, digit or space). Signing in only needs a non-empty password, so
older accounts keep working. The same rules are shown as a live checklist in the frontend.

Registration and password reset:

- Self-registration is on by default (`ALLOW_REGISTRATION=false` switches it off) but is only
  available once the SMTP settings are filled in, because every sign-up is confirmed by email. New accounts are always
  ordinary users: the request accepts only an email and a password, and any other field is refused.
- Sign-up is confirmed by email. `POST /auth/register` stores a pending sign-up (the password hash
  and a keyed hash of a random 6-digit code) and emails the code. No account exists until
  `POST /auth/register/verify` receives the right code, so nobody can claim an address they do not
  own. A code works for 10 minutes and once. Five wrong guesses cancel the sign-up, the code is
  bound to its address, and a new one can be sent after 60 seconds, up to five times.
- Registering an address that already has an account gets exactly the same answer as a new one, and
  no email is sent, so the form cannot be used to find out who has an account.
- Before every sign-up, resend and forgot-password request the API checks that the mail server
  accepts a connection and the login (cached 30 s, or 10 s after a failure). When it does not,
  every caller gets the same `503 email_delivery_failed` with a plain message, so a mail outage is
  visible to the user and still reveals nothing about which addresses have accounts.
- Forgot-password needs email. Set `SMTP_HOST` and `SMTP_FROM_ADDRESS`. Links point at the
  frontend: `PUBLIC_APP_URL` if set, otherwise the first `CORS_ALLOWED_ORIGINS` entry. The link
  looks like `<frontend>/reset-password#token=...`: the token is
  after the `#`, so it is never sent to a server or written to an access log. It works once and
  expires after `PASSWORD_RESET_MINUTES` (30 by default). Only its SHA-256 hash is stored.
- Asking for a link always gives the same answer whether or not the address has an account, and
  the email is sent after the answer, so neither the reply nor its timing reveals who has one.
  A mail failure is logged (without the link) and does not change the reply.
- Using a link ends every session of that account, clears a lockout, and is recorded in the audit
  log. A new request cancels the earlier link.

Every response carries an `x-trace-id` header. Errors share one shape:
`{"code", "message", "trace_id", "field_errors"?}`.

Projects:

- The project, settings and user-management routes share one allowance per signed-in user:
  `API_RATE_LIMIT_PER_MINUTE` (120). Past it they answer `429 rate_limited` with `Retry-After`.
- Creating one requires `chunk_size`, `chunk_overlap`, `top_k` and `temperature` along with the
  name; read `GET /settings/defaults` for the values to prefill.
- A project belongs to one user. Anyone else, administrators included, gets `404`.
- Names are 1 to 120 characters and unique per user, ignoring case. Deleting frees the name.
- `GET /projects?limit=&cursor=` returns `{"items", "next_cursor"}` for infinite scroll. The page
  size defaults to 20 (at most 100). Send `next_cursor` back to load more; `null` means the end.
  Other list endpoints (`/users`) still page by offset.
- Strategies that are not available here answer `strategy_unavailable`.
- The suggested starting values are `DEFAULT_CHUNK_SIZE` (800), `DEFAULT_CHUNK_OVERLAP` (120),
  `DEFAULT_TOP_K` (4) and `DEFAULT_TEMPERATURE` (0.1).

The full plan for projects, documents and chat sessions is in
[`docs/architecture/workspace-api-plan.md`](../docs/architecture/workspace-api-plan.md).

## Documents

Upload a PDF, and a background worker reads it page by page, splits it into chunks, embeds them
with the local model and stores them in Chroma. Run `python -m scripts.prepare_models` once first.

| Route | Purpose |
|---|---|
| `POST /documents` | Multipart `file`, optional `project_id`. `202` with `{document, job}` |
| `GET /documents`, `GET /documents/{id}` | Your documents; one includes its index versions |
| `GET /documents/limits` | `{max_upload_mb}` |
| `DELETE /documents/{id}` | Removes the file and its chunks. `409` while it is being indexed |
| `GET /projects/{id}/documents` | Documents in a project, each with `index_status` |
| `POST`, `DELETE /projects/{id}/documents/{document_id}` | Add to or remove from a project |
| `POST /documents/{id}/index` | `{project_id}`: index with that project's chunking |
| `GET /jobs/{id}` | `queued`, `running`, `succeeded` or `failed`, with page progress |
| `POST /projects/{id}/search` | `{query, top_k?}`: matching chunks with page and distance |

- Only text PDFs: there is no OCR, so a scanned file fails with `no_text`.
- Upload errors: `413` too large, `415` not a PDF, `422` empty, damaged, password-protected or too
  many pages, `409` document limit. Only this route accepts a body above `MAX_REQUEST_BYTES`.
- The same file uploaded again by the same user returns the existing document.
- Changing a project's chunk size or overlap makes its documents `needs_reindex`; search skips
  them until they are indexed again.
- Jobs run one at a time inside the API process. Run one API process; a job cut off by a restart
  is marked `interrupted` and can be started again.

## Chats

Chat sessions are named conversations inside a project.

| Route | Purpose |
|---|---|
| `POST /projects/{id}/chat-sessions` | `{title?}` (default "New chat"). `201` with the chat |
| `GET /projects/{id}/chat-sessions` | Newest first, `limit` and `cursor` |
| `GET /chat-sessions/{id}` | One chat |
| `PATCH /chat-sessions/{id}` | `{title}`, 1 to 200 characters |
| `DELETE /chat-sessions/{id}` | `204`; the chat is hidden, not erased |

Another user's chat, a deleted one and a chat of a deleted project all answer `404`.

### Stats

`GET /stats` returns `{projects, documents, chat_sessions}` for the signed-in user. Deleted
projects and chats are not counted; a document counts once if it is in any project that is left.

### Admin

`GET /users` also accepts `order=newest` (default `oldest`); the admin overview shows the latest ten.

`GET /admin/stats` (administrators only) returns `{users, active_users, admins, documents}` across
all accounts. Counts only.

### Evaluation

Code lives in `app/evaluation/`; nothing else imports it apart from `main.py` and the Alembic
setup. Administrators only, under `/evaluation`: `GET /datasets`, `GET /datasets/{id}`,
`POST /runs` (`dataset_id`, `chunk_size`, `chunk_overlap`, `top_k`; one unfinished run at a
time), `GET /runs`, `GET /runs/{id}`, `GET /runs/{id}/cases/{case_id}`,
`POST /runs/{id}/cancel`.

Your own documents: `POST /datasets` (multipart PDF, optional `title`) makes a draft set;
`POST`, `PATCH`, `DELETE /datasets/{id}/cases[/{case_id}]` edit its questions (question,
expected answer, answer pages); `POST /datasets/{id}/approve` locks it so it can be run;
A question may instead be `unanswerable` (no answer
pages): runs with answers report how many of those were refused, and how many answerable ones
were refused by mistake. Chat and evaluation answer "not
found" without asking the model when even the closest passage is farther than `RETRIEVAL_MAX_DISTANCE`
(default 0.75; set it empty to turn the check off).
`DELETE /datasets/{id}` removes it and its file, keeping past results. PDFs are stored under
`DATA_DIR/evaluation/`. Scanned PDFs are refused. Drafting questions automatically is not
built yet. A run measures page precision, recall, F1,
hit rate and MRR. With `with_answers`, the
answer model also answers each question as chat does (at temperature 0), and the run reports how
often it cited a source, how often it cited the right page, and seconds per answer. No model
judges the answers yet. The sample set is in `app/evaluation/sample/`; all of
it is fictional. Run `alembic upgrade head` for its tables.

`with_ragas` (needs `with_answers` and `pip install -r requirements-eval.txt`) adds RAGAS
scores from `JUDGE_MODEL`, after all answers are written: context precision, context recall,
context entity recall, noise sensitivity (lower is better), faithfulness, response relevancy and
answer correctness. It takes about 45 seconds a question on a laptop GPU and is refused when
chunk size times top-k exceeds 8000 characters. A score the judge fails to give is reported as
failed. A small local judge is not always right: read the answers before trusting a number.

### Retrieval strategies

`simple` searches by meaning. `hybrid` also searches by keyword (BM25, in
`app/services/retrieval.py`) and merges the two lists by reciprocal rank fusion. A project's
A chat has no strategy of its own: each question uses the project's `default_strategy` as it is then, and the answer records which one it used (`strategy` on the message; empty on older answers). `PATCH /chat-sessions/{id}` only renames.
`POST /projects/{id}/search` and `POST /evaluation/runs` take an optional `strategy`.
`hybrid_rerank` re-orders the top 20 hybrid passages with a cross-encoder. It is offered only
when `RERANK_MODEL` is set and downloaded (`python -m scripts.prepare_models`, then restart);
`RERANK_MIN_SCORE` is its optional "not found" cut-off.

`agentic` lets the answer model pick tools (search, read a whole page, list documents) until a
drafted answer passes a support check, within 6 tool calls, 3 searches and
`AGENT_TIME_LIMIT_SECONDS`. Chats stream a `step` event for each action and save `steps` on the
message; search returns `steps` with what it gathered and counts against the message rate limit.
It is slower than one search; on the sample handbook it refused every unanswerable question but
was not otherwise better than `hybrid_rerank` (see `docs/architecture/retrieval-strategies-plan.md`). Needs `alembic upgrade head`.

`graph` (Graph RAG, knowledge-graph-assisted; not Microsoft GraphRAG) answers from relationships
read out of the documents. It needs a build first:

| Route | Purpose |
|---|---|
| `POST /projects/{id}/graph` | Queue a build from the project's ready sources (202); 409 `graph_busy` or `no_sources` |
| `GET /projects/{id}/graph` | Latest build: status, progress, counts, dropped replies; `usable`, `out_of_date` |
| `GET /projects/{id}/graph/relations` | The searchable graph's relationships, each with its document, page and sentence |

The worker that indexes documents runs builds too, one model call per chunk, using `GRAPH_MODEL`
(the judge model when unset), which also writes Graph RAG answers. A relationship is kept only
if its type is known, both ends are listed and its quoted sentence is in the chunk; the counts of
those that are not are shown. A build is saved only when it finishes, and a failed one leaves the
previous graph in use. Questions find entities by every word of their name; when none is spelled out, the (up to 3) entities whose names are closest in meaning to the question and at least `GRAPH_SEED_MIN_SIMILARITY` (0.5) close are used, and an unrelated question still finds nothing. The walk then goes at most 2
relationships (25 entities, 8 passages) and give Veda the original passages, never the graph's
wording. Chats and search with `graph` and no finished graph fail with `graph_not_ready`; search
returns the entities found and the path walked under `graph`. Needs `alembic upgrade head`
(0018) and `networkx` (pinned). Evaluation runs accept `graph`: the graph is built in memory from the question set's document (a minute or so) and the answers are written by the graph model.

### Messages

| Route | Purpose |
|---|---|
| `GET /chat-sessions/{id}/messages` | Newest first; `cursor` loads older ones |
| `POST /chat-sessions/{id}/messages` | `{content}` up to 4000 characters. Replies with `text/event-stream` |

Events, in order: `question` (the saved message), `sources` (`{sources: [{number, document_id,
document_name, page, excerpt}]}`), `token` (`{text}`, repeated), then `done` (the saved answer) or
`error` (`{code, message, answer}`). The request is a `POST` with the login header, so read it with
`fetch`, not `EventSource`. Closing the connection stops the answer and keeps what was written.

- One answer at a time per chat (`409 answer_in_progress`), 10 questions a minute (`429`).
- A greeting or thanks on its own ("hello") gets a short reply without searching the documents.
- With no ready source the answer says so and the model is not called (`no_sources`).
- Each answer keeps a 300-character excerpt of its sources, even if the document is deleted later.
- Needs Ollama running with `ANSWER_MODEL` installed.
- What the model is told lives in `app/prompts/*.md`; restart after editing.
- Diagram of the whole chat bot: [`chatbot-architecture.drawio`](../docs/architecture/diagrams/chatbot-architecture.drawio).
- The model is called through LangChain (`ChatOllama`). LangSmith tracing is switched off in code,
  so prompts and document text stay on this machine.
- After the first answer the same model writes a short chat title from the first question; if it
  can't, the start of the question stays as the title.

## Test and check

```bash
.venv/bin/python -m pytest                 # unit and API tests, no external services
.venv/bin/python -m pytest -m integration  # real Postgres (including the race-condition tests), Ollama, embeddings
.venv/bin/ruff format . && .venv/bin/ruff check .
.venv/bin/mypy main.py app tests scripts migrations
```

Integration tests read the real environment or `.env`, run migrations in a throwaway database,
and skip with a reason when a service is unavailable. The auth settings fall back to test values
when they are not set.

## Layout

```
app/core/          config, errors, logging, trace ID, security (hashing, JWT), rate limiter
app/middleware/    trace ID, request logging, request size limit
app/api/v1/        routes; api/dependencies.py holds the login and role checks
app/schemas/       request and response models (auth, users, paging, errors)
app/constants/     fixed values shared by models and schemas (roles, audit events, limits)
app/services/      auth, user management, readiness checks, model catalog
app/repositories/  database access behind protocols, and the unit of work (one transaction)
app/providers/     Ollama client, embedding model, Chroma store
app/db/            SQLAlchemy base, the Database wrapper, models/ (users, refresh_tokens, auth_events)
migrations/        Alembic revisions
scripts/           prepare_models.py, create_admin.py
```

## Known limits

- The rate limiter keeps its counts in memory, so it is accurate for one server process only.
  Several workers would each count separately; a shared store such as Redis would fix that.
- Not built: multi-factor authentication and signing-key rotation.
- Anyone who can reach the server can start a sign-up, so a motivated person can still make many
  accounts with addresses they control. The per-address and per-email rate limits slow that down.
  Set `ALLOW_REGISTRATION=false` to turn sign-up off.
- Someone whose address already has an account gets no email from the sign-up form and may be
  confused. The page tells them to sign in or reset their password.
- HTTPS is the reverse proxy's job. Set `COOKIE_SECURE=true` once the API is served over it.
- Documents, ingestion jobs, Chroma collections and the Simple, Agentic and Graph RAG strategies
  are not built yet. The store opens and is health-checked but holds no data.
