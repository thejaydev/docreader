"""Step 7: three ways to find chunks. Same input, same output, so you can swap them one by one.

    simple_search   meaning only (vector search)           <- step 1
    hybrid_search   meaning + exact words, merged           <- step 2
    rerank_search   hybrid, then a model re-reads the best  <- step 3
"""

import math
import re
from collections import Counter

from sentence_transformers import CrossEncoder

from store import open_collection, search

RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
CANDIDATES = 20  # how many chunks each search hands to the next stage
RRF_K = 60  # standard constant for reciprocal rank fusion

Hit = dict  # {"page": int, "text": str}


# ---- step 1: simple RAG ---------------------------------------------------------------
def simple_search(question: str, top_k: int = 4) -> list[Hit]:
    """Vector search: the chunks whose meaning is closest to the question."""
    return search(question, top_k)


# ---- step 2: hybrid search ------------------------------------------------------------
def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def keyword_search(question: str, top_k: int) -> list[Hit]:
    """BM25: score chunks by the question's words. Rare words count more."""
    stored = open_collection().get()
    documents = [words(text) for text in stored["documents"]]
    average = sum(len(document) for document in documents) / len(documents)
    wanted = set(words(question))
    holding = {word: sum(word in document for document in documents) for word in wanted}
    scores = []
    for document in documents:
        counts = Counter(document)
        score = 0.0
        for word in wanted:
            if not counts[word]:
                continue
            rarity = math.log(1 + (len(documents) - holding[word] + 0.5) / (holding[word] + 0.5))
            length_penalty = 1.5 * (0.25 + 0.75 * len(document) / average)
            score += rarity * counts[word] * 2.5 / (counts[word] + length_penalty)
        scores.append(score)
    best = sorted(range(len(scores)), key=lambda index: scores[index], reverse=True)[:top_k]
    return [
        {"page": stored["metadatas"][index]["page"], "text": stored["documents"][index]}
        for index in best
        if scores[index] > 0
    ]


def merge_by_rank(*rankings: list[Hit]) -> list[Hit]:
    """Reciprocal rank fusion: a chunk near the top of any list wins. Scores are never mixed."""
    points: dict[str, float] = {}
    by_text: dict[str, Hit] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            points[hit["text"]] = points.get(hit["text"], 0.0) + 1 / (RRF_K + rank)
            by_text[hit["text"]] = hit
    return [by_text[text] for text in sorted(points, key=points.get, reverse=True)]


def hybrid_search(question: str, top_k: int = 4) -> list[Hit]:
    """Meaning and exact words, merged into one ranking."""
    merged = merge_by_rank(search(question, CANDIDATES), keyword_search(question, CANDIDATES))
    return merged[:top_k]


# ---- step 3: rerank -------------------------------------------------------------------
_reranker = None


def rerank_search(question: str, top_k: int = 4) -> list[Hit]:
    """Hybrid finds 20 candidates quickly; a cross-encoder reads question and chunk together."""
    global _reranker
    _reranker = _reranker or CrossEncoder(RERANK_MODEL)
    candidates = hybrid_search(question, CANDIDATES)
    scores = _reranker.predict([(question, hit["text"]) for hit in candidates])
    ranked = sorted(zip(scores, candidates), key=lambda pair: pair[0], reverse=True)
    return [hit for _, hit in ranked[:top_k]]


RETRIEVERS = {"simple": simple_search, "hybrid": hybrid_search, "rerank": rerank_search}


if __name__ == "__main__":
    import sys

    question = sys.argv[1]
    for name, retrieve in RETRIEVERS.items():
        print(f"== {name}")
        for hit in retrieve(question):
            print(f"   page {hit['page']}  {hit['text'][:70]!r}")
