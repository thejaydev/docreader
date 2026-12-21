import threading
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol, cast

from app.core.errors import VectorStoreUnavailableError

if TYPE_CHECKING:
    from chromadb.api.client import Client
    from chromadb.api.models.Collection import Collection
    from chromadb.api.types import Where

COLLECTION_NAME = "chunks"


@dataclass(frozen=True)
class ChunkRecord:
    version_id: uuid.UUID
    page: int
    index: int
    text: str
    embedding: list[float]

    @property
    def id(self) -> str:
        return f"{self.version_id}:{self.page}:{self.index}"


@dataclass(frozen=True)
class VectorMatch:
    version_id: uuid.UUID
    page: int
    text: str
    distance: float


@dataclass(frozen=True)
class StoredChunk:
    version_id: uuid.UUID
    page: int
    text: str
    embedding: list[float]


class VectorStoreServer(Protocol):
    """What the rest of the app needs from the vector store; swap in a fake for tests."""

    def ping(self) -> None: ...

    def upsert(self, records: list[ChunkRecord]) -> None: ...

    def query(
        self, embedding: list[float], version_ids: list[uuid.UUID], limit: int
    ) -> list[VectorMatch]: ...

    def chunks(self, version_ids: list[uuid.UUID]) -> list[StoredChunk]: ...

    def delete_versions(self, version_ids: list[uuid.UUID]) -> None: ...

    def close(self) -> None: ...


def _in_versions(version_ids: list[uuid.UUID]) -> Where:
    wanted: list[str | int | float | bool] = [str(version) for version in version_ids]
    among: dict[Literal["$in", "$nin"], list[str | int | float | bool]] = {"$in": wanted}
    return {"version_id": among}


class ChromaStore:
    """Local, embedded ChromaDB kept in a folder on disk: no server, account or API key."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._client: Client | None = None
        self._lock = threading.Lock()

    def ping(self) -> None:
        """Open the store if it is not open yet and check that it answers."""
        from chromadb.errors import ChromaError

        try:
            self._open().heartbeat()
        except ChromaError as error:
            raise VectorStoreUnavailableError("Could not open the vector store.") from error

    def upsert(self, records: list[ChunkRecord]) -> None:
        from chromadb.errors import ChromaError

        embeddings: list[Sequence[float] | Sequence[int]] = [r.embedding for r in records]
        try:
            self._collection().upsert(
                ids=[record.id for record in records],
                embeddings=embeddings,
                documents=[record.text for record in records],
                metadatas=[
                    {"version_id": str(record.version_id), "page": record.page}
                    for record in records
                ],
            )
        except ChromaError as error:
            raise VectorStoreUnavailableError("Could not save the chunks.") from error

    def query(
        self, embedding: list[float], version_ids: list[uuid.UUID], limit: int
    ) -> list[VectorMatch]:
        """The closest chunks among the given index versions only."""
        from chromadb.errors import ChromaError

        embeddings: list[Sequence[float] | Sequence[int]] = [embedding]
        try:
            result = self._collection().query(
                query_embeddings=embeddings,
                n_results=limit,
                where=_in_versions(version_ids),
                include=["documents", "metadatas", "distances"],
            )
        except ChromaError as error:
            raise VectorStoreUnavailableError("Could not search the chunks.") from error
        texts, metadatas, distances = result["documents"], result["metadatas"], result["distances"]
        if texts is None or metadatas is None or distances is None:
            raise VectorStoreUnavailableError("The vector store gave an incomplete answer.")
        return [
            VectorMatch(
                version_id=uuid.UUID(str(metadata["version_id"])),
                page=int(str(metadata["page"])),
                text=text,
                distance=float(distance),
            )
            for text, metadata, distance in zip(texts[0], metadatas[0], distances[0], strict=True)
        ]

    def chunks(self, version_ids: list[uuid.UUID]) -> list[StoredChunk]:
        """Every chunk of the given index versions, for keyword search."""
        from chromadb.errors import ChromaError

        try:
            result = self._collection().get(
                where=_in_versions(version_ids),
                include=["documents", "metadatas", "embeddings"],
            )
        except ChromaError as error:
            raise VectorStoreUnavailableError("Could not read the chunks.") from error
        texts, metadatas, embeddings = (
            result["documents"],
            result["metadatas"],
            result["embeddings"],
        )
        if texts is None or metadatas is None or embeddings is None:
            raise VectorStoreUnavailableError("The vector store gave an incomplete answer.")
        return [
            StoredChunk(
                version_id=uuid.UUID(str(metadata["version_id"])),
                page=int(str(metadata["page"])),
                text=text,
                embedding=[float(value) for value in embedding],
            )
            for text, metadata, embedding in zip(texts, metadatas, embeddings, strict=True)
        ]

    def delete_versions(self, version_ids: list[uuid.UUID]) -> None:
        from chromadb.errors import ChromaError

        if not version_ids:
            return
        try:
            self._collection().delete(where=_in_versions(version_ids))
        except ChromaError as error:
            raise VectorStoreUnavailableError("Could not remove the chunks.") from error

    def _collection(self) -> Collection:
        # Vectors are supplied by the app, so Chroma must never load a model of its own.
        return self._open().get_or_create_collection(
            COLLECTION_NAME, metadata={"hnsw:space": "cosine"}, embedding_function=None
        )

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def _open(self) -> Client:
        # Chroma fails when two threads create a client for the same folder at once.
        with self._lock:
            return self._opened()

    def _opened(self) -> Client:
        if self._client is None:
            import chromadb
            from chromadb.config import Settings

            # Telemetry off and reset disabled: the app must work offline and never wipe data.
            client_settings = Settings(anonymized_telemetry=False, allow_reset=False)
            self._client = cast(
                "Client", chromadb.PersistentClient(path=str(self._path), settings=client_settings)
            )
        return self._client
