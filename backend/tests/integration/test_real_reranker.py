import pytest

from app.core.config import Settings
from app.providers.reranker import load_reranker, rerank_model_cached

pytestmark = pytest.mark.integration


def test_the_real_model_ranks_the_answering_passage_first(real_settings: Settings) -> None:
    name = real_settings.rerank_model
    if not name or not rerank_model_cached(name, real_settings.embedding_cache_dir):
        pytest.skip("No downloaded reranker (set RERANK_MODEL, then scripts.prepare_models).")
    model = load_reranker(name, real_settings.embedding_cache_dir, real_settings.embedding_device)

    scores = model.score(
        "Who coordinates the programme?",
        [
            "Sample bags are labelled with the station number.",
            "The programme is coordinated by Dr. Farida Contractor.",
            "Field logs are submitted within three days.",
        ],
    )

    assert max(range(3), key=scores.__getitem__) == 1
    assert all(0 <= score <= 1 for score in scores)
