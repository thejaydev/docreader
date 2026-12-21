"""Step 4: keep the chunk vectors in ChromaDB and find the closest ones (top-K)."""

import sys

import chromadb

from chunker import split_pages
from embedder import embed
from loader import read_pages

STORE_DIR = "chroma_db"
COLLECTION = "chunks"


def open_collection() -> chromadb.Collection:
    client = chromadb.PersistentClient(path=STORE_DIR)
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def index_pdf(path: str, size: int = 800, overlap: int = 120) -> int:
    """Replace the stored chunks with the chunks of this PDF and return how many were stored."""
    chunks = split_pages(read_pages(path), size, overlap)
    collection = open_collection()
    old_ids = collection.get()["ids"]
    if old_ids:
        collection.delete(ids=old_ids)
    collection.add(
        ids=[f"chunk-{number}" for number in range(len(chunks))],
        documents=[chunk["text"] for chunk in chunks],
        embeddings=embed([chunk["text"] for chunk in chunks]),
        metadatas=[{"page": chunk["page"]} for chunk in chunks],
    )
    return len(chunks)


def search(question: str, top_k: int = 4) -> list[dict]:
    """Return the top_k closest chunks with their page and cosine distance (smaller is closer)."""
    result = open_collection().query(query_embeddings=embed([question]), n_results=top_k)
    return [
        {"page": meta["page"], "distance": distance, "text": text}
        for text, meta, distance in zip(result["documents"][0], result["metadatas"][0], result["distances"][0])
    ]


if __name__ == "__main__":
    print(f"stored {index_pdf(sys.argv[1])} chunks")
    for hit in search(sys.argv[2]):
        print(f"page {hit['page']}  distance {hit['distance']:.3f}  {hit['text'][:70]!r}")
