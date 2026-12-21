"""Reads uploaded PDFs as untrusted input: text only, nothing embedded is ever run."""

import unicodedata
from io import BytesIO

from pypdf import PdfReader

from app.core.errors import (
    DamagedPdfError,
    EmptyFileError,
    EncryptedPdfError,
    TooManyPagesError,
    UnsupportedFileTypeError,
)

PDF_SIGNATURE = b"%PDF-"


def _open(content: bytes, max_pages: int) -> PdfReader:
    if not content:
        raise EmptyFileError()
    if not content.startswith(PDF_SIGNATURE):
        raise UnsupportedFileTypeError()
    try:
        reader = PdfReader(BytesIO(content))
        encrypted = reader.is_encrypted
        page_count = 0 if encrypted else len(reader.pages)
    except Exception as error:  # pypdf raises many unrelated types on malformed input
        raise DamagedPdfError(type(error).__name__) from error
    if encrypted:
        raise EncryptedPdfError()
    if page_count == 0:
        raise DamagedPdfError("The file has no pages.")
    if page_count > max_pages:
        raise TooManyPagesError()
    return reader


def count_pages(content: bytes, max_pages: int) -> int:
    """Check that the file is a usable PDF and say how many pages it has."""
    return len(_open(content, max_pages).pages)


def read_pages(content: bytes, max_pages: int) -> list[str]:
    """The text of each page in order; a page without text gives an empty string."""
    reader = _open(content, max_pages)
    try:
        return [_clean(page.extract_text() or "") for page in reader.pages]
    except Exception as error:
        raise DamagedPdfError(type(error).__name__) from error


def _clean(text: str) -> str:
    """Drop null bytes and lone surrogates, which cannot be stored or sent."""
    return "".join(c for c in text if c != "\x00" and unicodedata.category(c) != "Cs").strip()
