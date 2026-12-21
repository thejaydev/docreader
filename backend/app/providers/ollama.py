from collections.abc import Iterator
from typing import Any, Protocol, TypedDict

import httpx
import langsmith
from langchain_ollama import ChatOllama
from ollama import ResponseError

from app.core.errors import OllamaUnavailableError

DEFAULT_TAG = "latest"


class PromptMessage(TypedDict):
    role: str
    content: str


class OllamaServer(Protocol):
    """What the rest of the app needs from Ollama; swap in a fake for tests."""

    def list_installed_models(self) -> list[str]: ...

    def chat_stream(
        self,
        model: str,
        messages: list[PromptMessage],
        *,
        temperature: float,
        context_tokens: int,
    ) -> Iterator[str]: ...

    def chat_json(
        self,
        model: str,
        messages: list[PromptMessage],
        *,
        schema: dict[str, Any],
        context_tokens: int,
    ) -> str: ...

    def close(self) -> None: ...


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        http_client: httpx.Client | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        # Prompts hold document text: LangChain must never send them to its tracing service,
        # whatever the environment says.
        langsmith.configure(enabled=False)
        self._base_url = base_url
        self._chat_client_options: dict[str, object] = {"timeout": timeout_seconds}
        if transport is not None:
            self._chat_client_options["transport"] = transport
        self._http = http_client or httpx.Client(base_url=base_url, timeout=timeout_seconds)

    def list_installed_models(self) -> list[str]:
        """Return the names of the models installed in Ollama."""
        try:
            response = self._http.get("/api/tags")
            response.raise_for_status()
            return [str(model["name"]) for model in response.json()["models"]]
        except httpx.TimeoutException as error:
            raise OllamaUnavailableError("The request to Ollama timed out.") from error
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            raise OllamaUnavailableError(f"Ollama answered with HTTP {status}.") from error
        except httpx.TransportError as error:
            raise OllamaUnavailableError(f"Could not reach Ollama at {self._base_url}.") from error
        except (ValueError, KeyError, TypeError) as error:
            raise OllamaUnavailableError("Ollama sent an unexpected reply.") from error

    def chat_stream(
        self,
        model: str,
        messages: list[PromptMessage],
        *,
        temperature: float,
        context_tokens: int,
    ) -> Iterator[str]:
        """The reply, piece by piece, as the model writes it."""
        chat = ChatOllama(
            model=model,
            base_url=self._base_url,
            temperature=temperature,
            num_ctx=context_tokens,
            client_kwargs=self._chat_client_options,
        )
        finished = False
        try:
            for chunk in chat.stream([(m["role"], m["content"]) for m in messages]):
                finished = finished or bool(chunk.response_metadata.get("done"))
                if piece := str(chunk.content):
                    yield piece
        except (httpx.HTTPError, ResponseError, ConnectionError) as error:
            raise OllamaUnavailableError(type(error).__name__) from error
        except (ValueError, KeyError, TypeError) as error:
            raise OllamaUnavailableError("Ollama sent an unexpected reply.") from error
        if not finished:
            raise OllamaUnavailableError("Ollama stopped before finishing the reply.")

    def chat_json(
        self,
        model: str,
        messages: list[PromptMessage],
        *,
        schema: dict[str, Any],
        context_tokens: int,
    ) -> str:
        """One reply held to a JSON shape, for the agent's decisions."""
        chat = ChatOllama(
            model=model,
            base_url=self._base_url,
            temperature=0,
            num_ctx=context_tokens,
            format=schema,
            client_kwargs=self._chat_client_options,
        )
        try:
            reply = chat.invoke([(m["role"], m["content"]) for m in messages])
        except (httpx.HTTPError, ResponseError, ConnectionError) as error:
            raise OllamaUnavailableError(type(error).__name__) from error
        except (ValueError, KeyError, TypeError) as error:
            raise OllamaUnavailableError("Ollama sent an unexpected reply.") from error
        return str(reply.content)

    def close(self) -> None:
        self._http.close()


def is_model_installed(configured: str, installed: list[str]) -> bool:
    """Match a configured model to the installed list, treating a missing tag as 'latest'."""

    def with_tag(name: str) -> str:
        return name if ":" in name else f"{name}:{DEFAULT_TAG}"

    return with_tag(configured) in {with_tag(name) for name in installed}
