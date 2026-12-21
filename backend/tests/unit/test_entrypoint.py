import pytest

import main as entrypoint
from tests.support import VALID_ENV


def test_a_missing_signing_secret_stops_startup_with_a_plain_message(
    valid_env: pytest.MonkeyPatch,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    valid_env.delenv("JWT_SECRET")
    started: list[object] = []
    monkeypatch.setattr("uvicorn.run", lambda *args, **kwargs: started.append(args))
    monkeypatch.chdir("/")

    exit_code = entrypoint.run()

    error = capsys.readouterr().err
    assert exit_code == 1
    assert "JWT_SECRET" in error
    assert "Traceback" not in error
    assert started == []


def test_a_short_signing_secret_is_explained_in_characters_not_items(
    valid_env: pytest.MonkeyPatch,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    valid_env.setenv("JWT_SECRET", "too-short")
    monkeypatch.chdir("/")

    entrypoint.run()

    error = capsys.readouterr().err
    assert "at least 32 characters" in error
    assert "too-short" not in error


def test_valid_settings_start_the_server_on_the_configured_address(
    valid_env: pytest.MonkeyPatch, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr("uvicorn.run", lambda *args, **kwargs: calls.append(kwargs))
    monkeypatch.chdir("/")

    exit_code = entrypoint.run()

    assert exit_code == 0
    assert calls == [
        {
            "factory": True,
            "host": VALID_ENV["APP_HOST"],
            "port": int(VALID_ENV["APP_PORT"]),
            "log_level": VALID_ENV["LOG_LEVEL"].lower(),
        }
    ]
