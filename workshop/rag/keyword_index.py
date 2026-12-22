"""The KEYWORD INDEX: a word -> chunks table, built once when a PDF is indexed.

Searching by words used to read and re-count every chunk on every question. A real search engine
does that work ONCE, at indexing time, and saves it in an "inverted index":

    "qureshi"     -> {chunk 41: 1}
    "responsible" -> {chunk 3: 1, chunk 41: 1, chunk 87: 2}      (word -> chunk -> how many times)

A question then only looks up its own few words, instead of scanning the whole document.
The index is a small JSON file per document in keyword_index/. It holds NO chunk text:
the text stays in ChromaDB, and we fetch only the winning chunks from there.
"""

import json
import math
import re
from collections import Counter
from pathlib import Path

INDEX_DIR = Path(__file__).resolve().parent.parent / "keyword_index"  # workshop/keyword_index (git-ignored)

# Standard BM25 numbers: K1 = how much repeated words count, B = how much a long chunk is penalised.
K1 = 1.5
B = 0.75

_cache: dict[str, tuple[int, dict]] = {}  # document id -> (file modified time, index), so we read the file once


def words(text: str) -> list[str]:
    """Lowercase text cut into words: 'Dr. Imran Qureshi' -> ['dr', 'imran', 'qureshi']."""
    return re.findall(r"\w+", text.lower())


def index_path(document_id: str) -> Path:
    """Where this document's keyword index is saved."""
    return INDEX_DIR / f"{document_id}.json"


def has_index(document_id: str) -> bool:
    """Was a keyword index built for this document?"""
    return index_path(document_id).is_file()


def build_index(document_id: str, chunk_ids: list[str], texts: list[str]) -> None:
    """Count the words of every chunk and save the table. Replaces the document's old index."""
    lengths = {}  # chunk id -> number of words in it
    postings = {}  # word -> {chunk id -> how many times the word appears in that chunk}
    for i in range(len(chunk_ids)):
        chunk_words = words(texts[i])
        lengths[chunk_ids[i]] = len(chunk_words)
        for word, count in Counter(chunk_words).items():
            if word not in postings:
                postings[word] = {}
            postings[word][chunk_ids[i]] = count

    INDEX_DIR.mkdir(exist_ok=True)
    index_path(document_id).write_text(json.dumps({"lengths": lengths, "postings": postings}))
    _cache.pop(document_id, None)


def load_index(document_id: str) -> dict:
    """Read the saved index (and remember it, until the file changes)."""
    modified = index_path(document_id).stat().st_mtime_ns
    if document_id not in _cache or _cache[document_id][0] != modified:
        _cache[document_id] = (modified, json.loads(index_path(document_id).read_text()))
    return _cache[document_id][1]


def best_chunk_ids(question: str, top_k: int, document_id: str) -> list[str]:
    """BM25: the ids of the chunks that best match the question's words, best first.

    Two ideas make BM25 better than just counting words:
      - a RARE word ("Qureshi") counts for more than a common one ("the")
      - a long chunk is not favoured just because it has more words
    """
    index = load_index(document_id)
    lengths, postings = index["lengths"], index["postings"]
    if not lengths:
        return []
    chunk_total = len(lengths)
    average_length = sum(lengths.values()) / chunk_total

    scores = {}  # chunk id -> score. A chunk with no matching word never gets an entry.
    for word in set(words(question)):
        if word not in postings:
            continue
        chunks_with_word = len(postings[word])
        # Rarity: a word found in few chunks gets a big weight.
        rarity = math.log(1 + (chunk_total - chunks_with_word + 0.5) / (chunks_with_word + 0.5))
        for chunk_id, count in postings[word].items():
            # Length penalty: compare this chunk's length with the average.
            length_penalty = K1 * ((1 - B) + B * lengths[chunk_id] / average_length)
            scores[chunk_id] = scores.get(chunk_id, 0.0) + rarity * count * (K1 + 1) / (count + length_penalty)

    ranked = sorted(scores, key=scores.get, reverse=True)
    return ranked[:top_k]
