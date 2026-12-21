"""Which sources an answer's [n] markers point at."""

import re
from collections.abc import Sequence
from dataclasses import dataclass

_MARKERS = re.compile(r"\[\s*(\d+(?:\s*,\s*\d+)*)\s*\]")


@dataclass(frozen=True)
class CitationCheck:
    cited_pages: list[int]
    all_valid: bool


def check_citations(answer: str, source_pages: Sequence[int]) -> CitationCheck:
    """`source_pages` holds the page of source [1], then [2], and so on."""
    numbers = [int(n) for group in _MARKERS.findall(answer) for n in group.split(",")]
    pages = [source_pages[n - 1] for n in numbers if 1 <= n <= len(source_pages)]
    return CitationCheck(
        cited_pages=list(dict.fromkeys(pages)),
        all_valid=len(pages) == len(numbers),
    )
