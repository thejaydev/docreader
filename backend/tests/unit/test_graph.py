import itertools
import uuid

import networkx as nx
import pytest

from app.constants.graph import MAX_GRAPH_ENTITIES, MAX_HOPS, MAX_MEANING_SEEDS
from app.db.models import GraphEntity, GraphRelation
from app.services.graph_extraction import check_reply, entity_key
from app.services.graph_search import (
    closest_entities,
    find_seeds,
    reach_from,
    walked_edges,
)

PASSAGE = "Coastal Ecology requires Marine Biology. Dr. Rao is responsible for Marine Biology."


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Marine Biology", "marine biology"),
        ("  MARINE   biology ", "marine biology"),
        ("Marine Biology (MB201)", "marine biology"),
        ("Dr. Meera Rao", "meera rao"),
        ("Prof. Kavita Desai", "kavita desai"),
        ("Introductory Chemistry!", "introductory chemistry"),
        ("ચોમાસું અભ્યાસ", "ચોમાસું અભ્યાસ"),
        ("", ""),
    ],
)
def test_names_that_differ_only_in_style_are_one_entity(name: str, key: str) -> None:
    assert entity_key(name) == key


def test_distinct_names_are_never_merged() -> None:
    assert entity_key("Marine Biology") != entity_key("Marine Biology II")
    assert entity_key("Dr. Rao") != entity_key("Dr. Rao Patel")


def reply(
    relations: list[dict[str, str]], names: tuple[str, ...] = ("A", "B")
) -> dict[str, object]:
    return {"entities": [{"name": n, "type": "course"} for n in names], "relations": relations}


def relation(source: str, kind: str, target: str, quote: str) -> dict[str, str]:
    return {"from": source, "type": kind, "to": target, "quote": quote}


def test_a_relation_that_checks_out_is_kept_with_its_quote() -> None:
    found = check_reply(
        reply(
            [
                relation(
                    "coastal ecology",
                    "requires",
                    "MARINE BIOLOGY",
                    "Coastal Ecology requires Marine Biology.",
                )
            ],
            ("Coastal Ecology", "Marine Biology"),
        ),
        PASSAGE,
    )

    (kept,) = found.relations
    assert (kept.source, kept.relation.value, kept.target) == (
        "coastal ecology",
        "requires",
        "marine biology",
    )
    assert found.entities["marine biology"] == ("Marine Biology", "course")


@pytest.mark.parametrize(
    ("bad", "counter"),
    [
        (relation("A", "adores", "B", "A adores B."), "dropped_type"),
        (relation("A", "requires", "Z", "A requires Z."), "dropped_ends"),
        (relation("A", "requires", "A", "A requires A."), "dropped_ends"),
        (relation("A", "requires", "B", "Nobody wrote this."), "dropped_quote"),
        (relation("A", "requires", "B", ""), "dropped_quote"),
        (relation("A", "requires", "B", "x" * 2000), "dropped_quote"),
    ],
)
def test_a_relation_that_fails_a_check_is_counted_and_not_kept(
    bad: dict[str, str], counter: str
) -> None:
    found = check_reply(reply([bad]), "A requires B. A requires Z. A requires A.")

    assert found.relations == []
    assert getattr(found, counter) == 1


def test_a_quote_is_matched_ignoring_case_spacing_and_punctuation() -> None:
    found = check_reply(
        reply([relation("A", "requires", "B", "a   REQUIRES b")]), "Note: A requires B."
    )

    assert len(found.relations) == 1


def test_an_entity_with_an_unknown_type_is_not_listed() -> None:
    data = {"entities": [{"name": "A", "type": "dragon"}], "relations": []}

    assert check_reply(data, "A").entities == {}


def entity(name: str) -> GraphEntity:
    return GraphEntity(
        id=uuid.uuid4(), build_id=uuid.uuid4(), key=entity_key(name), name=name, type="course"
    )


@pytest.mark.parametrize(
    ("question", "found"),
    [
        ("What does Marine Biology need?", ["Marine Biology"]),
        ("what does MARINE BIOLOGY need", ["Marine Biology"]),
        ("Who is responsible for Rao's course?", []),
        ("Tell me about marine life", []),
        ("Who teaches biology of the marine zone?", ["Marine Biology"]),
        ("What is the canteen menu?", []),
        ("", []),
    ],
)
def test_entities_are_found_by_every_word_of_their_name(question: str, found: list[str]) -> None:
    names = [entity(n) for n in ("Marine Biology", "Introductory Chemistry", "Meera Rao")]

    assert [e.name for e in find_seeds(question, names)] == found


def test_a_cycle_does_not_loop_and_each_entity_is_reached_once() -> None:
    a, b, c = (uuid.uuid4() for _ in range(3))
    graph = nx.MultiDiGraph()
    for source, target in ((a, b), (b, c), (c, a)):
        graph.add_edge(source, target, key=uuid.uuid4())

    assert reach_from(graph, [a]) == {a: 0, b: 1, c: 1}


def test_reach_stops_after_the_allowed_hops() -> None:
    chain = [uuid.uuid4() for _ in range(MAX_HOPS + 3)]
    graph = nx.MultiDiGraph()
    for source, target in itertools.pairwise(chain):
        graph.add_edge(source, target, key=uuid.uuid4())

    reached = reach_from(graph, [chain[0]])

    assert set(reached) == set(chain[: MAX_HOPS + 1])
    assert max(reached.values()) == MAX_HOPS


def test_a_very_connected_entity_cannot_pull_in_the_whole_graph() -> None:
    hub = uuid.uuid4()
    graph = nx.MultiDiGraph()
    for _ in range(MAX_GRAPH_ENTITIES * 3):
        graph.add_edge(hub, uuid.uuid4(), key=uuid.uuid4())

    reached = reach_from(graph, [hub])

    assert len(reached) == MAX_GRAPH_ENTITIES
    assert reached[hub] == 0


def test_an_entity_missing_from_the_graph_is_still_reached_at_distance_zero() -> None:
    lone = uuid.uuid4()

    assert reach_from(nx.MultiDiGraph(), [lone]) == {lone: 0}


def fact(source: uuid.UUID, target: uuid.UUID, page: int) -> GraphRelation:
    return GraphRelation(
        id=uuid.uuid4(),
        build_id=uuid.uuid4(),
        from_entity_id=source,
        to_entity_id=target,
        relation="requires",
        version_id=uuid.uuid4(),
        page=page,
        quote="q",
    )


def test_walked_relationships_are_ordered_nearest_first_and_skip_the_unreached() -> None:
    a, b, c, d = (uuid.uuid4() for _ in range(4))
    first, second, far = fact(a, b, 5), fact(b, c, 1), fact(c, d, 1)
    graph = nx.MultiDiGraph()
    for item in (first, second, far):
        graph.add_edge(item.from_entity_id, item.to_entity_id, key=item.id)
    reach = reach_from(graph, [a])
    by_id = {item.id: item for item in (first, second, far)}

    walked = walked_edges(graph, reach, by_id)

    assert [(item.id, hops) for item, hops in walked] == [(first.id, 1), (second.id, 2)]


def named(name: str) -> GraphEntity:
    return entity(name)


def test_entities_close_enough_to_the_question_are_returned_best_first() -> None:
    entities = [named("Alpha"), named("Beta"), named("Gamma")]
    vectors = [[0.6, 0.8], [1.0, 0.0], [0.0, 1.0]]

    found = closest_entities([1.0, 0.0], entities, vectors, 0.5)

    assert [e.name for e in found] == ["Beta", "Alpha"]


def test_nothing_below_the_threshold_is_returned() -> None:
    assert closest_entities([1.0, 0.0], [named("Alpha")], [[0.0, 1.0]], 0.5) == []


def test_a_tie_is_broken_by_name_so_the_result_never_changes() -> None:
    entities = [named("Zeta"), named("Alpha")]

    found = closest_entities([1.0, 0.0], entities, [[1.0, 0.0], [1.0, 0.0]], 0.5)

    assert [e.name for e in found] == ["Alpha", "Zeta"]


def test_only_a_few_entities_are_returned_however_many_are_close() -> None:
    entities = [named(f"Course {n}") for n in "ABCDEF"]

    found = closest_entities([1.0, 0.0], entities, [[1.0, 0.0]] * 6, 0.1)

    assert len(found) == MAX_MEANING_SEEDS
