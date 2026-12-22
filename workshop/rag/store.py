"""STEP 4 - STORE and SEARCH: keep the vectors in ChromaDB and find the closest ones.

ChromaDB is a vector database. It saves chunks with their vectors on disk (folder chroma_db/)
and answers: "which stored chunks are closest in meaning to this question?" (top-K search).
Run it alone:  python -m rag.store data/catalogue.pdf "Who runs Marine Biology?"
"""

import sys
from pathlib import Path

import chromadb

from rag import keyword_index
from rag.chunker import split_pages
from rag.config import MAX_DISTANCE
from rag.embedder import embed
from rag.loader import read_pages

# The folder where ChromaDB keeps its files: workshop/chroma_db, wherever you run the code from.
STORE_DIR = str(Path(__file__).resolve().parent.parent / "chroma_db")
COLLECTION = "chunks"  # a collection is like a table: all our chunks live in one
DEFAULT_DOCUMENT = "default"  # the document id used when you run the CLI steps without a database


def open_collection() -> chromadb.Collection:
    """Open (or create) the collection. 'cosine' tells Chroma how to measure closeness."""
    client = chromadb.PersistentClient(path=STORE_DIR)
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def index_pdf(path: str, size: int = 800, overlap: int = 120, document_id: str = DEFAULT_DOCUMENT) -> int:
    """INDEXING: load -> chunk -> embed -> store. Replaces this document's old chunks. Returns the chunk count.

    Every chunk is tagged with a document_id, so several PDFs can live in one collection
    and a search can be limited to one of them.
    """
    chunks = split_pages(read_pages(path), size, overlap)
    collection = open_collection()

    # Start clean for THIS document only (other documents keep their chunks).
    old_ids = collection.get(where={"document_id": document_id})["ids"]
    if old_ids:
        collection.delete(ids=old_ids)

    ids = [f"{document_id}-chunk-{number}" for number in range(len(chunks))]  # every chunk needs a unique id
    texts = [chunk["text"] for chunk in chunks]
    collection.add(
        ids=ids,
        documents=texts,  # the original text, returned with search results
        embeddings=embed(texts),  # the vectors used for searching
        metadatas=[{"page": chunk["page"], "document_id": document_id} for chunk in chunks],  # facts kept with each chunk
    )
    keyword_index.build_index(document_id, ids, texts)  # the word table for keyword search, built once here
    return len(chunks)


def search(question: str, top_k: int = 4, document_id: str = DEFAULT_DOCUMENT) -> list[dict]:
    """QUERYING: embed the question, then return the top_k closest chunks of ONE document (smaller distance = closer).

    Chunks farther than MAX_DISTANCE are left out, so an off-topic question can return an empty list.
    """
    result = open_collection().query(
        query_embeddings=embed([question]), n_results=top_k, where={"document_id": document_id}
    )
    # Chroma returns parallel lists (one per question we asked); we asked one question, so we take [0].
    hits = []
    for text, meta, distance in zip(result["documents"][0], result["metadatas"][0], result["distances"][0]):
        # The threshold: a chunk farther than MAX_DISTANCE is not about the question, so we drop it.
        if distance <= MAX_DISTANCE:
            hits.append({"page": meta["page"], "distance": distance, "text": text})
    return hits


if __name__ == "__main__":
    print(f"stored {index_pdf(sys.argv[1])} chunks")
    for hit in search(sys.argv[2]):
        print(f"page {hit['page']}  distance {hit['distance']:.3f}  {hit['text'][:70]!r}")
