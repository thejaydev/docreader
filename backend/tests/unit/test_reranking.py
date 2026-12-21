import uuid
from pathlib import Path

import pytest

from app.constants.projects import Strategy
from app.core.errors import RerankingError, StrategyUnavailableError
from app.providers.reranker import rerank_model_cached
from app.services.retrieval import Retrieved, nothing_relevant, retrieve
from tests.support import FakeEmbedder, FakeReranker, FakeVectorStore
from tests.unit.test_retrieval import PAGES, VERSION, add, index


def search(
    store: FakeVectorStore,
    reranker: FakeReranker | None,
    query: str = "shoreline at Dumas beach",
    strategy: Strategy = Strategy.HYBRID_RERANK,
    top_k: int = 2,
) -> list[Retrieved]:
    (vector,) = FakeEmbedder().embed([query])
    return retrieve(
        store,
        vector=vector,
        query=query,
        version_ids=[VERSION],
        strategy=strategy,
        top_k=top_k,
        reranker=reranker,
    )


def test_the_reranker_decides_the_order_and_only_top_k_are_kept() -> None:
    hits = search(index(PAGES), FakeReranker(("Sample bags", "Field logs")))

    assert [(hit.page, hit.rerank_score) for hit in hits] == [(4, 0.9), (3, 0.8)]


def test_it_is_shown_at_most_twenty_passages() -> None:
    reranker = FakeReranker()

    search(index([f"Transect number {n} at Dumas." for n in range(30)]), reranker)

    ((_, passages),) = reranker.calls
    assert len(passages) == 20


def test_it_is_not_called_when_there_is_nothing_to_score() -> None:
    reranker = FakeReranker()

    assert search(FakeVectorStore(), reranker) == []
    assert reranker.calls == []


def test_equal_scores_keep_the_hybrid_order() -> None:
    store = index(PAGES)
    hybrid = search(store, None, strategy=Strategy.HYBRID, top_k=4)

    reranked = search(store, FakeReranker(), top_k=4)

    assert [hit.page for hit in reranked] == [hit.page for hit in hybrid]


@pytest.mark.parametrize("query", ["word " * 2000, "દરિયાકિનારો ક્યાં છે?"])
def test_long_and_non_english_questions_do_not_fail(query: str) -> None:
    assert len(search(index(PAGES), FakeReranker(), query=query)) == 2


def test_other_projects_passages_never_reach_the_reranker() -> None:
    store, reranker = index(PAGES), FakeReranker()
    add(store, ["A private note about Dumas beach."], uuid.uuid4())

    search(store, reranker)

    ((_, passages),) = reranker.calls
    assert sorted(passages) == sorted(PAGES)


@pytest.mark.parametrize("strategy", [Strategy.SIMPLE, Strategy.HYBRID])
def test_other_strategies_never_call_it(strategy: Strategy) -> None:
    reranker = FakeReranker()

    hits = search(index(PAGES), reranker, strategy=strategy)

    assert reranker.calls == []
    assert all(hit.rerank_score is None for hit in hits)


def test_without_a_reranker_the_strategy_is_refused_not_replaced() -> None:
    with pytest.raises(StrategyUnavailableError):
        search(index(PAGES), None)


@pytest.mark.parametrize("scores", [[0.5], [0.1, 0.2, float("nan"), 0.4]])
def test_broken_scores_are_an_error_not_a_silent_order(scores: list[float]) -> None:
    with pytest.raises(RerankingError):
        search(index(PAGES), FakeReranker(scores=scores))


@pytest.mark.parametrize(
    ("best", "cutoff", "expected"),
    [(0.2, None, False), (0.2, 0.3, True), (0.3, 0.3, False), (0.8, 0.3, False)],
)
def test_the_best_rerank_score_is_held_against_its_cut_off(
    best: float, cutoff: float | None, expected: bool
) -> None:
    # A keyword match and a near distance do not override the reranker's verdict.
    hit = Retrieved(VERSION, 1, "text", 0.1, 1, 1, rerank_score=best)

    assert nothing_relevant([hit], None, cutoff) is expected


@pytest.mark.parametrize(
    ("files", "cached"),
    [(["config.json", "model.safetensors"], True), (["config.json"], False), ([], False)],
)
def test_only_a_complete_download_counts(tmp_path: Path, files: list[str], cached: bool) -> None:
    snapshot = tmp_path / "models--cross-encoder--tiny" / "snapshots" / "abc"
    snapshot.mkdir(parents=True)
    for name in files:
        (snapshot / name).touch()

    assert rerank_model_cached("cross-encoder/tiny", tmp_path) is cached
