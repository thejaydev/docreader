import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import chromadb
import pytest

from app.providers.chroma import ChromaStore


class RecordingClient:
    def __init__(self) -> None:
        self.closed = False

    def heartbeat(self) -> int:
        return 1

    def close(self) -> None:
        self.closed = True


def test_telemetry_is_off_and_reset_is_disabled(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    captured: dict[str, object] = {}
    client = RecordingClient()

    def fake_persistent_client(path: str, settings: object) -> RecordingClient:
        captured["path"] = path
        captured["settings"] = settings
        return client

    monkeypatch.setattr("chromadb.PersistentClient", fake_persistent_client)

    store = ChromaStore(tmp_path / "chroma")
    store.ping()

    settings = captured["settings"]
    assert captured["path"] == str(tmp_path / "chroma")
    assert getattr(settings, "anonymized_telemetry") is False  # noqa: B009
    assert getattr(settings, "allow_reset") is False  # noqa: B009


def test_the_store_is_not_opened_until_it_is_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    opened: list[str] = []

    def fake_persistent_client(path: str, settings: object) -> RecordingClient:
        opened.append(path)
        return RecordingClient()

    monkeypatch.setattr("chromadb.PersistentClient", fake_persistent_client)

    ChromaStore(tmp_path / "chroma")

    assert opened == []


def test_closing_releases_the_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    client = RecordingClient()
    monkeypatch.setattr("chromadb.PersistentClient", lambda path, settings: client)
    store = ChromaStore(tmp_path / "chroma")
    store.ping()

    store.close()

    assert client.closed is True


def test_requests_arriving_together_open_the_store_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []
    real = chromadb.PersistentClient

    def slow(path: str, settings: Any) -> Any:
        opened.append(path)
        time.sleep(0.05)
        return real(path=path, settings=settings)

    monkeypatch.setattr(chromadb, "PersistentClient", slow)
    store = ChromaStore(tmp_path / "chroma")

    with ThreadPoolExecutor(max_workers=8) as pool:
        for outcome in [pool.submit(store.ping) for _ in range(8)]:
            outcome.result()
    store.close()

    assert len(opened) == 1
