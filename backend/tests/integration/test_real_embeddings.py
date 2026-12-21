import math

import pytest

from app.core.config import Settings
from app.providers.embeddings import embedding_model_cached, load_embedding_provider

pytestmark = pytest.mark.integration

DEADLINE_QUESTION = "When is the lab report due?"
DEADLINE_PARAPHRASE = "What is the submission deadline for the practical write-up?"
UNRELATED_SENTENCE = "The canteen on the ground floor serves lunch from noon until two."


def cosine(first: list[float], second: list[float]) -> float:
    return sum(a * b for a, b in zip(first, second, strict=True))


def test_real_model_produces_normalised_384_dimension_vectors(real_settings: Settings) -> None:
    if not embedding_model_cached(real_settings.embedding_model, real_settings.embedding_cache_dir):
        pytest.skip("Embedding model not cached: run `python -m scripts.prepare_models`")
    provider = load_embedding_provider(
        real_settings.embedding_model, real_settings.embedding_cache_dir, "cpu"
    )

    vectors = provider.embed([DEADLINE_QUESTION])

    assert provider.dimension == 384
    assert len(vectors[0]) == 384
    assert math.isclose(math.sqrt(cosine(vectors[0], vectors[0])), 1.0, rel_tol=1e-4)


def test_real_model_places_a_paraphrase_closer_than_an_unrelated_sentence(
    real_settings: Settings,
) -> None:
    if not embedding_model_cached(real_settings.embedding_model, real_settings.embedding_cache_dir):
        pytest.skip("Embedding model not cached: run `python -m scripts.prepare_models`")
    provider = load_embedding_provider(
        real_settings.embedding_model, real_settings.embedding_cache_dir, "cpu"
    )

    question, paraphrase, unrelated = provider.embed(
        [DEADLINE_QUESTION, DEADLINE_PARAPHRASE, UNRELATED_SENTENCE]
    )

    assert cosine(question, paraphrase) > cosine(question, unrelated)
