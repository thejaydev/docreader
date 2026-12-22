"""STEP 9 - EVALUATE RETRIEVAL: did the retriever bring back the right pages? (no language model needed)

data/questions.json lists each question with the page(s) that hold the answer. We run the
retriever and compare the pages it returned with the correct ones.
Run it:  python -m evaluation.evaluate data/catalogue.pdf data/questions.json            (all three modes)
         python -m evaluation.evaluate data/catalogue.pdf data/questions.json hybrid     (one mode)
"""

import json
import sys

from rag.retriever import RETRIEVERS
from rag.store import DEFAULT_DOCUMENT, index_pdf


def answerable(questions_path: str) -> list[dict]:
    """The cases of a questions file that have a correct page. Unanswerable ones cannot be scored here."""
    with open(questions_path) as file:
        all_cases = json.load(file)["cases"]
    cases = []
    for case in all_cases:
        if case["reference_pages"]:
            cases.append(case)
    return cases


def evaluate(
    questions_path: str, mode: str = "simple", top_k: int = 4, document_id: str = DEFAULT_DOCUMENT
) -> dict[str, float]:
    """Score a questions file (like data/questions.json)."""
    return evaluate_cases(answerable(questions_path), mode, top_k, document_id)


def evaluate_cases(
    cases: list[dict], mode: str = "simple", top_k: int = 4, document_id: str = DEFAULT_DOCUMENT
) -> dict[str, float]:
    """Hit rate, MRR, precision and recall over cases (works for any document, written by hand or generated)."""
    if not cases:
        raise ValueError("There are no questions to score. Generate some first.")
    hits_found, reciprocal_ranks, precisions, recalls = 0, 0.0, 0.0, 0.0

    for case in cases:
        wanted = set(case["reference_pages"])  # the pages that hold the answer
        pages = []  # the pages we returned
        for hit in RETRIEVERS[mode](case["question"], top_k, document_id):
            pages.append(hit["page"])
        right = wanted & set(pages)  # the correct pages we actually found

        # Hit rate: did we find at least one correct page?
        if right:
            hits_found += 1
        # MRR: how high was the FIRST correct page? rank 1 -> 1.0, rank 2 -> 0.5, rank 4 -> 0.25, none -> 0.
        for rank, page in enumerate(pages, start=1):
            if page in wanted:
                reciprocal_ranks += 1 / rank
                break
        # Precision: of the pages we returned, how many were correct? (less noise = higher)
        if pages:  # the distance threshold can leave a question with no chunks at all
            precisions += len(right) / len(set(pages))
        # Recall: of the pages we needed, how many did we find? (nothing missed = higher)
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
