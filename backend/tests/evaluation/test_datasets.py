from app.evaluation.datasets import load_datasets
from app.providers.pdf import read_pages


def test_every_sample_question_points_at_a_real_page_that_has_text() -> None:
    (dataset,) = load_datasets().values()
    pages = read_pages(dataset.pdf_path.read_bytes(), max_pages=50)

    assert len(dataset.cases) == 26
    assert len({case.id for case in dataset.cases}) == 26
    assert sum(case.unanswerable for case in dataset.cases) == 6
    assert sum(case.smoke for case in dataset.cases) == 3
    for case in dataset.cases:
        assert bool(case.reference_pages) is not case.unanswerable, case.id
        assert all(pages[number - 1] for number in case.reference_pages), case.id
