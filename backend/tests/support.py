import hashlib
import math
import re
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any, NoReturn

from app.core.errors import (
    DatabaseUnavailableError,
    EmbeddingModelMissingError,
    OllamaUnavailableError,
    VectorStoreUnavailableError,
)
from app.providers.chroma import ChunkRecord, StoredChunk, VectorMatch
from app.providers.ollama import PromptMessage
from app.services.prompts import TITLE_PROMPT

VALID_ENV = {
    "APP_ENV": "local",
    "APP_HOST": "127.0.0.1",
    "APP_PORT": "8000",
    "LOG_LEVEL": "INFO",
    "MAX_REQUEST_BYTES": "1048576",
    "OLLAMA_BASE_URL": "http://127.0.0.1:11434",
    "OLLAMA_TIMEOUT_SECONDS": "90",
    "ANSWER_MODEL": "llama3.2:3b",
    "JUDGE_MODEL": "qwen2.5:7b",
    "EMBEDDING_MODEL": "sentence-transformers/all-MiniLM-L6-v2",
    "EMBEDDING_CACHE_DIR": "./models/embeddings",
    "EMBEDDING_DEVICE": "cpu",
    "DATA_DIR": "./data",
    "CHROMA_DIR": "./data/chroma",
    "JWT_SECRET": "k7Vq2mXr9TzB4nLw8YcHd3FjA6sPe1UgZo5Rt0QiNx",
    "ACCESS_TOKEN_MINUTES": "15",
    "REFRESH_TOKEN_DAYS": "7",
    "SESSION_MAX_DAYS": "30",
    "REFRESH_REUSE_GRACE_SECONDS": "10",
    "LOGIN_MAX_FAILURES": "5",
    "LOCKOUT_MINUTES": "15",
    "COOKIE_SECURE": "false",
    "CORS_ALLOWED_ORIGINS": "http://localhost:5173",
    "LOGIN_RATE_LIMIT_PER_MINUTE": "5",
    "REFRESH_RATE_LIMIT_PER_MINUTE": "30",
    "TRUST_PROXY_HEADERS": "false",
    "DATABASE_URL": "postgresql+psycopg://docreader:Vn5gu-2026@127.0.0.1:5432/docreader",
}


class FakeOllama:
    """Stands in for the Ollama server; installed=None simulates it being unreachable."""

    def __init__(self, installed: list[str] | None = None, tokens: list[str] | None = None) -> None:
        self.installed = installed
        self.tokens = tokens or ["An answer."]
        self.fail_after: int | None = None
        self.title: str | None = None
        self.title_calls: list[list[PromptMessage]] = []
        self.calls: list[dict[str, Any]] = []
        self.closed = False
        # For the agent: tool choices and verdicts as raw replies, and drafts in order.
        self.choices: list[str] = []
        self.verdicts: list[str] = []
        self.drafts: list[str] = []
        self.json_calls: list[list[PromptMessage]] = []
        # For the graph: a reply for each passage holding the given phrase; others find nothing.
        self.extractions: dict[str, str] = {}
        self.extraction_models: list[str] = []
        self.extraction_down = False

    def chat_json(
        self,
        model: str,
        messages: list[PromptMessage],
        *,
        schema: dict[str, Any],
        context_tokens: int,
    ) -> str:
        self.json_calls.append(messages)
        if "entities" in schema["properties"]:
            self.extraction_models.append(model)
            if self.extraction_down:
                raise OllamaUnavailableError("Ollama stopped answering.")
            passage = messages[-1]["content"]
            return next(
                (reply for phrase, reply in self.extractions.items() if phrase in passage),
                '{"entities": [], "relations": []}',
            )
        replies = self.verdicts if "supported" in schema["properties"] else self.choices
        if not replies:
            raise OllamaUnavailableError("Ollama stopped answering.")
        return replies.pop(0)

    def list_installed_models(self) -> list[str]:
        if self.installed is None:
            raise OllamaUnavailableError("Ollama is not reachable.")
        return self.installed

    def chat_stream(
        self,
        model: str,
        messages: list[PromptMessage],
        *,
        temperature: float,
        context_tokens: int,
    ) -> Iterator[str]:
        if messages[0]["content"] == TITLE_PROMPT:
            self.title_calls.append(messages)
            if self.title is None:
                raise OllamaUnavailableError("No title this time.")
            yield self.title
            return
        self.calls.append({"model": model, "messages": messages, "temperature": temperature})
        if self.drafts:
            yield self.drafts.pop(0)
            return
        for index, token in enumerate(self.tokens):
            if index == self.fail_after:
                raise OllamaUnavailableError("Ollama stopped answering.")
            yield token

    def close(self) -> None:
        self.closed = True


HEAD_REVISION = "0001"


class FakeDatabase:
    """Stands in for Postgres; reachable=False simulates it being down."""

    def __init__(self, reachable: bool = True, current: str | None = HEAD_REVISION) -> None:
        self.reachable = reachable
        self.current = current
        self.closed = False

    def ping(self) -> None:
        if not self.reachable:
            raise DatabaseUnavailableError("Could not reach the database.")

    def current_revision(self) -> str | None:
        return self.current

    def head_revision(self) -> str:
        return HEAD_REVISION

    def unit_of_work(self) -> NoReturn:
        raise DatabaseUnavailableError("No auth store is configured for this test.")

    def close(self) -> None:
        self.closed = True


class FakeVectorStore:
    """Stands in for Chroma; reachable=False simulates the store failing to open."""

    def __init__(self, reachable: bool = True) -> None:
        self.reachable = reachable
        self.closed = False
        self.records: dict[str, ChunkRecord] = {}
        self.fail_after_upsert = False

    def upsert(self, records: list[ChunkRecord]) -> None:
        self.records.update({record.id: record for record in records})
        if self.fail_after_upsert:
            raise VectorStoreUnavailableError("Could not save the chunks.")

    def query(
        self, embedding: list[float], version_ids: list[uuid.UUID], limit: int
    ) -> list[VectorMatch]:
        matches = [
            VectorMatch(
                version_id=record.version_id,
                page=record.page,
                text=record.text,
                distance=1 - sum(a * b for a, b in zip(embedding, record.embedding, strict=True)),
            )
            for record in self.records.values()
            if record.version_id in version_ids
        ]
        return sorted(matches, key=lambda match: match.distance)[:limit]

    def chunks(self, version_ids: list[uuid.UUID]) -> list[StoredChunk]:
        return [
            StoredChunk(record.version_id, record.page, record.text, record.embedding)
            for record in self.records.values()
            if record.version_id in version_ids
        ]

    def delete_versions(self, version_ids: list[uuid.UUID]) -> None:
        self.records = {
            key: record
            for key, record in self.records.items()
            if record.version_id not in version_ids
        }

    def ping(self) -> None:
        if not self.reachable:
            raise VectorStoreUnavailableError("Could not open the vector store.")

    def close(self) -> None:
        self.closed = True


def make_embedding_cache(cache_dir: Path, model_name: str) -> None:
    """Create the folder layout Hugging Face leaves behind after downloading a model."""
    snapshot = cache_dir / f"models--{model_name.replace('/', '--')}" / "snapshots" / "c9745ed1d9f2"
    snapshot.mkdir(parents=True)
    for name in ("config.json", "modules.json", "model.safetensors"):
        (snapshot / name).write_bytes(b"{}")


class FakeEmbedder:
    """Deterministic word-count vectors, so texts sharing words are close together."""

    model_name = "sentence-transformers/all-MiniLM-L6-v2"
    size = 64

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.size
        for word in re.findall(r"\w+", text.lower()):
            vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % self.size] += 1
        length = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / length for value in vector]


class BrokenEmbedder:
    """An embedding model that is not installed."""

    model_name = "sentence-transformers/all-MiniLM-L6-v2"

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise EmbeddingModelMissingError(f"{self.model_name} is not downloaded.")


class FakeReranker:
    """Scores a passage by the first of `prefers` it contains; earlier in the list is better."""

    model_name = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    def __init__(self, prefers: tuple[str, ...] = (), scores: list[float] | None = None) -> None:
        self.prefers = prefers
        self.scores = scores
        self.calls: list[tuple[str, list[str]]] = []

    def score(self, query: str, passages: list[str]) -> list[float]:
        self.calls.append((query, passages))
        if self.scores is not None:
            return self.scores
        return [self._one(passage) for passage in passages]

    def _one(self, passage: str) -> float:
        for place, words in enumerate(self.prefers):
            if words in passage:
                return 0.9 - place / 10
        return 0.1
