from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_live_endpoint_reports_the_process_is_up(settings: Settings) -> None:
    client = TestClient(create_app(settings))

    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_every_response_carries_a_trace_id(settings: Settings) -> None:
    client = TestClient(create_app(settings))

    response = client.get("/api/v1/health/live")

    assert len(response.headers["x-trace-id"]) == 32


def test_a_caller_supplied_trace_id_is_echoed_back(settings: Settings) -> None:
    client = TestClient(create_app(settings))

    response = client.get(
        "/api/v1/health/live", headers={"x-trace-id": "0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f"}
    )

    assert response.headers["x-trace-id"] == "0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f"


def test_a_malformed_trace_id_is_replaced_not_trusted(settings: Settings) -> None:
    client = TestClient(create_app(settings))

    response = client.get(
        "/api/v1/health/live", headers={"x-trace-id": "x\r\nSet-Cookie: session=stolen"}
    )

    assert response.headers["x-trace-id"] != "x\r\nSet-Cookie: session=stolen"
    assert len(response.headers["x-trace-id"]) == 32
