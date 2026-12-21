from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db.models import User
from tests.api.helpers import API
from tests.api.test_projects import PROJECTS, SETTINGS, bearer
from tests.fakes.auth import InMemoryAuthStore
from tests.pdfs import MONSOON_PAGES, make_encrypted_pdf, make_pdf

DOCUMENTS = f"{API}/documents"
UNKNOWN_ID = "7d3f2a91-5c48-4e6b-9a17-2b8d4f0c6e35"
MONSOON = make_pdf(MONSOON_PAGES)


@pytest.fixture
def owner(app: FastAPI, member: User) -> TestClient:
    return bearer(app, member)


@pytest.fixture
def stranger(app: FastAPI, store: InMemoryAuthStore) -> TestClient:
    return bearer(app, store.add_user("arjun.desai@vnsgu.ac.in"))


def new_project(client: TestClient, name: str = "Monsoon Study", **settings: Any) -> str:
    response = client.post(PROJECTS, json={**SETTINGS, "name": name, **settings})
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def upload(
    client: TestClient,
    content: bytes = MONSOON,
    name: str = "monsoon.pdf",
    project_id: str | None = None,
) -> Any:
    return client.post(
        DOCUMENTS,
        files={"file": (name, content, "application/pdf")},
        data={"project_id": project_id} if project_id else None,
    )


def uploaded(client: TestClient, **options: Any) -> dict[str, Any]:
    response = upload(client, **options)
    assert response.status_code == 202, response.text
    body: dict[str, Any] = response.json()
    return body


def run_jobs(app: FastAPI) -> None:
    app.state.job_runner.run_pending()


def in_project(client: TestClient, project_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = client.get(f"{PROJECTS}/{project_id}/documents").json()["items"]
    return items


def search(client: TestClient, project_id: str, query: str, **extra: Any) -> Any:
    return client.post(f"{PROJECTS}/{project_id}/search", json={"query": query, **extra})


def stored_files(app: FastAPI) -> list[Path]:
    return [p for p in app.state.settings.data_dir.rglob("*") if p.is_file()]


# --- Upload ---


def test_a_valid_pdf_is_accepted_with_a_queued_job(owner: TestClient, app: FastAPI) -> None:
    body = uploaded(owner)

    assert body["document"]["name"] == "monsoon.pdf"
    assert body["document"]["page_count"] == 2
    assert body["document"]["size_bytes"] == len(MONSOON)
    assert body["document"]["status"] == "indexing"
    assert body["job"]["state"] == "queued"
    assert body["document"]["indexed_pages"] == 0
    assert len(stored_files(app)) == 1


@pytest.mark.parametrize(
    ("content", "status", "code"),
    [
        (b"Just some notes, not a PDF.", 415, "unsupported_file_type"),
        (b"PK\x03\x04 a zip renamed to pdf", 415, "unsupported_file_type"),
        (b"", 422, "empty_file"),
        (b"%PDF-1.7\nthis is cut off", 422, "damaged_pdf"),
        (make_encrypted_pdf(), 422, "encrypted_pdf"),
    ],
    ids=["text", "renamed zip", "empty", "damaged", "encrypted"],
)
def test_a_file_that_is_not_a_usable_pdf_is_refused(
    owner: TestClient, app: FastAPI, content: bytes, status: int, code: str
) -> None:
    response = upload(owner, content)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert stored_files(app) == []


def test_only_uploads_may_exceed_the_normal_body_limit(
    make_app: Callable[..., FastAPI], member: User
) -> None:
    client = bearer(make_app(max_upload_mb=1, max_request_bytes=2000), member)
    padded = MONSOON + b"%" + b"x" * 5000

    assert upload(client, padded).status_code == 202
    assert client.post(PROJECTS, json={**SETTINGS, "name": "n" * 3000}).status_code == 413
    too_big = upload(client, MONSOON + b"x" * 1_100_000)
    assert (too_big.status_code, too_big.json()["code"]) == (413, "request_too_large")


def test_page_and_document_limits(make_app: Callable[..., FastAPI], member: User) -> None:
    client = bearer(make_app(max_pdf_pages=2, max_documents_per_user=1), member)

    long = upload(client, make_pdf(["a", "b", "c"]))
    uploaded(client)
    extra = upload(client, make_pdf(["another report"]))

    assert (long.status_code, long.json()["code"]) == (422, "too_many_pages")
    assert (extra.status_code, extra.json()["code"]) == (409, "document_limit")


def test_the_same_file_twice_is_stored_once(owner: TestClient, app: FastAPI) -> None:
    first = uploaded(owner)
    run_jobs(app)

    second = uploaded(owner, name="copy of monsoon.pdf")

    assert second["document"]["id"] == first["document"]["id"]
    assert second["job"] is None
    assert len(stored_files(app)) == 1


@pytest.mark.parametrize(
    ("sent", "kept"),
    [
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("C:\\temp\\report.pdf", "report.pdf"),
        ("ચોમાસું अहवाल.pdf", "ચોમાસું अहवाल.pdf"),
        ("n" * 300 + ".pdf", "n" * 255),
    ],
)
def test_the_file_name_never_decides_where_it_is_saved(
    owner: TestClient, app: FastAPI, sent: str, kept: str
) -> None:
    body = uploaded(owner, name=sent)

    (saved,) = stored_files(app)
    assert body["document"]["name"] == kept
    assert saved.is_relative_to(app.state.settings.data_dir / "uploads")
    assert "passwd" not in str(saved)


# --- Indexing ---


def test_a_job_finishes_with_page_progress(owner: TestClient, app: FastAPI) -> None:
    body = uploaded(owner)

    run_jobs(app)

    job = owner.get(f"{API}/jobs/{body['job']['id']}").json()
    assert (job["state"], job["completed_count"], job["total_count"]) == ("succeeded", 2, 2)
    assert owner.get(f"{DOCUMENTS}/{body['document']['id']}").json()["status"] == "ready"


def test_a_pdf_with_no_text_fails_with_a_reason(owner: TestClient, app: FastAPI) -> None:
    body = uploaded(owner, content=make_pdf(["", ""]))

    run_jobs(app)

    job = owner.get(f"{API}/jobs/{body['job']['id']}").json()
    assert (job["state"], job["error_code"]) == ("failed", "no_text")
    assert "readable text" in job["error_message"]


def test_a_failed_job_leaves_no_chunks_behind(owner: TestClient, app: FastAPI) -> None:
    body = uploaded(owner)
    app.state.vector_store.fail_after_upsert = True

    run_jobs(app)

    job = owner.get(f"{API}/jobs/{body['job']['id']}").json()
    assert (job["state"], job["error_code"]) == ("failed", "indexing_failed")
    assert app.state.vector_store.records == {}


def test_an_interrupted_job_is_marked_failed_and_can_be_retried(
    owner: TestClient, app: FastAPI, store: InMemoryAuthStore
) -> None:
    project_id = new_project(owner)
    body = uploaded(owner, project_id=project_id)
    (job,) = store.jobs.values()
    job.state = "running"

    app.state.job_runner.recover()
    interrupted = owner.get(f"{API}/jobs/{body['job']['id']}").json()
    retry = owner.post(
        f"{DOCUMENTS}/{body['document']['id']}/index", json={"project_id": project_id}
    )
    run_jobs(app)

    assert (interrupted["state"], interrupted["error_code"]) == ("failed", "interrupted")
    assert retry.status_code == 202
    assert in_project(owner, project_id)[0]["index_status"] == "ready"


# --- Access and projects ---


@pytest.mark.parametrize("role", ["user", "admin"])
def test_another_users_things_look_missing(
    app: FastAPI, store: InMemoryAuthStore, owner: TestClient, role: str
) -> None:
    project_id = new_project(owner)
    body = uploaded(owner, project_id=project_id)
    document = f"{DOCUMENTS}/{body['document']['id']}"
    intruder = bearer(app, store.add_user("rohan.joshi@vnsgu.ac.in", role=role))
    own_project = new_project(intruder)

    responses = [
        intruder.get(document),
        intruder.delete(document),
        intruder.get(f"{API}/jobs/{body['job']['id']}"),
        intruder.get(f"{PROJECTS}/{project_id}/documents"),
        intruder.post(f"{PROJECTS}/{own_project}/documents/{body['document']['id']}"),
        intruder.post(f"{document}/index", json={"project_id": own_project}),
        search(intruder, project_id, "monsoon"),
        upload(intruder, make_pdf(["mine"]), project_id=project_id),
    ]

    assert [r.status_code for r in responses] == [404] * len(responses)
    assert intruder.get(DOCUMENTS).json()["items"] == []


@pytest.mark.parametrize(
    ("method", "url"),
    [
        ("GET", DOCUMENTS),
        ("POST", DOCUMENTS),
        ("GET", f"{DOCUMENTS}/{UNKNOWN_ID}"),
        ("DELETE", f"{DOCUMENTS}/{UNKNOWN_ID}"),
        ("GET", f"{API}/jobs/{UNKNOWN_ID}"),
        ("POST", f"{PROJECTS}/{UNKNOWN_ID}/search"),
    ],
)
def test_document_routes_require_a_login(client: TestClient, method: str, url: str) -> None:
    assert client.request(method, url).status_code == 401


def test_one_document_can_be_in_several_projects_and_removed_from_one(
    owner: TestClient, app: FastAPI
) -> None:
    first = new_project(owner)
    second = new_project(owner, "Coastal Survey")
    document_id = uploaded(owner, project_id=first)["document"]["id"]
    run_jobs(app)

    assert owner.post(f"{PROJECTS}/{second}/documents/{document_id}").status_code == 204
    assert owner.post(f"{PROJECTS}/{second}/documents/{document_id}").status_code == 204
    assert [d["id"] for d in in_project(owner, second)] == [document_id]
    assert owner.delete(f"{PROJECTS}/{first}/documents/{document_id}").status_code == 204

    assert in_project(owner, first) == []
    assert in_project(owner, second)[0]["index_status"] == "ready"
    assert len(stored_files(app)) == 1


def test_deleting_a_document_removes_its_file_and_chunks(owner: TestClient, app: FastAPI) -> None:
    project_id = new_project(owner)
    document_id = uploaded(owner, project_id=project_id)["document"]["id"]
    run_jobs(app)

    assert owner.delete(f"{DOCUMENTS}/{document_id}").status_code == 204

    assert owner.get(f"{DOCUMENTS}/{document_id}").status_code == 404
    assert in_project(owner, project_id) == []
    assert stored_files(app) == []
    assert app.state.vector_store.records == {}


def test_a_document_being_indexed_cannot_be_deleted(owner: TestClient) -> None:
    document_id = uploaded(owner)["document"]["id"]

    response = owner.delete(f"{DOCUMENTS}/{document_id}")

    assert (response.status_code, response.json()["code"]) == (409, "document_busy")


def test_changing_the_chunking_marks_documents_for_reindex(owner: TestClient, app: FastAPI) -> None:
    project_id = new_project(owner)
    document_id = uploaded(owner, project_id=project_id)["document"]["id"]
    run_jobs(app)
    owner.patch(f"{PROJECTS}/{project_id}/settings", json={"chunk_size": 600})

    stale = in_project(owner, project_id)[0]["index_status"]
    url = f"{DOCUMENTS}/{document_id}/index"
    first = owner.post(url, json={"project_id": project_id}).json()
    again = owner.post(url, json={"project_id": project_id}).json()
    run_jobs(app)

    assert stale == "needs_reindex"
    assert first["job"]["id"] == again["job"]["id"]
    assert in_project(owner, project_id)[0]["index_status"] == "ready"


def test_documents_scroll_by_cursor(owner: TestClient) -> None:
    for number in range(3):
        uploaded(owner, content=make_pdf([f"report {number}"]), name=f"report-{number}.pdf")

    first = owner.get(DOCUMENTS, params={"limit": 2}).json()
    second = owner.get(DOCUMENTS, params={"limit": 2, "cursor": first["next_cursor"]}).json()

    names = [d["name"] for d in first["items"] + second["items"]]
    assert sorted(names) == ["report-0.pdf", "report-1.pdf", "report-2.pdf"]
    assert second["next_cursor"] is None


# --- Search ---


def test_search_returns_this_projects_chunks_with_pages_and_distances(
    owner: TestClient, app: FastAPI
) -> None:
    project_id = new_project(owner)
    other = new_project(owner, "Unrelated")
    uploaded(owner, project_id=project_id)
    uploaded(owner, content=make_pdf(["Coastal erosion elsewhere."]), project_id=other)
    run_jobs(app)

    results = search(owner, project_id, "coastal erosion near Dumas beach").json()["results"]

    assert [r["document_name"] for r in results] == ["monsoon.pdf"] * 2
    assert results[0]["page"] == 2
    assert "Dumas" in results[0]["text"]
    assert results[0]["distance"] <= results[1]["distance"]
    assert len(search(owner, project_id, "monsoon", top_k=1).json()["results"]) == 1


def test_search_with_nothing_ready_is_empty(owner: TestClient) -> None:
    project_id = new_project(owner)
    uploaded(owner, project_id=project_id)

    response = search(owner, project_id, "monsoon")

    assert (response.status_code, response.json()) == (
        200,
        {"results": [], "steps": [], "graph": None},
    )


@pytest.mark.parametrize(
    "body", [{"query": ""}, {"query": "   "}, {"query": "q" * 1001}, {"query": "ok", "top_k": 11}]
)
def test_an_invalid_search_is_rejected(owner: TestClient, body: dict[str, Any]) -> None:
    project_id = new_project(owner)

    assert owner.post(f"{PROJECTS}/{project_id}/search", json=body).status_code == 422


def test_the_upload_limit_can_be_read_before_uploading(owner: TestClient) -> None:
    assert owner.get(f"{DOCUMENTS}/limits").json() == {"max_upload_mb": 20}
