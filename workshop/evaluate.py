"""Step 6: score retrieval against questions whose correct pages are known."""

import json
import sys

from retriever import RETRIEVERS
from store import index_pdf


def evaluate(questions_path: str, mode: str = "simple", top_k: int = 4) -> dict[str, float]:
    """Hit rate, MRR, precision and recall over the questions that have an answer in the PDF."""
    cases = [case for case in json.load(open(questions_path))["cases"] if case["reference_pages"]]
    hits_found, reciprocal_ranks, precisions, recalls = 0, 0.0, 0.0, 0.0
    for case in cases:
        wanted = set(case["reference_pages"])
        pages = [hit["page"] for hit in RETRIEVERS[mode](case["question"], top_k)]
        right = wanted & set(pages)
        hits_found += bool(right)
        reciprocal_ranks += next((1 / rank for rank, page in enumerate(pages, start=1) if page in wanted), 0.0)
        precisions += len(right) / len(set(pages))
        recalls += len(right) / len(wanted)
    total = len(cases)
    return {
        "questions": total,
        "hit_rate": hits_found / total,
        "mrr": reciprocal_ranks / total,
        "precision": precisions / total,
        "recall": recalls / total,
    }


if __name__ == "__main__":
    index_pdf(sys.argv[1])
    modes = sys.argv[3:] or list(RETRIEVERS)
    print(f"{'mode':8} {'hit_rate':>8} {'mrr':>6} {'precision':>9} {'recall':>7}")
    for mode in modes:
        scores = evaluate(sys.argv[2], mode)
        print(f"{mode:8} {scores['hit_rate']:8.2f} {scores['mrr']:6.2f} {scores['precision']:9.2f} {scores['recall']:7.2f}")
