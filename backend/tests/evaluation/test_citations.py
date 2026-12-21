import pytest

from app.evaluation.citations import check_citations


@pytest.mark.parametrize(
    ("answer", "cited_pages", "valid"),
    [
        ("Fifty metres apart [2].", [3], True),
        ("Both say so [1][2], again [2].", [5, 3], True),
        ("Listed together [2, 1].", [3, 5], True),
        ("It says so [7].", [], False),
        ("One real, one not [1] [9].", [5], False),
        ("No citation at all.", [], True),
        ("A year [2024] is not a source.", [], False),
        ("", [], True),
    ],
)
def test_numbers_are_matched_to_the_pages_of_the_sources(
    answer: str, cited_pages: list[int], valid: bool
) -> None:
    check = check_citations(answer, [5, 3])

    assert check.cited_pages == cited_pages
    assert check.all_valid is valid
