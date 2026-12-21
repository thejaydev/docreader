from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.support import FakeDatabase, FakeOllama


def test_startup_creates_the_data_folder_when_it_is_missing(
    ready_settings: Settings, tmp_path: Path
) -> None:
    data_dir = tmp_path / "fresh-install" / "data"
    settings = ready_settings.model_copy(update={"data_dir": data_dir})

    with TestClient(create_app(settings, ollama=FakeOllama([]), database=FakeDatabase())):
        assert data_dir.is_dir()


def test_startup_keeps_files_already_in_the_data_folder(
    ready_settings: Settings,
) -> None:
    existing = ready_settings.data_dir / "uploads" / "handbook.pdf"
    existing.parent.mkdir()
    existing.write_bytes(b"%PDF-1.7")

    with TestClient(create_app(ready_settings, ollama=FakeOllama([]), database=FakeDatabase())):
        pass

    assert existing.read_bytes() == b"%PDF-1.7"
