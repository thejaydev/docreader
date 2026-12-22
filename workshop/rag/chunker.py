"""STEP 2 - CHUNK: cut each page into small overlapping pieces.

Why chunk? A model and a vector search work best on small, focused pieces of text,
not on a whole 50-page PDF at once.
Run it alone:  python -m rag.chunker data/catalogue.pdf
"""

import sys

from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.loader import read_pages

CHUNK_SIZE = 800  # maximum characters in one chunk
CHUNK_OVERLAP = 120  # characters shared with the previous chunk, so a sentence cut in half is not lost


def split_pages(pages: list[tuple[int, str]], size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[dict]:
    """Split page by page, so a chunk never crosses a page and its citation stays exact."""
    # "Recursive" means: try to cut at paragraph breaks first, then lines, then spaces,
    # so chunks end at natural places instead of in the middle of a word.
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    chunks = []
    for number, text in pages:
        for piece in splitter.split_text(text):
            # Every chunk remembers which page it came from.
            chunks.append({"page": number, "text": piece})
    return chunks


if __name__ == "__main__":
    chunks = split_pages(read_pages(sys.argv[1]))
    print(f"{len(chunks)} chunks")
    for chunk in chunks[:3]:
        print(f"--- page {chunk['page']}, {len(chunk['text'])} characters")
        print(chunk["text"])
