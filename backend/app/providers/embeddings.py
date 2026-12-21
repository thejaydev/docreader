import threading
from collections.abc import Callable
from pathlib import Path
from typing import Literal, Protocol

import numpy as np
from numpy.typing import NDArray

from app.core.errors import EmbeddingModelMissingError, InvalidEmbeddingError

WEIGHT_FILES = ("model.safetensors", "pytorch_model.bin")


class SentenceModel(Protocol):
    def encode(
        self, texts: list[str], /, *, normalize_embeddings: bool, convert_to_numpy: Literal[True]
    ) -> NDArray[np.float32]: ...

    def get_embedding_dimension(self) -> int | None: ...


class Embedder(Protocol):
    """What indexing and search need from the embedding model."""

    @property
    def model_name(self) -> str: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class EmbeddingProvider:
    """Turns text into checked, normalised vectors using one fixed embedding model."""

    def __init__(self, model_name: str, model: SentenceModel) -> None:
        self.model_name = model_name
        self._model = model

    @property
    def dimension(self) -> int:
        dimension = self._model.get_embedding_dimension()
        if dimension is None:
            raise InvalidEmbeddingError(f"{self.model_name} does not report a vector size.")
        return dimension

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed texts in one batch, rejecting empty, mismatched or non-finite output."""
        if not texts:
            return []
        vectors = self._model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        if vectors.ndim != 2 or vectors.shape[0] != len(texts) or vectors.shape[1] == 0:
            raise InvalidEmbeddingError(
                f"{self.model_name} returned vectors of shape {vectors.shape} "
                f"for {len(texts)} texts."
            )
        if not np.isfinite(vectors).all():
            raise InvalidEmbeddingError(f"{self.model_name} returned non-finite values.")
        return [[float(value) for value in vector] for vector in vectors]


def embedding_model_cached(model_name: str, cache_dir: Path) -> bool:
    """Check the local cache for a complete copy of the model, without loading it."""
    snapshots = cache_dir / f"models--{model_name.replace('/', '--')}" / "snapshots"
    if not snapshots.is_dir():
        return False
    return any(
        (snapshot / "config.json").is_file()
        and (snapshot / "modules.json").is_file()
        and any((snapshot / weights).is_file() for weights in WEIGHT_FILES)
        for snapshot in snapshots.iterdir()
    )


def load_embedding_provider(model_name: str, cache_dir: Path, device: str) -> EmbeddingProvider:
    """Load the model from the local cache only; never download at runtime."""
    if not embedding_model_cached(model_name, cache_dir):
        raise EmbeddingModelMissingError(
            f"{model_name} is not in {cache_dir}. "
            "Run `python -m scripts.prepare_models` while online."
        )
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(
        model_name, cache_folder=str(cache_dir), device=device, local_files_only=True
    )
    return EmbeddingProvider(model_name, model)


class LazyEmbedder:
    """Loads the model on first use, once, so the server starts quickly without it."""

    def __init__(self, model_name: str, load: Callable[[], EmbeddingProvider]) -> None:
        self._model_name = model_name
        self._load = load
        self._provider: EmbeddingProvider | None = None
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._model_name

    def embed(self, texts: list[str]) -> list[list[float]]:
        with self._lock:
            if self._provider is None:
                self._provider = self._load()
            return self._provider.embed(texts)
