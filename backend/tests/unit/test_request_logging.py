import logging

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_each_request_logs_one_completed_event(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    client = TestClient(create_app(settings))

    with caplog.at_level(logging.INFO, logger="app.access"):
        response = client.get("/api/v1/health/live")

    events = [record for record in caplog.records if record.getMessage() == "request_completed"]
    assert len(events) == 1
    fields = vars(events[0])
    assert fields["method"] == "GET"
    assert fields["path"] == "/api/v1/health/live"
    assert fields["status_code"] == 200
    assert fields["trace_id"] == response.headers["x-trace-id"]
    assert fields["duration_ms"] >= 0


def test_query_strings_are_never_logged(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    client = TestClient(create_app(settings))

    with caplog.at_level(logging.INFO, logger="app.access"):
        client.get("/api/v1/health/live?question=termination+clause+in+the+Patel+contract")

    logged = " ".join(str(vars(record)) for record in caplog.records)
    assert "Patel" not in logged
