import os
import uuid
from pathlib import Path


class DocumentFiles:
    """Uploaded files on disk. Paths are built only from generated IDs, never from input."""

    def __init__(self, data_dir: Path) -> None:
        self._root = data_dir / "uploads"

    def save(self, owner_id: uuid.UUID, key: uuid.UUID, content: bytes) -> None:
        path = self._path(owner_id, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        partial.write_bytes(content)
        os.replace(partial, path)

    def read(self, owner_id: uuid.UUID, key: uuid.UUID) -> bytes:
        return self._path(owner_id, key).read_bytes()

    def delete(self, owner_id: uuid.UUID, key: uuid.UUID) -> None:
        self._path(owner_id, key).unlink(missing_ok=True)

    def _path(self, owner_id: uuid.UUID, key: uuid.UUID) -> Path:
        return self._root / str(owner_id) / f"{key}.pdf"
