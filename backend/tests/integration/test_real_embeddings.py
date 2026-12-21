import math

import pytest

from app.core.config import Settings
from app.db.models import GraphEntity
from app.providers.embeddings import embedding_model_cached, load_embedding_provider
from app.services.graph_extraction import entity_key
from app.services.graph_search import closest_entities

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


@pytest.mark.parametrize(
    ("question", "found"),
    [
        ("Where is the erosion measured?", ["shoreline erosion"]),
        ("Who supervises the field visit?", ["field supervisor"]),
        ("Who is responsible for the water sampling?", ["water sampling kit"]),
        ("What is the canteen menu?", []),
        ("hello", []),
    ],
)
def test_the_real_model_finds_entities_by_meaning_and_ignores_unrelated_questions(
    real_settings: Settings, question: str, found: list[str]
) -> None:
    if not embedding_model_cached(real_settings.embedding_model, real_settings.embedding_cache_dir):
        pytest.skip("Embedding model not cached: run `python -m scripts.prepare_models`")
    provider = load_embedding_provider(
        real_settings.embedding_model, real_settings.embedding_cache_dir, "cpu"
    )
    names = [
        "Dumas beach",
        "shoreline erosion",
        "water salinity",
        "field supervisor",
        "water sampling kit",
    ]
    entities = [GraphEntity(key=entity_key(n), name=n, type="topic") for n in names]

    close = closest_entities(
        provider.embed([question])[0],
        entities,
        provider.embed(names),
        real_settings.graph_seed_min_similarity,
    )

    assert [e.name for e in close] == found
