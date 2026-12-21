"""A knowledge graph built in memory from one evaluation run's passages, never saved."""

import uuid
from dataclasses import dataclass

from app.db.models import GraphEntity, GraphRelation
from app.providers.chroma import StoredChunk
from app.providers.embeddings import Embedder
from app.providers.ollama import OllamaServer
from app.services.chunking import Chunk
from app.services.graph_extraction import extract_chunk
from app.services.graph_search import chunk_stating, closest_entities, find_seeds, walk
from app.services.search import SearchHit


class GraphEmptyError(Exception):
    """Raised when reading the passages produced no relationship to search."""


@dataclass(frozen=True)
class RunGraph:
    run_id: uuid.UUID
    title: str
    entities: dict[uuid.UUID, GraphEntity]
    relations: list[GraphRelation]
    chunks: list[StoredChunk]

    def passages_for(
        self, question: str, embedder: Embedder, *, min_similarity: float
    ) -> list[SearchHit]:
        """The original passages the question's entities lead to, as chat would find them."""
        every = sorted(self.entities.values(), key=lambda e: e.key)
        seeds = find_seeds(question, every)
        if not seeds:
            seeds = self._by_meaning(question, every, embedder, min_similarity)
        _, walked = walk(self.relations, [seed.id for seed in seeds])
        hits: list[SearchHit] = []
        seen: set[tuple[int, str]] = set()
        for relation, _ in walked:
            chunk = chunk_stating(self.chunks, relation)
            if chunk is None or (chunk.page, chunk.text) in seen:
                continue
            seen.add((chunk.page, chunk.text))
            hits.append(SearchHit(self.run_id, self.title, chunk.page, chunk.text, None))
        return hits

    def _by_meaning(
        self, question: str, entities: list[GraphEntity], embedder: Embedder, min_similarity: float
    ) -> list[GraphEntity]:
        if not entities:
            return []
        names = embedder.embed([entity.name for entity in entities])
        (vector,) = embedder.embed([question])
        return closest_entities(vector, entities, names, min_similarity)


def build_run_graph(
    *,
    run_id: uuid.UUID,
    title: str,
    chunks: list[Chunk],
    ollama: OllamaServer,
    model: str,
    context_tokens: int,
) -> RunGraph:
    """Read every passage with the model and keep the relationships that check out."""
    entities: dict[str, GraphEntity] = {}
    relations: list[GraphRelation] = []
    facts: set[tuple[str, str, str, int]] = set()
    for chunk in chunks:
        found = extract_chunk(ollama, model, chunk.text, context_tokens=context_tokens)
        for key, (name, kind) in found.entities.items():
            entities.setdefault(key, GraphEntity(id=uuid.uuid4(), key=key, name=name, type=kind))
        for relation in found.relations:
            fact = (relation.source, relation.relation.value, relation.target, chunk.page)
            if fact in facts:
                continue
            facts.add(fact)
            relations.append(
                GraphRelation(
                    id=uuid.uuid4(),
                    from_entity_id=entities[relation.source].id,
                    to_entity_id=entities[relation.target].id,
                    relation=relation.relation.value,
                    version_id=run_id,
                    page=chunk.page,
                    quote=relation.quote,
                )
            )
    if not relations:
        raise GraphEmptyError(f"No relationship was found in the passages of run {run_id}.")
    used = {r.from_entity_id for r in relations} | {r.to_entity_id for r in relations}
    return RunGraph(
        run_id=run_id,
        title=title,
        entities={e.id: e for e in entities.values() if e.id in used},
        relations=relations,
        chunks=[StoredChunk(run_id, c.page, c.text, []) for c in chunks],
    )
