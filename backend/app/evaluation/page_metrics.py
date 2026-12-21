"""Retrieval scores by page. Plain counting: no model is involved."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class PageScores:
    precision: float
    recall: float
    f1: float
    hit: bool
    reciprocal_rank: float


def score_pages(retrieved: Sequence[int], relevant: Sequence[int]) -> PageScores:
    """Compare the retrieved passages' pages, best first, with the pages holding the answer."""
    if not relevant:
        raise ValueError("A question needs at least one relevant page to be scored.")
    ranked = list(dict.fromkeys(retrieved))
    wanted = set(relevant)
    found = [page for page in ranked if page in wanted]
    precision = len(found) / len(ranked) if ranked else 0.0
    recall = len(found) / len(wanted)
    return PageScores(
        precision=precision,
        recall=recall,
        f1=2 * precision * recall / (precision + recall) if found else 0.0,
        hit=bool(found),
        reciprocal_rank=1 / (ranked.index(found[0]) + 1) if found else 0.0,
    )
