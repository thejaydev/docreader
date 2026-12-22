"""Every database question the app asks, as small functions. Plain SQL, always with %s placeholders
(never build SQL by gluing user text into a string: that is how SQL injection happens)."""

from psycopg.types.json import Jsonb

from db.connection import connect


def clean_text(text: str | None) -> str | None:
    """PostgreSQL cannot store the NUL character (\\x00) in text or JSON. PDFs and models can produce it."""
    return text.replace("\x00", "") if text is not None else None


# ---- documents: one row per indexing run --------------------------------------------------
def create_document(name: str) -> int:
    """Record that indexing started. Returns the new document id."""
    with connect() as connection:
        row = connection.execute("INSERT INTO documents (name) VALUES (%s) RETURNING id", (name,)).fetchone()
    return row["id"]


def set_file_path(document_id: int, file_path: str) -> None:
    """Remember where the uploaded PDF was saved."""
    with connect() as connection:
        connection.execute("UPDATE documents SET file_path = %s WHERE id = %s", (file_path, document_id))


def mark_ready(document_id: int, chunk_count: int) -> None:
    with connect() as connection:
        connection.execute(
            "UPDATE documents SET status = 'ready', chunk_count = %s, indexed_at = now() WHERE id = %s",
            (chunk_count, document_id),
        )


def mark_failed(document_id: int, error: str) -> None:
    with connect() as connection:
        connection.execute("UPDATE documents SET status = 'failed', error = %s WHERE id = %s", (error, document_id))


def list_ready_documents() -> list[dict]:
    """The documents you can chat with, newest first."""
    with connect() as connection:
        return connection.execute(
            "SELECT id, name, chunk_count, indexed_at, file_path FROM documents WHERE status = 'ready' ORDER BY id DESC"
        ).fetchall()


# ---- conversations and messages -----------------------------------------------------------
def create_conversation(document_id: int, title: str) -> int:
    with connect() as connection:
        row = connection.execute(
            "INSERT INTO conversations (document_id, title) VALUES (%s, %s) RETURNING id", (document_id, title)
        ).fetchone()
    return row["id"]


def list_conversations(document_id: int) -> list[dict]:
    with connect() as connection:
        return connection.execute(
            "SELECT id, title, created_at FROM conversations WHERE document_id = %s ORDER BY id DESC", (document_id,)
        ).fetchall()


def add_message(
    conversation_id: int,
    role: str,
    content: str,
    searched_question: str | None = None,
    mode: str | None = None,
    sources: list[dict] | None = None,
) -> None:
    """Save one message. Only assistant messages carry searched_question, mode and sources."""
    with connect() as connection:
        connection.execute(
            "INSERT INTO messages (conversation_id, role, content, searched_question, mode, sources) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (
                conversation_id,
                role,
                clean_text(content),
                clean_text(searched_question),
                mode,
                Jsonb([{**source, "text": clean_text(source["text"])} for source in sources]) if sources is not None else None,
            ),
        )


def get_messages(conversation_id: int) -> list[dict]:
    """The whole conversation, oldest first."""
    with connect() as connection:
        return connection.execute(
            "SELECT role, content, searched_question, mode, sources FROM messages "
            "WHERE conversation_id = %s ORDER BY id",
            (conversation_id,),
        ).fetchall()
