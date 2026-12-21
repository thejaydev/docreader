---
paths:
  - "**/*.tsx"
  - "**/*.jsx"
---

# Frontend: RAG Engineering Workbench

Project-specific rules for the RAG application UI.

## Architecture
- Use only the documented FastAPI contracts for data. The browser never connects directly to Ollama, ChromaDB, SQLite, or ingestion workers.
- The backend owns index, job, and run state. Poll job detail at a bounded interval while active, stop on a terminal state, and refetch affected resources. If SSE is used, handle disconnects and reconcile the final state.
- The app must work offline after setup: no CDN, analytics, runtime package, font, or model fetch, and no hidden cloud API.

## Upload and Jobs
- Show per-file state and backend-reported progress. Use an indeterminate indicator when no real total exists.
- Validate file selection client-side for usability only. The server performs the real checks.

## Chat and Citations
- Bind every answer, source ID, document version, and retrieval trace to its query ID.
- Treat streamed text as provisional until the backend returns the final status and validated citations.
- Show clearly different states for: no-RAG answer, RAG answer, insufficient evidence, and failed source validation.
- Never attribute model output to a page it didn't come from.

## Retrieval Inspector
- Distinguish ordered candidates from the context actually sent to the model.
- Show raw distance and what it means. Never show an invented "confidence percentage".

## Evaluation and Experiments
- For each metric show: name, real value, sample coverage, reference availability, skipped or failed state, dataset, and judge/config version.
- Never render a missing metric as zero.
- Compare experiments only on matched datasets with compatible judge and metrics. Flag incompatible data instead of comparing silently.

## Settings and Runs
- Warn when an embedding or chunking change requires a new index. Never mutate the identity of a past run.
- Label sample or pre-recorded results visibly as different from live results.
- Keep traceable UI state across refresh. When the local model or service is down, show an error that tells the user what to do.
