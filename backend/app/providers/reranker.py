"""The cross-encoder that reads a question and a passage together and scores the pair."""

import math
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from app.core.errors import RerankingError
from app.providers.embeddings import WEIGHT_FILES


class Reranker(Protocol):
    """What search needs from the reranking model: one score from 0 to 1 per passage."""

    @property
    def model_name(self) -> str: ...

    def score(self, query: str, passages: list[str]) -> list[float]: ...


def rerank_model_cached(model_name: str, cache_dir: Path) -> bool:
    """Check the local cache for a complete copy of the model, without loading it."""
    snapshots = cache_dir / f"models--{model_name.replace('/', '--')}" / "snapshots"
    if not snapshots.is_dir():
        return False
    return any(
        (snapshot / "config.json").is_file()
        and any((snapshot / weights).is_file() for weights in WEIGHT_FILES)
        for snapshot in snapshots.iterdir()
    )


def load_reranker(model_name: str, cache_dir: Path, device: str) -> Reranker:
    """Load the model from the local cache only; never download at runtime."""
    if not rerank_model_cached(model_name, cache_dir):
        raise RerankingError(
            f"{model_name} is not in {cache_dir}. "
            "Run `python -m scripts.prepare_models` while online."
        )
    from sentence_transformers import CrossEncoder
    from torch import nn

    model = CrossEncoder(
        model_name, cache_folder=str(cache_dir), device=device, local_files_only=True
    )

    def raw_scores(query: str, passages: list[str]) -> list[float]:
        # The raw output, so every model can be put on the same 0 to 1 scale below.
        raw = model.predict(
            [(query, passage) for passage in passages],
            activation_fn=nn.Identity(),
            convert_to_numpy=True,
        )
        return [float(value) for value in raw]

    return CrossEncoderReranker(model_name, raw_scores)


class CrossEncoderReranker:
    """Puts the model's raw output on a 0 to 1 scale."""

    def __init__(
        self, model_name: str, raw_scores: Callable[[str, list[str]], list[float]]
    ) -> None:
        self.model_name = model_name
        self._raw_scores = raw_scores

    def score(self, query: str, passages: list[str]) -> list[float]:
        return [1 / (1 + math.exp(-value)) for value in self._raw_scores(query, passages)]


class LazyReranker:
    """Loads the model on first use, once, so the server starts quickly without it."""

    def __init__(self, model_name: str, load: Callable[[], Reranker]) -> None:
        self._model_name = model_name
        self._load = load
        self._loaded: Reranker | None = None
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._model_name

    def score(self, query: str, passages: list[str]) -> list[float]:
        with self._lock:
            if self._loaded is None:
                self._loaded = self._load()
            return self._loaded.score(query, passages)
