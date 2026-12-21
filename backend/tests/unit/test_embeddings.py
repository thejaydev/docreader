from pathlib import Path
from typing import Literal

import numpy as np
import pytest
from numpy.typing import NDArray

from app.core.errors import InvalidEmbeddingError
from app.providers.embeddings import EmbeddingProvider, embedding_model_cached
from tests.support import make_embedding_cache

MODEL = "sentence-transformers/all-MiniLM-L6-v2"


class FakeSentenceModel:
    def __init__(self, vectors: list[list[float]]) -> None:
        self.vectors = np.array(vectors, dtype=np.float32)

    def encode(
        self, texts: list[str], /, *, normalize_embeddings: bool, convert_to_numpy: Literal[True]
    ) -> NDArray[np.float32]:
        return self.vectors[: len(texts)]

    def get_embedding_dimension(self) -> int:
        return int(self.vectors.shape[1])


def test_returns_one_vector_per_text() -> None:
    provider = EmbeddingProvider(MODEL, FakeSentenceModel([[0.6, 0.8], [1.0, 0.0]]))

    vectors = provider.embed(["Submit the lab report within seven days.", "Late work loses marks."])

    assert vectors == [pytest.approx([0.6, 0.8]), pytest.approx([1.0, 0.0])]


def test_reports_the_dimension_the_model_actually_produces() -> None:
    provider = EmbeddingProvider(MODEL, FakeSentenceModel([[0.1, 0.2, 0.3]]))

    assert provider.dimension == 3


def test_embedding_nothing_returns_nothing() -> None:
    provider = EmbeddingProvider(MODEL, FakeSentenceModel([[0.1, 0.2]]))

    assert provider.embed([]) == []


def test_non_finite_values_are_rejected() -> None:
    provider = EmbeddingProvider(MODEL, FakeSentenceModel([[0.4, float("nan")]]))

    with pytest.raises(InvalidEmbeddingError, match="finite"):
        provider.embed(["Chapter 3: Normalisation"])


def test_empty_vectors_are_rejected() -> None:
    provider = EmbeddingProvider(MODEL, FakeSentenceModel([[]]))

    with pytest.raises(InvalidEmbeddingError, match="shape"):
        provider.embed(["Appendix B: Grading rubric"])


def test_the_model_id_is_exposed_for_index_metadata() -> None:
    provider = EmbeddingProvider(MODEL, FakeSentenceModel([[0.1, 0.2]]))

    assert provider.model_name == MODEL


def test_a_downloaded_model_is_found_in_the_cache(tmp_path: Path) -> None:
    make_embedding_cache(tmp_path, MODEL)

    assert embedding_model_cached(MODEL, tmp_path) is True


def test_an_empty_cache_folder_means_the_model_is_missing(tmp_path: Path) -> None:
    assert embedding_model_cached(MODEL, tmp_path) is False


def test_a_cache_folder_that_does_not_exist_means_the_model_is_missing(tmp_path: Path) -> None:
    assert embedding_model_cached(MODEL, tmp_path / "never-created") is False
