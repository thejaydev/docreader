from collections.abc import Iterator
from typing import Any

import pytest

from app.core.errors import OllamaUnavailableError
from app.services.agent import Agent, AgentOutcome, AgentStep
from app.services.prompts import REFUSAL_ANSWER
from tests.fakes.agent import FakeWorkspace, choose, hit, verdict
from tests.support import FakeOllama

QUESTION = "How is salinity measured, and who issues equipment?"
SALINITY = hit(4, "Salinity is measured with a refractometer.")
EQUIPMENT = hit(6, "Equipment is issued by the laboratory assistant.")
BOTH = "A refractometer is used [1]. The laboratory assistant issues equipment [2]."
HALF = "A refractometer is used [1]. I could not find that in your documents for the rest."


def model(choices: list[str], drafts: list[str], verdicts: list[str]) -> FakeOllama:
    ollama = FakeOllama()
    ollama.choices, ollama.drafts, ollama.verdicts = choices, drafts, verdicts
    return ollama


def workspace() -> FakeWorkspace:
    return FakeWorkspace(
        {"salinity": [SALINITY], "equipment": [EQUIPMENT], "again": [SALINITY]},
        {4: "The whole of page four."},
    )


def run(
    ollama: FakeOllama, tools: FakeWorkspace | None = None, seconds: list[float] | None = None
) -> tuple[AgentOutcome, list[AgentStep]]:
    ticks: Iterator[float] = iter(seconds or [])
    after = 500.0 if seconds else 0.0
    agent = Agent(
        ollama,
        model="llama3.2:3b",
        context_tokens=8192,
        time_limit_seconds=120,
        clock=lambda: next(ticks, after),
    )
    steps: list[AgentStep] = []
    events = agent.run(QUESTION, tools or workspace())
    while True:
        try:
            steps.append(next(events))
        except StopIteration as done:
            return done.value, steps


def test_a_supported_first_draft_is_sent_with_its_sources() -> None:
    ollama = model([choose("search", query="salinity")], ["A refractometer [1]."], [verdict(True)])

    outcome, steps = run(ollama)

    assert outcome.answer == "A refractometer [1]."
    assert outcome.hits == [SALINITY]
    assert [(s.number, s.action) for s in steps] == [(1, "search"), (2, "check")]
    assert steps[0].input == "salinity"


def test_a_half_answer_makes_it_search_for_the_rest() -> None:
    tools = workspace()
    ollama = model(
        [choose("search", query="salinity"), choose("search", query="equipment")],
        [HALF, BOTH],
        [verdict(True), verdict(True)],
    )

    outcome, _ = run(ollama, tools)

    assert tools.searched == ["salinity", "equipment"]
    assert (outcome.answer, outcome.hits) == (BOTH, [SALINITY, EQUIPMENT])
    assert QUESTION in ollama.calls[-1]["messages"][-1]["content"]


def test_a_page_can_be_read_whole() -> None:
    ollama = model(
        [choose("read_page", document="handbook.pdf", page=4)], ["Page four [1]."], [verdict(True)]
    )

    outcome, _ = run(ollama)

    assert [(h.page, h.distance) for h in outcome.hits] == [(4, None)]


def test_the_documents_can_be_listed() -> None:
    ollama = model([choose("list_documents")], ["You have handbook.pdf."], [verdict(True)])

    outcome, steps = run(ollama)

    assert outcome.answer == "You have handbook.pdf."
    assert steps[0].action == "list_documents"
    assert "handbook.pdf (6 pages)" in ollama.calls[0]["messages"][-1]["content"]


def test_nothing_supported_within_three_searches_is_a_refusal() -> None:
    queries = ["salinity", "equipment", "again", "a fourth"]
    tools = workspace()
    ollama = model(
        [choose("search", query=query) for query in queries] + ["{}"] * 2,
        [REFUSAL_ANSWER] * 3,
        [],
    )

    outcome, steps = run(ollama, tools)

    assert tools.searched == queries[:3]
    assert (outcome.answer, outcome.hits) == (REFUSAL_ANSWER, [])
    assert steps[-1].action == "stop"


def test_a_supported_half_answer_is_sent_when_the_limit_is_reached() -> None:
    ollama = model([choose("search", query="salinity"), "not json"], [HALF], [verdict(True)])

    outcome, steps = run(ollama)

    assert outcome.answer == HALF
    assert (steps[-1].action, steps[-1].result) == ("stop", "unreadable choice")


@pytest.mark.parametrize("reply", ["no", '{"supported": "yes"}', "{}", "[true]"])
def test_an_unreadable_check_does_not_support_the_draft(reply: str) -> None:
    ollama = model([choose("search", query="salinity"), "stop"], ["A guess [1]."], [reply])

    outcome, _ = run(ollama)

    assert outcome.answer == REFUSAL_ANSWER


@pytest.mark.parametrize(
    "bad",
    [
        choose("delete_everything"),
        choose("search"),
        choose("search", query="   "),
        choose("search", query="x" * 501),
        choose("read_page", document="another.pdf", page=1),
        choose("read_page", document="handbook.pdf", page=99),
        choose("read_page", document="handbook.pdf", page="four"),
    ],
)
def test_a_bad_choice_is_rejected_and_it_carries_on(bad: str) -> None:
    ollama = model(
        [bad, choose("search", query="salinity")], ["A refractometer [1]."], [verdict(True)]
    )

    outcome, steps = run(ollama)

    assert steps[0].result.startswith("rejected")
    assert outcome.answer == "A refractometer [1]."


def test_repeating_a_call_twice_stops_the_loop() -> None:
    tools = workspace()
    again = choose("search", query="salinity")
    ollama = model([again, again, again, again], [REFUSAL_ANSWER], [])

    outcome, steps = run(ollama, tools)

    assert tools.searched == ["salinity"]
    assert outcome.answer == REFUSAL_ANSWER
    assert [s.result for s in steps][-1] == "repeated call"


def test_the_time_limit_stops_the_loop() -> None:
    tools = workspace()
    ollama = model([choose("search", query="salinity")], [REFUSAL_ANSWER], [])

    outcome, steps = run(ollama, tools, seconds=[0.0] * 5)

    assert outcome.answer == REFUSAL_ANSWER
    assert steps[-1].result == "time limit"


def test_passages_found_twice_appear_once() -> None:
    tools = FakeWorkspace({"salinity": [SALINITY], "again": [SALINITY, EQUIPMENT]})
    ollama = model(
        [choose("search", query="salinity"), choose("search", query="again")],
        [HALF, BOTH],
        [verdict(True), verdict(True)],
    )

    outcome, steps = run(ollama, tools)

    assert outcome.hits == [SALINITY, EQUIPMENT]
    assert "1 new passages" in [step.result for step in steps]


def test_evidence_is_given_to_the_check_as_material() -> None:
    ollama = model([choose("search", query="salinity")], ["A refractometer [1]."], [verdict(True)])

    run(ollama)

    assert "<evidence>" in ollama.json_calls[-1][-1]["content"]


def test_an_unreachable_model_is_not_hidden() -> None:
    with pytest.raises(OllamaUnavailableError):
        run(model([], [], []))


def test_the_check_sees_the_answer_without_citation_numbers() -> None:
    ollama = model([choose("search", query="salinity")], ["A refractometer [1]."], [verdict(True)])

    run(ollama)

    assert ollama.json_calls[-1][-1]["content"].endswith("Answer: A refractometer.")


def asked_to_choose(ollama: FakeOllama, turn: int) -> str:
    choices = [call for call in ollama.json_calls if "research step" in call[0]["content"]]
    return choices[turn][-1]["content"]


def test_each_turn_sees_the_earlier_thought_action_and_observation() -> None:
    first = choose("search", thought="I need the method.", query="salinity")
    ollama = model(
        [first, choose("search", query="equipment")],
        ["A guess [1].", BOTH],
        [verdict(False), verdict(True)],
    )

    run(ollama)

    seen = asked_to_choose(ollama, 1)
    assert "Thought: I need the method." in seen
    assert 'Action: search {"query": "salinity"}' in seen
    assert "Observation: 1 new passages; draft rejected" in seen


def test_a_half_answer_s_missing_part_is_observed() -> None:
    ollama = model(
        [choose("search", query="salinity"), choose("search", query="equipment")],
        [HALF, BOTH],
        [verdict(True), verdict(True)],
    )

    run(ollama)

    assert "I could not find that in your documents for the rest." in asked_to_choose(ollama, 1)


def test_a_repeat_is_observed_so_it_can_try_something_else() -> None:
    again = choose("search", query="salinity")
    ollama = model(
        [again, again, choose("search", query="equipment")],
        [REFUSAL_ANSWER, BOTH],
        [verdict(True)],
    )

    outcome, _ = run(ollama)

    assert "already done" in asked_to_choose(ollama, 2)
    assert outcome.answer == BOTH


def test_thoughts_are_not_kept_in_the_steps() -> None:
    first = choose("search", thought="A private note.", query="salinity")
    ollama = model([first], ["A refractometer [1]."], [verdict(True)])

    _, steps = run(ollama)

    assert "private" not in str(steps)


def test_the_check_is_not_asked_about_what_was_not_found() -> None:
    ollama = model([choose("search", query="salinity"), "stop"], [HALF], [verdict(True)])

    run(ollama)

    assert ollama.json_calls[1][-1]["content"].endswith("Answer: A refractometer is used.")


def test_a_step_s_time_includes_choosing_it() -> None:
    now = [0.0]

    class SlowToChoose(FakeOllama):
        def chat_json(self, *args: Any, **kwargs: Any) -> str:
            now[0] += 2.0
            return super().chat_json(*args, **kwargs)

    ollama = SlowToChoose()
    ollama.choices = [choose("search", query="salinity")]
    ollama.drafts, ollama.verdicts = ["A refractometer [1]."], [verdict(True)]
    agent = Agent(
        ollama,
        model="llama3.2:3b",
        context_tokens=8192,
        time_limit_seconds=120,
        clock=lambda: now[0],
    )

    seconds = [step.seconds for step in agent.run(QUESTION, workspace())]

    assert seconds == [2.0, 2.0]
