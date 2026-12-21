from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import Settings
from app.main import create_app


class Note(BaseModel):
    title: str
    pages: int


def build_client(settings: Settings, max_request_bytes: int = 1024) -> TestClient:
    app = create_app(settings.model_copy(update={"max_request_bytes": max_request_bytes}))

    @app.post("/echo")
    def echo(note: Note) -> dict[str, str]:
        return {"title": note.title}

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("password=Zr4-hunter-2026 found in /srv/docreader/secrets.py")

    return TestClient(app, raise_server_exceptions=False)


def test_oversized_body_is_rejected_with_the_standard_error(settings: Settings) -> None:
    client = build_client(settings)

    response = client.post(
        "/echo", content=b"x" * 2048, headers={"content-type": "application/json"}
    )

    assert response.status_code == 413
    body = response.json()
    assert body["code"] == "request_too_large"
    assert body["trace_id"] == response.headers["x-trace-id"]


def test_oversized_chunked_body_without_a_length_header_is_rejected(settings: Settings) -> None:
    client = build_client(settings)

    response = client.post(
        "/echo",
        content=iter([b"y" * 600, b"y" * 600]),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["code"] == "request_too_large"


def test_invalid_fields_are_reported_per_field(settings: Settings) -> None:
    client = build_client(settings)

    response = client.post("/echo", json={"title": "Chapter 4 - Résumé", "pages": "many"})

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["trace_id"] == response.headers["x-trace-id"]
    assert [item["field"] for item in body["field_errors"]] == ["body.pages"]


def test_unknown_routes_use_the_standard_error_shape(settings: Settings) -> None:
    client = build_client(settings)

    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "not_found"
    assert body["trace_id"] == response.headers["x-trace-id"]


def test_a_wrong_method_uses_the_standard_error_shape(settings: Settings) -> None:
    client = build_client(settings)

    response = client.post("/api/v1/health/live")

    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"


def test_unexpected_failures_return_500_without_leaking_internals(settings: Settings) -> None:
    client = build_client(settings)

    response = client.get("/boom")

    assert response.status_code == 500
    body = response.json()
    assert body["code"] == "internal_error"
    assert body["trace_id"] == response.headers["x-trace-id"]
    assert "Zr4-hunter-2026" not in response.text
    assert "secrets.py" not in response.text
