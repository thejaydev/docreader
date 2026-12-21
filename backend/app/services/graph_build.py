"""Builds a project's knowledge graph in the background and reports how it went."""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.constants.graph import MAX_GRAPH_CHUNKS, GraphState, GraphStatus
from app.core.errors import (
    GraphBusyError,
    GraphNoSourcesError,
    OllamaUnavailableError,
    ProjectNotFoundError,
    VectorStoreUnavailableError,
)
from app.db.models import GraphBuild, GraphEntity, GraphRelation
from app.providers.chroma import StoredChunk, VectorStoreServer
from app.providers.ollama import OllamaServer
from app.repositories.protocols import AuthUnitOfWork, UnitOfWorkFactory
from app.services.cursors import decode_cursor, encode_cursor
from app.services.graph_extraction import FoundRelation, extract_chunk

logger = logging.getLogger(__name__)

# Safe messages shown to the user; exception text is never stored.
FAILURES = {
    "model_unavailable": "The model is not responding. Check that Ollama is running.",
    "vector_store_unavailable": "The indexed text could not be read. Try again.",
    "no_text": "These sources have no indexed text to read.",
    "too_large": "These sources are too large to build a graph from.",
    "no_relations": "No relationships were found in these sources.",
    "interrupted": "The build was interrupted when the server stopped. Try again.",
    "build_failed": "The build failed. Try again.",
}


class NoChunksError(Exception):
    """Raised when a project's ready sources hold no chunks."""


class TooManyChunksError(Exception):
    """Raised when reading every chunk would take more model runs than allowed."""


@dataclass(frozen=True)
class GraphStatusView:
    status: GraphStatus
    build: GraphBuild | None
    # A graph can be searched now, whatever the latest build did.
    usable: bool
    # The sources have changed since the searchable graph was built.
    out_of_date: bool


@dataclass(frozen=True)
class RelationView:
    id: uuid.UUID
    source_name: str
    source_type: str
    relation: str
    target_name: str
    target_type: str
    document_id: uuid.UUID
    document_name: str
    page: int
    quote: str


class GraphBuildService:
    """Starts builds and runs them one at a time, like the indexing worker."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory,
        vectors: VectorStoreServer,
        ollama: OllamaServer,
        *,
        model: str,
        embedding_model: str,
        context_tokens: int,
        clock: Callable[[], datetime],
    ) -> None:
        self._unit_of_work = unit_of_work
        self._vectors = vectors
        self._ollama = ollama
        self._model = model
        self._embedding_model = embedding_model
        self._context_tokens = context_tokens
        self._clock = clock

    def start_build(self, *, owner_id: uuid.UUID, project_id: uuid.UUID) -> GraphBuild:
        """Queue a build of the project's ready sources; one at a time for each project."""
        with self._unit_of_work() as uow:
            # Locked, so two requests cannot both find the project idle.
            if uow.projects.get_for_update(project_id, owner_id) is None:
                raise ProjectNotFoundError(f"No project {project_id} for this user.")
            if uow.graphs.active_build(project_id) is not None:
                raise GraphBusyError(f"Project {project_id} already has a build running.")
            version_ids = sorted(str(v) for v in self._ready_versions(uow, project_id))
            if not version_ids:
                raise GraphNoSourcesError(f"Project {project_id} has no ready sources.")
            build = GraphBuild(
                id=uuid.uuid4(),
                project_id=project_id,
                owner_id=owner_id,
                state=GraphState.QUEUED.value,
                model=self._model,
                version_ids=version_ids,
                chunk_total=0,
                chunk_done=0,
                entity_count=0,
                relation_count=0,
                dropped_type=0,
                dropped_ends=0,
                dropped_quote=0,
                unreadable=0,
                created_at=self._clock(),
            )
            uow.graphs.add_build(build)
            uow.commit()
        return build

    def status(self, *, owner_id: uuid.UUID, project_id: uuid.UUID) -> GraphStatusView:
        with self._unit_of_work() as uow:
            if uow.projects.get(project_id, owner_id) is None:
                raise ProjectNotFoundError(f"No project {project_id} for this user.")
            latest = uow.graphs.latest_build(project_id)
            current = uow.graphs.current_build(project_id)
            now_ready = sorted(str(v) for v in self._ready_versions(uow, project_id))
        return GraphStatusView(
            status=GraphStatus(latest.state) if latest else GraphStatus.NONE,
            build=latest,
            usable=current is not None,
            out_of_date=current is not None and current.version_ids != now_ready,
        )

    def relations(
        self, *, owner_id: uuid.UUID, project_id: uuid.UUID, limit: int, cursor: str | None
    ) -> tuple[list[RelationView], str | None]:
        after = decode_cursor(cursor) if cursor is not None else None
        with self._unit_of_work() as uow:
            if uow.projects.get(project_id, owner_id) is None:
                raise ProjectNotFoundError(f"No project {project_id} for this user.")
            current = uow.graphs.current_build(project_id)
            if current is None:
                return [], None
            rows = uow.graphs.relations_page(current.id, limit + 1, after)
            page = rows[:limit]
            entities = {e.id: e for e in uow.graphs.entities_of(current.id)}
            names: dict[uuid.UUID, tuple[uuid.UUID, str]] = {}
            views = []
            for row in page:
                if row.version_id not in names:
                    version = uow.documents.get_version(row.version_id)
                    document = uow.documents.get(version.document_id, owner_id) if version else None
                    names[row.version_id] = (
                        (document.id, document.original_name)
                        if document
                        else (uuid.UUID(int=0), "")
                    )
                document_id, document_name = names[row.version_id]
                source, target = entities[row.from_entity_id], entities[row.to_entity_id]
                views.append(
                    RelationView(
                        row.id,
                        source.name,
                        source.type,
                        row.relation,
                        target.name,
                        target.type,
                        document_id,
                        document_name,
                        row.page,
                        row.quote,
                    )
                )
        more = len(rows) > limit
        return views, encode_cursor(page[-1].created_at, page[-1].id) if more else None

    def run_next(self) -> bool:
        """Build the oldest queued graph; say whether there was one."""
        with self._unit_of_work() as uow:
            build = uow.graphs.claim_next(self._clock())
            uow.commit()
        if build is None:
            return False
        try:
            self._build(build)
        except OllamaUnavailableError:
            self._fail(build.id, "model_unavailable")
        except VectorStoreUnavailableError:
            self._fail(build.id, "vector_store_unavailable")
        except NoChunksError:
            self._fail(build.id, "no_text")
        except TooManyChunksError:
            self._fail(build.id, "too_large")
        except Exception as error:  # the worker boundary: one bad build must not stop the queue
            logger.error(
                "graph_build_failed",
                extra={"build_id": str(build.id), "exception_type": type(error).__name__},
            )
            self._fail(build.id, "build_failed")
        return True

    def recover(self) -> None:
        """Fail builds a previous process left running; queued ones are simply picked up again."""
        with self._unit_of_work() as uow:
            stuck = [build.id for build in uow.graphs.running()]
        for build_id in stuck:
            self._fail(build_id, "interrupted")

    def _ready_versions(self, uow: AuthUnitOfWork, project_id: uuid.UUID) -> list[uuid.UUID]:
        settings = uow.projects.get_settings(project_id)
        return list(
            uow.documents.ready_versions(
                project_id, settings.chunk_size, settings.chunk_overlap, self._embedding_model
            )
        )

    def _build(self, build: GraphBuild) -> None:
        chunks = self._chunks(build)
        if not self._set_total(build.id, len(chunks)):
            return
        entities: dict[str, tuple[str, str]] = {}
        facts: dict[tuple[str, str, str, uuid.UUID, int], str] = {}
        counts = {"dropped_type": 0, "dropped_ends": 0, "dropped_quote": 0, "unreadable": 0}
        for done, chunk in enumerate(chunks, start=1):
            found = extract_chunk(
                self._ollama, build.model, chunk.text, context_tokens=self._context_tokens
            )
            counts["dropped_type"] += found.dropped_type
            counts["dropped_ends"] += found.dropped_ends
            counts["dropped_quote"] += found.dropped_quote
            counts["unreadable"] += found.unreadable
            for key, entity in found.entities.items():
                entities.setdefault(key, entity)
            for relation in found.relations:
                facts.setdefault(_fact_key(relation, chunk), relation.quote)
            if not self._progress(build.id, done):
                return
        self._publish(build.id, entities, facts, counts)

    def _chunks(self, build: GraphBuild) -> list[StoredChunk]:
        chunks = self._vectors.chunks([uuid.UUID(v) for v in build.version_ids])
        if not chunks:
            raise NoChunksError()
        if len(chunks) > MAX_GRAPH_CHUNKS:
            raise TooManyChunksError()
        return sorted(chunks, key=lambda c: (str(c.version_id), c.page, c.text))

    def _set_total(self, build_id: uuid.UUID, total: int) -> bool:
        with self._unit_of_work() as uow:
            build = uow.graphs.get_build(build_id)
            if build is None:
                return False
            build.chunk_total = total
            uow.commit()
        return True

    def _progress(self, build_id: uuid.UUID, done: int) -> bool:
        """False when the build is gone, for example because its project was deleted."""
        with self._unit_of_work() as uow:
            build = uow.graphs.get_build(build_id)
            if build is None:
                return False
            build.chunk_done = done
            uow.commit()
        return True

    def _publish(
        self,
        build_id: uuid.UUID,
        entities: dict[str, tuple[str, str]],
        facts: dict[tuple[str, str, str, uuid.UUID, int], str],
        counts: dict[str, int],
    ) -> None:
        """Save everything at once, so a half-finished graph can never be searched."""
        with self._unit_of_work() as uow:
            build = uow.graphs.get_build(build_id)
            if build is None:
                return
            for name, value in counts.items():
                setattr(build, name, value)
            # A document deleted during the build takes its facts with it.
            kept = {
                key: quote
                for key, quote in facts.items()
                if uow.documents.get_version(key[3]) is not None
            }
            if not kept:
                self._mark_failed(build, "no_relations", self._clock())
                uow.commit()
                return
            used = {key[0] for key in kept} | {key[2] for key in kept}
            ids = {key: uuid.uuid4() for key in sorted(used)}
            now = self._clock()
            uow.graphs.add_entities(
                [
                    GraphEntity(id=ids[key], build_id=build.id, key=key, name=name, type=kind)
                    for key, (name, kind) in sorted(entities.items())
                    if key in ids
                ]
            )
            # Newest first is how lists are read, so earlier facts get the later timestamps.
            ordered = sorted(kept.items(), key=lambda item: (str(item[0][3]), item[0][4], item[0]))
            uow.graphs.add_relations(
                [
                    GraphRelation(
                        id=uuid.uuid4(),
                        build_id=build.id,
                        from_entity_id=ids[key[0]],
                        relation=key[1],
                        to_entity_id=ids[key[2]],
                        version_id=key[3],
                        page=key[4],
                        quote=quote,
                        created_at=now - timedelta(microseconds=position),
                    )
                    for position, (key, quote) in enumerate(ordered)
                ]
            )
            build.state = GraphState.READY.value
            build.entity_count = len(ids)
            build.relation_count = len(kept)
            build.finished_at = now
            uow.graphs.delete_builds_except(build.project_id, build.id)
            uow.commit()

    def _fail(self, build_id: uuid.UUID, code: str) -> None:
        with self._unit_of_work() as uow:
            build = uow.graphs.get_build(build_id)
            if build is None:
                return
            self._mark_failed(build, code, self._clock())
            uow.commit()

    @staticmethod
    def _mark_failed(build: GraphBuild, code: str, now: datetime) -> None:
        build.state = GraphState.FAILED.value
        build.error_code = code
        build.error_message = FAILURES[code]
        build.finished_at = now


def _fact_key(relation: FoundRelation, chunk: StoredChunk) -> tuple[str, str, str, uuid.UUID, int]:
    return (relation.source, relation.relation.value, relation.target, chunk.version_id, chunk.page)
