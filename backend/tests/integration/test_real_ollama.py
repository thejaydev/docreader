import json

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine

from app.core.config import Settings
from app.core.errors import OllamaUnavailableError
from app.main import create_app
from app.providers.ollama import OllamaClient
from app.services.agent import CHECK_SCHEMA
from tests.integration.support import api_login_headers, seed_user

pytestmark = pytest.mark.integration


def connect(settings: Settings) -> OllamaClient:
    client = OllamaClient(
        base_url=str(settings.ollama_base_url), timeout_seconds=settings.ollama_timeout_seconds
    )
    try:
        client.list_installed_models()
    except OllamaUnavailableError as error:
        client.close()
        pytest.skip(f"Ollama is not running: {error}")
    return client


def test_real_ollama_lists_its_installed_models(real_settings: Settings) -> None:
    client = connect(real_settings)

    installed = client.list_installed_models()
    client.close()

    assert all(":" in name for name in installed)


def test_models_endpoint_reports_the_real_installation(
    real_settings: Settings, migrated_engine: Engine
) -> None:
    connect(real_settings).close()
    url = migrated_engine.url.render_as_string(hide_password=False)
    settings = real_settings.model_copy(update={"database_url": SecretStr(url)})
    seed_user(migrated_engine, "meera.iyer@vnsgu.ac.in")

    with TestClient(create_app(settings)) as client:
        headers = api_login_headers(client, "meera.iyer@vnsgu.ac.in")
        body = client.get("/api/v1/models", headers=headers).json()

    assert body["ollama_reachable"] is True
    assert {model["role"] for model in body["models"]} == {"answer", "judge", "embedding"}


def test_real_ollama_holds_a_reply_to_the_asked_shape(real_settings: Settings) -> None:
    client = connect(real_settings)

    reply = client.chat_json(
        real_settings.answer_model,
        [{"role": "user", "content": "Is water wet? Answer in JSON."}],
        schema=CHECK_SCHEMA,
        context_tokens=real_settings.ollama_context_tokens,
    )
    client.close()

    assert isinstance(json.loads(reply)["supported"], bool)
