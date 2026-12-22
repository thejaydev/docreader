"""STEP 5 - RETRIEVE: three ways to find the best chunks. This is the file students change.

All three functions take (question, top_k) and return a list of {"page", "text"}.
Because the input and output are the same, you can swap one for another without touching
the rest of the pipeline:

    simple_search   meaning only (vector search)               <- version 1
    hybrid_search   meaning + exact words, merged              <- version 2
    rerank_search   hybrid, then a model re-reads the best     <- version 3

Run it alone to compare all three:  python -m rag.retriever "Who is responsible for Coastal Ecology?"
"""

from sentence_transformers import CrossEncoder

from rag import keyword_index
from rag.store import DEFAULT_DOCUMENT, open_collection, search

RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"  # reads a question and a chunk TOGETHER
CANDIDATES = 20  # how many chunks each search hands to the next stage
RRF_K = 60  # a standard constant for reciprocal rank fusion (see merge_by_rank)

Hit = dict  # {"page": int, "text": str}


# =====================================================================================
# VERSION 1 - SIMPLE RAG: vector search only
# =====================================================================================
def simple_search(question: str, top_k: int = 4, document_id: str = DEFAULT_DOCUMENT) -> list[Hit]:
    """Find the chunks whose MEANING is closest to the question (ChromaDB does the work)."""
    return search(question, top_k, document_id)
    # Good at: different words, same meaning ("who runs" ~ "is responsible for").
    # Weak at: exact names, codes and numbers, because meaning can blur them.


# =====================================================================================
# VERSION 2 - HYBRID SEARCH: vector search + keyword search, merged
# =====================================================================================
def build_missing_index(document_id: str) -> None:
    """A document indexed before keyword indexes existed: build its index from the chunks in ChromaDB."""
    stored = open_collection().get(where={"document_id": document_id})
    keyword_index.build_index(document_id, stored["ids"], stored["documents"])


def keyword_search(question: str, top_k: int, document_id: str = DEFAULT_DOCUMENT) -> list[Hit]:
    """BM25 keyword search: look the question's words up in the saved index (see rag/keyword_index.py).

    The index says WHICH chunks match; ChromaDB then gives us the text of only those few chunks.
    """
    if not keyword_index.has_index(document_id):
        build_missing_index(document_id)
    chunk_ids = keyword_index.best_chunk_ids(question, top_k, document_id)
    if not chunk_ids:
        return []

    stored = open_collection().get(ids=chunk_ids, include=["documents", "metadatas"])
    found = {}  # chunk id -> hit. Chroma may return the chunks in any order, so we keep the BM25 order below.
    for i in range(len(stored["ids"])):
        found[stored["ids"][i]] = {"page": stored["metadatas"][i]["page"], "text": stored["documents"][i]}
    hits = []
    for chunk_id in chunk_ids:
        if chunk_id in found:
            hits.append(found[chunk_id])
    return hits


def merge_by_rank(*rankings: list[Hit]) -> list[Hit]:
    """Reciprocal Rank Fusion: merge several ranked lists into one.

    We cannot add a vector distance to a BM25 score - they are on different scales.
    So we ignore the scores and use only the POSITION: a chunk near the top of any list earns
    1 / (60 + position) points; points from all lists are added up.
    """
    points = {}  # chunk text -> points so far
    by_text = {}  # chunk text -> the hit itself
    for ranking in rankings:
        for position, hit in enumerate(ranking, start=1):
            text = hit["text"]
            if text not in points:
                points[text] = 0.0
            points[text] += 1 / (RRF_K + position)
            by_text[text] = hit

    best_first = sorted(points, key=points.get, reverse=True)  # texts, most points first
    merged = []
    for text in best_first:
        merged.append(by_text[text])
    return merged


def hybrid_search(question: str, top_k: int = 4, document_id: str = DEFAULT_DOCUMENT) -> list[Hit]:
    """Run BOTH searches, then merge. A chunk found by both rises to the top."""
    by_meaning = search(question, CANDIDATES, document_id)
    by_words = keyword_search(question, CANDIDATES, document_id)
    return merge_by_rank(by_meaning, by_words)[:top_k]


# =====================================================================================
# VERSION 3 - RERANK: hybrid finds candidates fast, a second model re-reads them carefully
# =====================================================================================
_reranker = None  # loaded the first time it is needed


def rerank_search(question: str, top_k: int = 4, document_id: str = DEFAULT_DOCUMENT) -> list[Hit]:
    """Fast search for 20 candidates, then a cross-encoder scores each (question, chunk) pair.

    Vector search compares two separate vectors. A cross-encoder reads the question and the
    chunk TOGETHER, so it judges relevance much more carefully - but it is slower, so we only
    use it on the 20 candidates, not on the whole document.
    """
    global _reranker
    if _reranker is None:
        _reranker = CrossEncoder(RERANK_MODEL)

    candidates = hybrid_search(question, CANDIDATES, document_id)
    if not candidates:  # the distance threshold can leave nothing to re-read
        return []

    pairs = []  # the model reads each (question, chunk) pair together
    for hit in candidates:
        pairs.append((question, hit["text"]))
    scores = _reranker.predict(pairs)  # one score per chunk

    scored = []  # (score, position of the chunk in candidates)
    for position in range(len(candidates)):
        scored.append((float(scores[position]), position))
    scored.sort(reverse=True)  # highest score first

    best = []
    for score, position in scored[:top_k]:
        best.append(candidates[position])
    return best


# The other files pick a retriever by name: RETRIEVERS["hybrid"](question, top_k, document_id)
RETRIEVERS = {"simple": simple_search, "hybrid": hybrid_search, "rerank": rerank_search}


if __name__ == "__main__":
    import sys

    question = sys.argv[1]
    for name, retrieve in RETRIEVERS.items():
        print(f"== {name}")
        for hit in retrieve(question):
            print(f"   page {hit['page']}  {hit['text'][:70]!r}")
