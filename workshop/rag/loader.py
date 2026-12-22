"""STEP 1 - LOAD: read a PDF page by page and keep the page number.

Why keep the page number? Later, every answer can say "see page 4".
Run it alone:  python -m rag.loader data/catalogue.pdf
"""

import sys

from pypdf import PdfReader


def read_pages(path: str) -> list[tuple[int, str]]:
    """Return (page number, text) for every page, numbered from 1."""
    reader = PdfReader(path)
    pages = []
    for number, page in enumerate(reader.pages, start=1):
        # extract_text() can return None for a scanned (image-only) page, so we fall back to "".
        # Some PDFs leave NUL (\x00) characters in the text. PostgreSQL refuses them, so remove them here.
        pages.append((number, (page.extract_text() or "").replace("\x00", "")))
    return pages


if __name__ == "__main__":
    for number, text in read_pages(sys.argv[1]):
        print(f"page {number}: {len(text)} characters")
