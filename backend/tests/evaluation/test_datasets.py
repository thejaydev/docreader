from app.evaluation.datasets import load_datasets
from app.providers.pdf import read_pages


def test_every_sample_question_points_at_a_real_page_that_has_text() -> None:
    for dataset in load_datasets().values():
        pages = read_pages(dataset.pdf_path.read_bytes(), max_pages=50)
        assert len({case.id for case in dataset.cases}) == len(dataset.cases)
        for case in dataset.cases:
            assert bool(case.reference_pages) is not case.unanswerable, case.id
            assert all(pages[number - 1] for number in case.reference_pages), case.id


def test_the_field_handbook_has_26_questions_6_of_them_unanswerable() -> None:
    dataset = load_datasets()["field-handbook"]

    assert len(dataset.cases) == 26
    assert sum(case.unanswerable for case in dataset.cases) == 6
    assert sum(case.smoke for case in dataset.cases) == 3


def test_the_course_catalogue_has_questions_that_need_more_than_one_page() -> None:
    dataset = load_datasets()["course-catalogue"]

    assert len(dataset.cases) == 15
    assert sum(case.unanswerable for case in dataset.cases) == 3
    assert sum(len(case.reference_pages) > 1 for case in dataset.cases) >= 6
