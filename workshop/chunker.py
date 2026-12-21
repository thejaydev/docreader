"""Step 2: cut each page into overlapping chunks that remember their page."""

import sys

from langchain_text_splitters import RecursiveCharacterTextSplitter

from loader import read_pages

CHUNK_SIZE = 800
CHUNK_OVERLAP = 120


def split_pages(pages: list[tuple[int, str]], size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[dict]:
    """Split page by page, so a chunk never crosses a page and its citation stays exact."""
    splitter = RecursiveCharacterTextSplitter(chunk_size=size, chunk_overlap=overlap)
    return [
        {"page": number, "text": piece}
        for number, text in pages
        for piece in splitter.split_text(text)
    ]


if __name__ == "__main__":
    chunks = split_pages(read_pages(sys.argv[1]))
    print(f"{len(chunks)} chunks")
    for chunk in chunks[:3]:
        print(f"--- page {chunk['page']}, {len(chunk['text'])} characters")
        print(chunk["text"])
