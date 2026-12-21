"""How passages are chosen for a question: by meaning, or by meaning and keywords together."""

import math
import unicodedata
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from app.constants.projects import Strategy
from app.core.errors import RerankingError, StrategyUnavailableError
from app.providers.chroma import StoredChunk, VectorStoreServer
from app.providers.reranker import Reranker

# Each search hands this many to the merge, so a passage only one of them likes can still win.
CANDIDATES = 20
# The usual constant of reciprocal rank fusion: it keeps first place from swamping the rest.
FUSION_OFFSET = 60
BM25_K1 = 1.5
BM25_B = 0.75
# Without this, "what is the ..." would count as a keyword match with almost any passage.
STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "but",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "i",
        "in",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "our",
        "s",
        "so",
        "t",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "to",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "you",
        "your",
    ]
)


@dataclass(frozen=True)
class Retrieved:
    version_id: uuid.UUID
    page: int
    text: str
    distance: float
    # Its place in each search, from 1; None if that search did not find it.
    semantic_rank: int | None
    keyword_rank: int | None
    rerank_score: float | None = None


Key = tuple[uuid.UUID, int, str]


def tokenize(text: str) -> list[str]:
    """Lower-cased words; combining marks stay inside their word, as Indic scripts need."""
    spaced = "".join(
        character if unicodedata.category(character)[0] in "LMN" else " "
        for character in text.casefold()
    )
    return spaced.split()


def retrieve(
    vectors: VectorStoreServer,
    *,
    vector: list[float],
    query: str,
    version_ids: list[uuid.UUID],
    strategy: Strategy,
    top_k: int,
    reranker: Reranker | None = None,
) -> list[Retrieved]:
    """The passages for a question, best first."""
    if strategy not in (Strategy.SIMPLE, Strategy.HYBRID, Strategy.HYBRID_RERANK):
        raise StrategyUnavailableError(f"Strategy {strategy} is not a single search.")
    rerank = strategy == Strategy.HYBRID_RERANK
    if rerank and reranker is None:
        raise StrategyUnavailableError("No reranking model is loaded.")
    hybrid = rerank or strategy == Strategy.HYBRID
    matches = vectors.query(vector, version_ids, max(top_k, CANDIDATES) if hybrid else top_k)
    semantic = [
        Retrieved(m.version_id, m.page, m.text, m.distance, rank, None)
        for rank, m in enumerate(matches, start=1)
    ]
    if not hybrid:
        return semantic
    keyword = _keyword_search(vectors.chunks(version_ids), query, vector)
    merged = _fuse(semantic, keyword)
    if not rerank or reranker is None:
        return merged[:top_k]
    return _rerank(reranker, query, merged[:CANDIDATES])[:top_k]


def _rerank(reranker: Reranker, query: str, passages: list[Retrieved]) -> list[Retrieved]:
    """Best first by the reranker's score; equal scores keep the order they came in."""
    if not passages:
        return []
    scores = reranker.score(query, [passage.text for passage in passages])
    if len(scores) != len(passages) or not all(math.isfinite(score) for score in scores):
        raise RerankingError(f"{reranker.model_name} returned unusable scores.")
    scored = [replace(p, rerank_score=score) for p, score in zip(passages, scores, strict=True)]
    return sorted(scored, key=lambda passage: passage.rerank_score or 0.0, reverse=True)


def too_far(distances: Sequence[float], max_distance: float | None) -> bool:
    """True when even the closest passage is beyond the cut-off; no cut-off means never."""
    return max_distance is not None and bool(distances) and min(distances) > max_distance


class Scored(Protocol):
    @property
    def distance(self) -> float | None: ...

    @property
    def keyword_rank(self) -> int | None: ...

    @property
    def rerank_score(self) -> float | None: ...


def nothing_relevant(
    passages: Sequence[Scored],
    max_distance: float | None,
    min_rerank_score: float | None = None,
) -> bool:
    """Whether the passages are too weak to be worth asking the model about.

    Reranked passages with a score cut-off are judged by that alone. Otherwise: too far by
    meaning, and no passage shares a keyword with the question either.
    """
    scores = [p.rerank_score for p in passages if p.rerank_score is not None]
    if min_rerank_score is not None and scores:
        return max(scores) < min_rerank_score
    if any(passage.keyword_rank is not None for passage in passages):
        return False
    distances = [p.distance for p in passages if p.distance is not None]
    return too_far(distances, max_distance)


def _keyword_search(chunks: list[StoredChunk], query: str, vector: list[float]) -> list[Retrieved]:
    scores = _bm25(set(tokenize(query)) - STOPWORDS, [tokenize(chunk.text) for chunk in chunks])
    found = sorted(
        ((score, chunk) for score, chunk in zip(scores, chunks, strict=True) if score > 0),
        key=lambda item: (-item[0], str(item[1].version_id), item[1].page, item[1].text),
    )
    return [
        Retrieved(c.version_id, c.page, c.text, _cosine_distance(vector, c.embedding), None, rank)
        for rank, (_, c) in enumerate(found[:CANDIDATES], start=1)
    ]


def _bm25(terms: set[str], documents: list[list[str]]) -> list[float]:
    """Okapi BM25: rare words count for more, and long passages are not favoured for length."""
    if not documents:
        return []
    average = sum(len(document) for document in documents) / len(documents) or 1.0
    holding = {term: sum(term in document for document in documents) for term in terms}
    weight = {
        term: math.log(1 + (len(documents) - n + 0.5) / (n + 0.5)) for term, n in holding.items()
    }
    scores = []
    for document in documents:
        counts = Counter(document)
        length = BM25_K1 * (1 - BM25_B + BM25_B * len(document) / average)
        scores.append(
            sum(
                weight[term] * counts[term] * (BM25_K1 + 1) / (counts[term] + length)
                for term in sorted(terms)
                if counts[term]
            )
        )
    return scores


def _fuse(semantic: list[Retrieved], keyword: list[Retrieved]) -> list[Retrieved]:
    """Reciprocal rank fusion: merged by place, so the two kinds of score are never added."""
    merged: dict[Key, Retrieved] = {(p.version_id, p.page, p.text): p for p in semantic}
    for passage in keyword:
        key = (passage.version_id, passage.page, passage.text)
        first = merged.get(key)
        merged[key] = (
            passage
            if first is None
            else Retrieved(*key, first.distance, first.semantic_rank, passage.keyword_rank)
        )

    def order(passage: Retrieved) -> tuple[float, int, int, str]:
        ranks = (passage.semantic_rank, passage.keyword_rank)
        score = sum(1 / (FUSION_OFFSET + rank) for rank in ranks if rank is not None)
        missing = 2 * CANDIDATES
        return (-score, passage.semantic_rank or missing, passage.page, passage.text)

    return sorted(merged.values(), key=order)


def _cosine_distance(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    lengths = math.hypot(*left) * math.hypot(*right)
    return 1 - dot / lengths if lengths else 1.0
