import uuid
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from tests.api.helpers import API
from tests.pdfs import make_encrypted_pdf, make_pdf

EVALUATION = f"{API}/evaluation"
DATASETS = f"{EVALUATION}/datasets"
PAGES = [
    "The tide gauge at Dumas is read every morning at seven.",
    "",
    "Sample bags are labelled with the site, date and team number.",
]
QUESTION = {
    "question": "When is the tide gauge read?",
    "reference": "The tide gauge at Dumas is read every morning at seven.",
    "reference_pages": [1],
}


def upload(
    client: TestClient, content: bytes | None = None, name: str = "tide notes.pdf", **form: str
) -> Any:
    body = make_pdf(PAGES) if content is None else content
    return client.post(DATASETS, files={"file": (name, body, "application/pdf")}, data=form)


def new_set(admin: TestClient) -> str:
    response = upload(admin)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def ready_set(admin: TestClient) -> str:
    set_id = new_set(admin)
    assert admin.post(f"{DATASETS}/{set_id}/cases", json=QUESTION).status_code == 201
    assert admin.post(f"{DATASETS}/{set_id}/approve").status_code == 200
    return set_id


def run_settings(set_id: str) -> dict[str, object]:
    return {"dataset_id": set_id, "chunk_size": 800, "chunk_overlap": 120, "top_k": 4}


def test_an_uploaded_pdf_becomes_an_empty_draft_set(
    admin: TestClient, ready_settings: Settings
) -> None:
    body = upload(admin).json()

    assert (body["title"], body["approved"], body["builtin"]) == ("tide notes", False, False)
    assert (body["question_count"], body["page_count"], body["cases"]) == (0, 3, [])
    stored = list((ready_settings.data_dir / "evaluation").iterdir())
    assert [path.name for path in stored] == [f"{body['id']}.pdf"]
    listed = admin.get(DATASETS).json()["items"]
    assert {item["id"] for item in listed} == {body["id"], "field-handbook", "course-catalogue"}


def test_a_given_title_is_used_and_the_file_name_never_becomes_a_path(
    admin: TestClient, ready_settings: Settings
) -> None:
    body = upload(admin, name="../../escape.pdf", title="Week two").json()

    assert body["title"] == "Week two"
    assert not (ready_settings.data_dir.parent / "escape.pdf").exists()


@pytest.mark.parametrize(
    ("content", "status", "code"),
    [
        (b"", 422, "empty_file"),
        (b"just some text", 415, "unsupported_file_type"),
        (b"%PDF-1.7 broken", 422, "damaged_pdf"),
        (make_encrypted_pdf(), 422, "encrypted_pdf"),
        (make_pdf(["", ""]), 422, "no_text"),
    ],
)
def test_an_unusable_file_is_refused_and_not_kept(
    admin: TestClient, ready_settings: Settings, content: bytes, status: int, code: str
) -> None:
    response = upload(admin, content)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert not list((ready_settings.data_dir / "evaluation").glob("*"))


def test_a_file_over_the_upload_limit_is_refused(
    admin: TestClient, ready_settings: Settings
) -> None:
    content = b"%PDF-" + b"0" * ready_settings.max_upload_bytes

    assert upload(admin, content).status_code == 413


def test_only_administrators_may_upload_or_change_sets(app: FastAPI, student: TestClient) -> None:
    assert upload(student).status_code == 403
    assert upload(TestClient(app)).status_code == 401
    address = f"{DATASETS}/{uuid.uuid4()}"
    assert student.post(f"{address}/cases", json=QUESTION).status_code == 403
    assert student.delete(address).status_code == 403


def test_questions_can_be_added_edited_and_removed(admin: TestClient) -> None:
    set_id = new_set(admin)
    address = f"{DATASETS}/{set_id}/cases"

    first = admin.post(address, json=QUESTION).json()
    second = admin.post(address, json={**QUESTION, "reference_pages": [3, 3]}).json()
    edited = admin.patch(f"{address}/{first['id']}", json={"question": "What time is it read?"})
    removed = admin.delete(f"{address}/{second['id']}")

    assert (first["id"], second["id"], second["reference_pages"]) == ("q01", "q02", [3])
    assert edited.json()["question"] == "What time is it read?"
    assert edited.json()["reference"] == QUESTION["reference"]
    assert removed.status_code == 204
    detail = admin.get(f"{DATASETS}/{set_id}").json()
    assert [case["id"] for case in detail["cases"]] == ["q01"]


@pytest.mark.parametrize(
    ("changes", "status"),
    [
        ({"question": "   "}, 422),
        ({"reference": ""}, 422),
        ({"reference_pages": []}, 422),
        ({"reference_pages": [2]}, 422),
        ({"reference_pages": [4]}, 422),
        ({"question": "x" * 2001}, 422),
        ({"unknown": 1}, 422),
    ],
)
def test_a_bad_question_is_refused(
    admin: TestClient, changes: dict[str, object], status: int
) -> None:
    address = f"{DATASETS}/{new_set(admin)}/cases"

    assert admin.post(address, json={**QUESTION, **changes}).status_code == status


def test_only_an_approved_set_can_be_run(app: FastAPI, admin: TestClient) -> None:
    set_id = new_set(admin)
    assert admin.post(f"{DATASETS}/{set_id}/approve").json()["code"] == "set_empty"
    admin.post(f"{DATASETS}/{set_id}/cases", json=QUESTION)

    refused = admin.post(f"{EVALUATION}/runs", json=run_settings(set_id))
    admin.post(f"{DATASETS}/{set_id}/approve")
    started = admin.post(f"{EVALUATION}/runs", json=run_settings(set_id))
    app.state.evaluation_worker.run_pending()

    assert (refused.status_code, refused.json()["code"]) == (409, "set_not_approved")
    run = admin.get(f"{EVALUATION}/runs/{started.json()['id']}").json()
    assert (run["state"], run["total_cases"], run["completed_cases"]) == ("completed", 1, 1)
    assert run["scores"]["recall"] == 1


@pytest.mark.parametrize("set_id", ["field-handbook", "approved"])
def test_an_approved_or_built_in_set_cannot_be_changed(admin: TestClient, set_id: str) -> None:
    target = ready_set(admin) if set_id == "approved" else set_id
    address = f"{DATASETS}/{target}/cases"

    for response in (
        admin.post(address, json=QUESTION),
        admin.patch(f"{address}/q01", json={"question": "Changed?"}),
        admin.delete(f"{address}/q01"),
    ):
        assert (response.status_code, response.json()["code"]) == (409, "set_locked")


def test_deleting_a_set_removes_its_file_but_keeps_past_results(
    app: FastAPI, admin: TestClient, ready_settings: Settings
) -> None:
    set_id = ready_set(admin)
    run_id = admin.post(f"{EVALUATION}/runs", json=run_settings(set_id)).json()["id"]
    assert admin.delete(f"{DATASETS}/{set_id}").json()["code"] == "run_in_progress"
    app.state.evaluation_worker.run_pending()

    assert admin.delete(f"{DATASETS}/{set_id}").status_code == 204

    assert not list((ready_settings.data_dir / "evaluation").glob("*"))
    assert admin.get(f"{DATASETS}/{set_id}").status_code == 404
    assert admin.get(f"{EVALUATION}/runs/{run_id}/cases/q01").status_code == 200


def test_the_built_in_set_cannot_be_deleted(admin: TestClient) -> None:
    assert admin.delete(f"{DATASETS}/field-handbook").json()["code"] == "set_locked"


def test_an_unanswerable_question_has_no_answer_pages(admin: TestClient) -> None:
    address = f"{DATASETS}/{new_set(admin)}/cases"
    missing = {**QUESTION, "reference_pages": [], "unanswerable": True}

    added = admin.post(address, json=missing)
    with_pages = admin.post(address, json={**missing, "reference_pages": [1]})
    changed = admin.patch(f"{address}/q01", json={"unanswerable": False, "reference_pages": [3]})

    assert (added.status_code, added.json()["unanswerable"]) == (201, True)
    assert (with_pages.status_code, with_pages.json()["code"]) == (422, "invalid_pages")
    assert (changed.json()["unanswerable"], changed.json()["reference_pages"]) == (False, [3])


def test_a_set_of_only_unanswerable_questions_has_no_page_scores(
    app: FastAPI, admin: TestClient
) -> None:
    set_id = new_set(admin)
    admin.post(
        f"{DATASETS}/{set_id}/cases",
        json={**QUESTION, "reference_pages": [], "unanswerable": True},
    )
    admin.post(f"{DATASETS}/{set_id}/approve")
    run_id = admin.post(f"{EVALUATION}/runs", json=run_settings(set_id)).json()["id"]
    app.state.evaluation_worker.run_pending()

    run = admin.get(f"{EVALUATION}/runs/{run_id}").json()
    assert (run["state"], run["scores"]) == ("completed", None)
