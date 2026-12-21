import uuid
from pathlib import Path

import pytest

from app.core.errors import VectorStoreUnavailableError
from app.providers.chroma import ChromaStore, ChunkRecord

pytestmark = pytest.mark.integration


def test_a_real_store_opens_answers_and_writes_its_file(tmp_path: Path) -> None:
    store = ChromaStore(tmp_path / "chroma")

    store.ping()
    store.close()

    assert (tmp_path / "chroma" / "chroma.sqlite3").is_file()


def test_the_store_can_be_reopened_after_closing(tmp_path: Path) -> None:
    folder = tmp_path / "chroma"
    ChromaStore(folder).ping()

    reopened = ChromaStore(folder)
    reopened.ping()
    reopened.close()


def test_a_folder_that_cannot_be_created_is_reported_by_name_not_internals(tmp_path: Path) -> None:
    blocker = tmp_path / "plain-file"
    blocker.write_bytes(b"not a folder")
    store = ChromaStore(blocker / "chroma")

    with pytest.raises(VectorStoreUnavailableError, match="vector store"):
        store.ping()


def test_chunks_are_searched_only_within_the_given_versions_and_can_be_removed(
    tmp_path: Path,
) -> None:
    store = ChromaStore(tmp_path / "chroma")
    wanted, other = uuid.uuid4(), uuid.uuid4()
    store.upsert(
        [
            ChunkRecord(wanted, 1, 0, "Monsoon arrival", [1.0, 0.0]),
            ChunkRecord(wanted, 2, 1, "Coastal erosion", [0.0, 1.0]),
            ChunkRecord(other, 1, 0, "Another report", [1.0, 0.0]),
        ]
    )

    matches = store.query([1.0, 0.0], [wanted], 5)
    stored = sorted(store.chunks([wanted]), key=lambda chunk: chunk.page)
    store.delete_versions([wanted])

    assert [(m.version_id, m.page) for m in matches] == [(wanted, 1), (wanted, 2)]
    assert [(c.page, c.text, c.embedding) for c in stored] == [
        (1, "Monsoon arrival", [1.0, 0.0]),
        (2, "Coastal erosion", [0.0, 1.0]),
    ]
    assert store.chunks([wanted]) == []
    assert store.query([1.0, 0.0], [wanted], 5) == []
    assert len(store.query([1.0, 0.0], [other], 5)) == 1
    store.close()
