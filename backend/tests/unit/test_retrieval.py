import uuid

import pytest

from app.constants.projects import Strategy
from app.providers.chroma import ChunkRecord
from app.services.retrieval import Retrieved, nothing_relevant, retrieve, tokenize
from tests.support import FakeEmbedder, FakeVectorStore

VERSION = uuid.uuid4()
PAGES = [
    "The shoreline at Dumas beach retreated during the monsoon.",
    "Equipment is issued by the laboratory assistant, Mr. Devang Patel.",
    "Field logs are submitted within three days of each visit.",
    "Sample bags are labelled with the station number and date.",
]


def index(pages: list[str], version: uuid.UUID = VERSION) -> FakeVectorStore:
    store = FakeVectorStore()
    add(store, pages, version)
    return store


def add(store: FakeVectorStore, pages: list[str], version: uuid.UUID) -> None:
    embeddings = FakeEmbedder().embed(pages)
    store.upsert(
        [
            ChunkRecord(version, number, 0, text, embedding)
            for number, (text, embedding) in enumerate(zip(pages, embeddings, strict=True), 1)
        ]
    )


def search(
    store: FakeVectorStore,
    query: str,
    strategy: Strategy = Strategy.HYBRID,
    top_k: int = 3,
    versions: list[uuid.UUID] | None = None,
    unrelated_vector: bool = False,
) -> list[Retrieved]:
    # A vector about something else stands for a search by meaning that misses.
    text = "zebra quantum" if unrelated_vector else query
    (vector,) = FakeEmbedder().embed([text])
    return retrieve(
        store,
        vector=vector,
        query=query,
        version_ids=versions or [VERSION],
        strategy=strategy,
        top_k=top_k,
    )


def test_an_exact_name_that_meaning_alone_misses_is_found_by_hybrid() -> None:
    store = index(PAGES)

    hits = search(store, "Devang Patel", top_k=1, unrelated_vector=True)

    assert [hit.page for hit in hits] == [2]
    assert hits[0].keyword_rank == 1


def test_a_question_with_no_shared_words_still_returns_passages_by_meaning() -> None:
    hits = search(index(PAGES), "zzz qqq")

    assert len(hits) == 3
    assert all(hit.keyword_rank is None and hit.semantic_rank for hit in hits)


def test_a_passage_found_by_both_searches_appears_once_and_first() -> None:
    hits = search(index(PAGES), "shoreline retreated at Dumas beach")

    assert [hit.page for hit in hits].count(1) == 1
    assert (hits[0].page, hits[0].semantic_rank, hits[0].keyword_rank) == (1, 1, 1)


def test_simple_uses_meaning_only() -> None:
    hits = search(index(PAGES), "Devang Patel", strategy=Strategy.SIMPLE)

    assert [hit.semantic_rank for hit in hits] == [1, 2, 3]
    assert all(hit.keyword_rank is None for hit in hits)


@pytest.mark.parametrize("query", ["", "?!...", "the of and", "word " * 2000])
def test_odd_queries_do_not_break_the_search(query: str) -> None:
    assert len(search(index(PAGES), query)) == 3


def test_common_words_alone_are_not_a_keyword_match() -> None:
    assert all(hit.keyword_rank is None for hit in search(index(PAGES), "what is the"))


def test_words_in_other_scripts_stay_whole_and_match() -> None:
    gujarati = "દરિયાકિનારો ચોમાસામાં પાછો ખસ્યો."

    assert tokenize("દરિયાકિનારો, Étude!") == ["દરિયાકિનારો", "étude"]
    hits = search(index([*PAGES, gujarati]), "દરિયાકિનારો", top_k=1, unrelated_vector=True)
    assert [hit.text for hit in hits] == [gujarati]


def test_chunks_outside_the_searched_versions_never_appear() -> None:
    store = index(PAGES)
    add(store, ["A private note naming Devang Patel."], uuid.uuid4())

    hits = search(store, "Devang Patel", top_k=10)

    assert len(hits) == 4
    assert all(hit.version_id == VERSION for hit in hits)


def test_an_empty_index_gives_no_passages() -> None:
    assert search(FakeVectorStore(), "Devang Patel") == []


def test_ties_are_broken_the_same_way_every_time() -> None:
    store = index(["alpha", "beta", "gamma", "delta"])

    first = search(store, "zzz", top_k=4)

    assert search(store, "zzz", top_k=4) == first


@pytest.mark.parametrize(
    ("distance", "keyword_rank", "expected"),
    [(0.9, None, True), (0.9, 1, False), (0.3, None, False)],
)
def test_a_keyword_match_is_never_cut_off(
    distance: float, keyword_rank: int | None, expected: bool
) -> None:
    hit = Retrieved(VERSION, 1, "text", distance, 1, keyword_rank)

    assert nothing_relevant([hit], 0.5) is expected
