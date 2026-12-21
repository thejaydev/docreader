import io
import json
import logging
from collections.abc import Iterator

import pytest

from app.core.logging import JsonFormatter
from app.core.trace import trace_id_var


@pytest.fixture
def log_stream() -> Iterator[tuple[logging.Logger, io.StringIO]]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter())
    logger = logging.getLogger("tests.json_formatter")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    logger.addHandler(handler)
    yield logger, stream
    logger.removeHandler(handler)


def test_each_event_is_one_json_line_with_its_context(
    log_stream: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = log_stream

    logger.info("document_indexed", extra={"document_id": "doc_01", "page_count": 12})

    lines = stream.getvalue().splitlines()
    assert len(lines) == 1
    event = json.loads(lines[0])
    assert event["level"] == "INFO"
    assert event["message"] == "document_indexed"
    assert event["document_id"] == "doc_01"
    assert event["page_count"] == 12
    assert "timestamp" in event


def test_the_current_trace_id_is_added_to_every_event(
    log_stream: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = log_stream
    token = trace_id_var.set("0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f")

    logger.warning("ollama_slow")

    trace_id_var.reset(token)
    assert json.loads(stream.getvalue())["trace_id"] == "0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f"


def test_exceptions_are_logged_by_type_without_the_traceback_text(
    log_stream: tuple[logging.Logger, io.StringIO],
) -> None:
    logger, stream = log_stream

    try:
        raise ConnectionError("connection to 127.0.0.1:11434 refused")
    except ConnectionError:
        logger.exception("ollama_unreachable")

    event = json.loads(stream.getvalue())
    assert event["exception_type"] == "ConnectionError"
