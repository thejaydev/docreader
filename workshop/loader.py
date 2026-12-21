"""Step 1: read a PDF page by page and keep the page number."""

import sys

from pypdf import PdfReader


def read_pages(path: str) -> list[tuple[int, str]]:
    """Return (page number, text) for every page, numbered from 1."""
    reader = PdfReader(path)
    return [(number, page.extract_text() or "") for number, page in enumerate(reader.pages, start=1)]


if __name__ == "__main__":
    for number, text in read_pages(sys.argv[1]):
        print(f"page {number}: {len(text)} characters")
