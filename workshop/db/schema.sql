-- The workshop database. Applied by:  python -m db.setup   (safe to run again)
-- Vectors live in ChromaDB. Everything else lives here.

-- One row per PDF that was indexed. status shows how the indexing pipeline went.
CREATE TABLE IF NOT EXISTS documents (
    id           SERIAL PRIMARY KEY,
    name         TEXT        NOT NULL,
    status       TEXT        NOT NULL DEFAULT 'indexing' CHECK (status IN ('indexing', 'ready', 'failed')),
    chunk_count  INTEGER     NOT NULL DEFAULT 0,
    error        TEXT,                                   -- why it failed (no document text)
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    indexed_at   TIMESTAMPTZ                             -- set when the status becomes 'ready'
);

-- A conversation belongs to one document.
CREATE TABLE IF NOT EXISTS conversations (
    id           SERIAL PRIMARY KEY,
    document_id  INTEGER     NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    title        TEXT        NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per message. The user's rows only use role and content;
-- the assistant's rows also record how the answer was produced.
CREATE TABLE IF NOT EXISTS messages (
    id                 SERIAL PRIMARY KEY,
    conversation_id    INTEGER     NOT NULL REFERENCES conversations (id) ON DELETE CASCADE,
    role               TEXT        NOT NULL CHECK (role IN ('user', 'assistant')),
    content            TEXT        NOT NULL,
    searched_question  TEXT,        -- the follow-up rewritten as a standalone question
    mode               TEXT,        -- simple / hybrid / rerank
    sources            JSONB,       -- [{"page": 4, "text": "..."}, ...] the chunks the answer used
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Where the uploaded PDF is kept (relative to the workshop folder), so it can be re-indexed later.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS file_path TEXT;

CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages (conversation_id, id);
CREATE INDEX IF NOT EXISTS conversations_by_document ON conversations (document_id, id);
