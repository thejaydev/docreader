import pytest

from app.evaluation.page_metrics import score_pages


@pytest.mark.parametrize(
    ("retrieved", "relevant", "precision", "recall", "f1", "hit", "reciprocal_rank"),
    [
        ([3, 4], [3, 4], 1.0, 1.0, 1.0, True, 1.0),
        ([3, 3, 7, 9], [3, 4], 1 / 3, 0.5, 0.4, True, 1.0),
        ([7, 9, 3], [3], 1 / 3, 1.0, 0.5, True, 1 / 3),
        ([7, 9], [3], 0.0, 0.0, 0.0, False, 0.0),
        ([], [3], 0.0, 0.0, 0.0, False, 0.0),
    ],
)
def test_scores_compare_distinct_pages(
    retrieved: list[int],
    relevant: list[int],
    precision: float,
    recall: float,
    f1: float,
    hit: bool,
    reciprocal_rank: float,
) -> None:
    scores = score_pages(retrieved, relevant)

    assert scores.precision == pytest.approx(precision)
    assert scores.recall == pytest.approx(recall)
    assert scores.f1 == pytest.approx(f1)
    assert scores.hit is hit
    assert scores.reciprocal_rank == pytest.approx(reciprocal_rank)


def test_rank_counts_repeated_pages_once() -> None:
    assert score_pages([7, 7, 7, 3], [3]).reciprocal_rank == pytest.approx(0.5)


def test_a_question_without_relevant_pages_cannot_be_scored() -> None:
    with pytest.raises(ValueError, match="relevant page"):
        score_pages([1], [])
