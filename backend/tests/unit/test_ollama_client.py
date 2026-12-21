import json

import httpx
import pytest
from langsmith.utils import tracing_is_enabled

from app.core.errors import OllamaUnavailableError
from app.providers.ollama import OllamaClient, PromptMessage, is_model_installed

TAGS_REPLY = {
    "models": [
        {"name": "llama3.2:3b", "digest": "a80c4f17acd5", "size": 2019393189},
        {"name": "qwen2.5:7b", "digest": "845dbda0ea48", "size": 4683087332},
    ]
}


def client_with(handler: httpx.MockTransport) -> OllamaClient:
    return OllamaClient(
        base_url="http://127.0.0.1:11434",
        timeout_seconds=5,
        http_client=httpx.Client(base_url="http://127.0.0.1:11434", transport=handler),
    )


def test_lists_the_names_of_installed_models() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=TAGS_REPLY))

    assert client_with(transport).list_installed_models() == ["llama3.2:3b", "qwen2.5:7b"]


def test_an_unreachable_server_raises_a_specific_error() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(OllamaUnavailableError, match="reach"):
        client_with(httpx.MockTransport(refuse)).list_installed_models()


def test_a_timeout_raises_a_specific_error() -> None:
    def stall(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    with pytest.raises(OllamaUnavailableError, match="timed out"):
        client_with(httpx.MockTransport(stall)).list_installed_models()


def test_a_server_error_raises_a_specific_error() -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(500, text="model runner crashed")
    )

    with pytest.raises(OllamaUnavailableError, match="500"):
        client_with(transport).list_installed_models()


def test_a_reply_that_is_not_the_expected_json_raises_a_specific_error() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text="<html>proxy</html>"))

    with pytest.raises(OllamaUnavailableError, match="unexpected"):
        client_with(transport).list_installed_models()


@pytest.mark.parametrize(
    ("configured", "installed", "expected"),
    [
        ("llama3.2:3b", ["llama3.2:3b", "qwen2.5:7b"], True),
        ("qwen2.5:7b", ["llama3.2:3b"], False),
        ("llama3.2", ["llama3.2:latest"], True),
        ("llama3.2:3b", ["llama3.2:1b"], False),
    ],
)
def test_model_matching_treats_a_missing_tag_as_latest(
    configured: str, installed: list[str], expected: bool
) -> None:
    assert is_model_installed(configured, installed) is expected


CONVERSATION: list[PromptMessage] = [
    {"role": "system", "content": "Use only the sources."},
    {"role": "user", "content": "Which beach?"},
    {"role": "assistant", "content": "Dumas."},
    {"role": "user", "content": "How much was lost?"},
]


def reply_line(content: str, done: bool = False) -> str:
    part: dict[str, object] = {
        "model": "llama3.2:3b",
        "created_at": "2026-12-20T09:00:00Z",
        "message": {"role": "assistant", "content": content},
        "done": done,
    }
    if done:
        part["done_reason"] = "stop"
    return json.dumps(part) + "\n"


def streamed(transport: httpx.MockTransport) -> list[str]:
    client = OllamaClient("http://127.0.0.1:11434", timeout_seconds=5, transport=transport)
    return list(
        client.chat_stream("llama3.2:3b", CONVERSATION, temperature=0.3, context_tokens=4096)
    )


def answering(body: str, status: int = 200) -> httpx.MockTransport:
    return httpx.MockTransport(lambda request: httpx.Response(status, text=body))


def test_the_reply_arrives_piece_by_piece() -> None:
    body = reply_line("Forty ") + reply_line("metres.") + reply_line("", done=True)

    assert streamed(answering(body)) == ["Forty ", "metres."]


def test_the_conversation_and_settings_are_sent_to_ollama() -> None:
    sent: list[dict[str, object]] = []

    def record(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, text=reply_line("Forty.", done=True))

    streamed(httpx.MockTransport(record))

    (body,) = sent
    assert body["model"] == "llama3.2:3b"
    assert body["messages"] == CONVERSATION
    assert body["stream"] is True
    assert body["options"] == {"temperature": 0.3, "num_ctx": 4096}


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ('{"error": "model \'llama3.2:3b\' not found"}', 404),
        ('{"error": "model runner crashed"}\n', 200),
        (reply_line("Forty "), 200),
        ("<html>proxy</html>\n", 200),
        ("", 200),
    ],
)
def test_a_reply_that_fails_raises_a_specific_error(body: str, status: int) -> None:
    with pytest.raises(OllamaUnavailableError):
        streamed(answering(body, status))


@pytest.mark.parametrize("failure", [httpx.ConnectError, httpx.ReadTimeout])
def test_a_network_failure_while_answering_raises_a_specific_error(
    failure: type[httpx.TransportError],
) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise failure("network", request=request)

    with pytest.raises(OllamaUnavailableError):
        streamed(httpx.MockTransport(fail))


def test_prompts_are_never_traced_to_a_cloud_service(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")

    OllamaClient("http://127.0.0.1:11434", timeout_seconds=5)

    assert not tracing_is_enabled()
