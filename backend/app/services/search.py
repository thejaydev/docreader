import uuid
from dataclasses import dataclass

from app.constants.projects import Strategy
from app.core.errors import (
    EmbeddingModelMissingError,
    ProjectNotFoundError,
    RerankingError,
    SearchUnavailableError,
    VectorStoreUnavailableError,
)
from app.db.models import Document
from app.providers.chroma import VectorStoreServer
from app.providers.embeddings import Embedder
from app.providers.reranker import Reranker
from app.repositories.protocols import UnitOfWorkFactory
from app.services.retrieval import retrieve
from app.services.strategies import StrategyCatalog


@dataclass(frozen=True)
class SearchHit:
    document_id: uuid.UUID
    document_name: str
    page: int
    text: str
    # None for a whole page the agent read, which no search ranked.
    distance: float | None
    semantic_rank: int | None = None
    keyword_rank: int | None = None
    rerank_score: float | None = None


class SearchService:
    """Shows which chunks a question would retrieve. No answer is generated."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory,
        vectors: VectorStoreServer,
        embedder: Embedder,
        reranker: Reranker | None = None,
    ) -> None:
        self._reranker = reranker
        self._strategies = StrategyCatalog(has_reranker=reranker is not None)
        self._unit_of_work = unit_of_work
        self._vectors = vectors
        self._embedder = embedder

    @property
    def best_strategy(self) -> Strategy:
        """The strongest single search this server has, which the agent uses."""
        return Strategy.HYBRID_RERANK if self._reranker else Strategy.HYBRID

    def strategy_of(
        self, owner_id: uuid.UUID, project_id: uuid.UUID, requested: Strategy | None
    ) -> Strategy:
        """The requested strategy, or the project's own."""
        with self._unit_of_work() as uow:
            project = uow.projects.get(project_id, owner_id)
            if project is None:
                raise ProjectNotFoundError(f"No project {project_id} for this user.")
        return requested or Strategy(project.default_strategy)

    def documents(self, owner_id: uuid.UUID, project_id: uuid.UUID) -> list[Document]:
        """The project's documents that can be searched right now."""
        with self._unit_of_work() as uow:
            if uow.projects.get(project_id, owner_id) is None:
                raise ProjectNotFoundError(f"No project {project_id} for this user.")
            settings = uow.projects.get_settings(project_id)
            searchable = uow.documents.ready_versions(
                project_id,
                settings.chunk_size,
                settings.chunk_overlap,
                self._embedder.model_name,
            )
        return list(searchable.values())

    def search(
        self,
        *,
        owner_id: uuid.UUID,
        project_id: uuid.UUID,
        query: str,
        top_k: int | None = None,
        strategy: Strategy | None = None,
    ) -> list[SearchHit]:
        with self._unit_of_work() as uow:
            project = uow.projects.get(project_id, owner_id)
            if project is None:
                raise ProjectNotFoundError(f"No project {project_id} for this user.")
            settings = uow.projects.get_settings(project_id)
            searchable = uow.documents.ready_versions(
                project_id,
                settings.chunk_size,
                settings.chunk_overlap,
                self._embedder.model_name,
            )
        chosen = strategy or Strategy(project.default_strategy)
        self._strategies.require(chosen)
        if not searchable:
            return []
        try:
            (vector,) = self._embedder.embed([query])
            passages = retrieve(
                self._vectors,
                vector=vector,
                query=query,
                version_ids=list(searchable),
                strategy=chosen,
                top_k=top_k or settings.top_k,
                reranker=self._reranker,
            )
        except (EmbeddingModelMissingError, VectorStoreUnavailableError, RerankingError) as error:
            raise SearchUnavailableError(type(error).__name__) from error
        return [
            SearchHit(
                document_id=searchable[match.version_id].id,
                document_name=searchable[match.version_id].original_name,
                page=match.page,
                text=match.text,
                distance=match.distance,
                semantic_rank=match.semantic_rank,
                keyword_rank=match.keyword_rank,
                rerank_score=match.rerank_score,
            )
            for match in passages
        ]
