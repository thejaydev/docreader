"""Answers a question from the graph: find the entities it names, follow their relationships."""

import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field

import networkx as nx

from app.constants.graph import (
    MAX_GRAPH_ENTITIES,
    MAX_GRAPH_PASSAGES,
    MAX_HOPS,
    MAX_MEANING_SEEDS,
)
from app.core.errors import (
    EmbeddingModelMissingError,
    GraphNotReadyError,
    ProjectNotFoundError,
    SearchUnavailableError,
    VectorStoreUnavailableError,
)
from app.db.models import Document, GraphEntity, GraphRelation
from app.providers.chroma import StoredChunk, VectorStoreServer
from app.providers.embeddings import Embedder
from app.repositories.protocols import UnitOfWorkFactory
from app.services.graph_extraction import squash
from app.services.retrieval import STOPWORDS, tokenize
from app.services.search import SearchHit

# Names of a few recent graphs stay embedded, so a repeat question embeds only the question.
NAME_VECTOR_BUILDS_KEPT = 8


@dataclass(frozen=True)
class GraphNode:
    name: str
    type: str
    # 0 for an entity the question names, then how many relationships away it is.
    hops: int


@dataclass(frozen=True)
class GraphEdge:
    source: str
    relation: str
    target: str
    document_name: str
    page: int
    quote: str
    hops: int


@dataclass
class GraphResult:
    seeds: list[str] = field(default_factory=list)
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    hits: list[SearchHit] = field(default_factory=list)


class GraphSearchService:
    """Walks only the project's own finished graph, a few relationships out from the question."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkFactory,
        vectors: VectorStoreServer,
        embedder: Embedder,
        *,
        min_similarity: float,
    ) -> None:
        self._unit_of_work = unit_of_work
        self._vectors = vectors
        self._embedder = embedder
        self._min_similarity = min_similarity
        self._name_vectors: OrderedDict[uuid.UUID, list[list[float]]] = OrderedDict()
        self._name_vectors_lock = threading.Lock()

    def has_graph(self, owner_id: uuid.UUID, project_id: uuid.UUID) -> bool:
        with self._unit_of_work() as uow:
            return (
                uow.projects.get(project_id, owner_id) is not None
                and uow.graphs.current_build(project_id) is not None
            )

    def search(self, *, owner_id: uuid.UUID, project_id: uuid.UUID, question: str) -> GraphResult:
        with self._unit_of_work() as uow:
            if uow.projects.get(project_id, owner_id) is None:
                raise ProjectNotFoundError(f"No project {project_id} for this user.")
            build = uow.graphs.current_build(project_id)
            if build is None:
                raise GraphNotReadyError(f"Project {project_id} has no finished graph.")
            entities = {e.id: e for e in uow.graphs.entities_of(build.id)}
            relations = uow.graphs.relations_of(build.id)
            names: dict[uuid.UUID, Document | None] = {}
            for relation in relations:
                if relation.version_id not in names:
                    version = uow.documents.get_version(relation.version_id)
                    document = uow.documents.get(version.document_id, owner_id) if version else None
                    names[relation.version_id] = document
        seeds = find_seeds(question, list(entities.values())) or self._seeds_by_meaning(
            build.id, question, sorted(entities.values(), key=lambda e: e.key)
        )
        if not seeds:
            return GraphResult()
        reach, walked = walk(relations, [seed.id for seed in seeds])
        result = GraphResult(
            seeds=[seed.name for seed in seeds],
            nodes=[
                GraphNode(entities[i].name, entities[i].type, hops) for i, hops in reach.items()
            ],
            edges=[
                GraphEdge(
                    entities[r.from_entity_id].name,
                    r.relation,
                    entities[r.to_entity_id].name,
                    document.original_name if (document := names[r.version_id]) else "",
                    r.page,
                    r.quote,
                    hops,
                )
                for r, hops in walked
            ],
        )
        result.hits = self._passages([r for r, _ in walked], names)
        return result

    def _seeds_by_meaning(
        self, build_id: uuid.UUID, question: str, entities: list[GraphEntity]
    ) -> list[GraphEntity]:
        """Used only when the question spells out no entity name: the closest names, if close."""
        try:
            names = self._vectors_of_names(build_id, entities)
            question_vector = self._embedder.embed([question])[0]
        except EmbeddingModelMissingError as error:
            raise SearchUnavailableError(type(error).__name__) from error
        return closest_entities(question_vector, entities, names, self._min_similarity)

    def _vectors_of_names(
        self, build_id: uuid.UUID, entities: list[GraphEntity]
    ) -> list[list[float]]:
        with self._name_vectors_lock:
            cached = self._name_vectors.get(build_id)
            if cached is not None:
                self._name_vectors.move_to_end(build_id)
                return cached
        vectors = self._embedder.embed([entity.name for entity in entities])
        with self._name_vectors_lock:
            self._name_vectors[build_id] = vectors
            while len(self._name_vectors) > NAME_VECTOR_BUILDS_KEPT:
                self._name_vectors.popitem(last=False)
        return vectors

    def _passages(
        self, relations: list[GraphRelation], documents: dict[uuid.UUID, Document | None]
    ) -> list[SearchHit]:
        """The original text each relationship was read from, never the graph's own wording."""
        versions = sorted({r.version_id for r in relations}, key=str)
        if not versions:
            return []
        try:
            stored = self._vectors.chunks(versions)
        except VectorStoreUnavailableError as error:
            raise SearchUnavailableError(type(error).__name__) from error
        hits: list[SearchHit] = []
        seen: set[tuple[uuid.UUID, int, str]] = set()
        for relation in relations:
            document = documents.get(relation.version_id)
            chunk = chunk_stating(stored, relation)
            if document is None or chunk is None:
                continue
            key = (chunk.version_id, chunk.page, chunk.text)
            if key in seen:
                continue
            seen.add(key)
            hits.append(
                SearchHit(document.id, document.original_name, chunk.page, chunk.text, None)
            )
            if len(hits) == MAX_GRAPH_PASSAGES:
                break
        return hits


def find_seeds(question: str, entities: list[GraphEntity]) -> list[GraphEntity]:
    """Entities whose name is in the question: every word of it, ignoring small words."""
    words = set(tokenize(question)) - STOPWORDS
    found = []
    for entity in entities:
        parts = set(entity.key.split()) - STOPWORDS
        if parts and parts <= words:
            found.append(entity)
    return sorted(found, key=lambda e: e.key)


def walk(
    relations: list[GraphRelation], seeds: list[uuid.UUID]
) -> tuple[dict[uuid.UUID, int], list[tuple[GraphRelation, int]]]:
    """Follow the relationships out from the seeds: how far each entity is, and the edges used."""
    graph = nx.MultiDiGraph()
    for relation in relations:
        graph.add_edge(relation.from_entity_id, relation.to_entity_id, key=relation.id)
    reach = reach_from(graph, seeds)
    by_id = {relation.id: relation for relation in relations}
    return reach, walked_edges(graph, reach, by_id)


def closest_entities(
    question_vector: list[float],
    entities: list[GraphEntity],
    name_vectors: list[list[float]],
    min_similarity: float,
) -> list[GraphEntity]:
    """The few entities whose names are at least min_similarity close to the question."""
    scored = [
        (sum(a * b for a, b in zip(question_vector, vector, strict=True)), entity)
        for entity, vector in zip(entities, name_vectors, strict=True)
    ]
    close = sorted(
        (item for item in scored if item[0] >= min_similarity),
        key=lambda item: (-item[0], item[1].key),
    )
    return [entity for _, entity in close[:MAX_MEANING_SEEDS]]


def reach_from(graph: nx.MultiDiGraph, seeds: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """How many relationships away each entity is, nearest first and at most MAX_HOPS out."""
    undirected = graph.to_undirected(as_view=True)
    distance: dict[uuid.UUID, int] = {}
    for seed in seeds:
        if seed not in undirected:
            distance[seed] = 0
            continue
        for node, hops in nx.single_source_shortest_path_length(
            undirected, seed, cutoff=MAX_HOPS
        ).items():
            distance[node] = min(hops, distance.get(node, hops))
    nearest = sorted(distance.items(), key=lambda item: (item[1], str(item[0])))
    return dict(nearest[:MAX_GRAPH_ENTITIES])


def walked_edges(
    graph: nx.MultiDiGraph, reach: dict[uuid.UUID, int], by_id: dict[uuid.UUID, GraphRelation]
) -> list[tuple[GraphRelation, int]]:
    """The relationships between reached entities, the ones nearest the question first."""
    walked = []
    for source, target, relation_id in graph.edges(keys=True):
        if source in reach and target in reach and min(reach[source], reach[target]) < MAX_HOPS:
            walked.append((by_id[relation_id], min(reach[source], reach[target]) + 1))
    return sorted(walked, key=lambda item: (item[1], item[0].page, str(item[0].id)))


def chunk_stating(chunks: list[StoredChunk], relation: GraphRelation) -> StoredChunk | None:
    quote = squash(relation.quote)
    return next(
        (
            c
            for c in chunks
            if c.version_id == relation.version_id
            and c.page == relation.page
            and quote in squash(c.text)
        ),
        None,
    )
