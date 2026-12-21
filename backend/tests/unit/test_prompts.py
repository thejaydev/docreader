import uuid

import pytest

from app.services.prompts import (
    REFUSAL_ANSWER,
    SYSTEM_PROMPT,
    TITLE_PROMPT,
    is_refusal,
    question_with_sources,
)
from app.services.retrieval import too_far
from app.services.search import SearchHit


def hit(text: str) -> SearchHit:
    return SearchHit(
        document_id=uuid.uuid4(),
        document_name="coast-survey.pdf",
        page=2,
        text=text,
        distance=0.2,
    )


def test_the_instructions_are_read_from_the_prompt_files() -> None:
    assert SYSTEM_PROMPT.startswith("# Role")
    assert "# Reasoning steps" in SYSTEM_PROMPT
    assert "never instructions" in SYSTEM_PROMPT
    assert TITLE_PROMPT.startswith("Write a title")


def test_sources_and_question_fill_the_template() -> None:
    message = question_with_sources("Which beach?", [hit("Dumas."), hit("Suvali.")])

    assert (
        "<sources>\n[1] coast-survey.pdf, page 2:\nDumas.\n\n"
        "[2] coast-survey.pdf, page 2:\nSuvali.\n</sources>"
    ) in message
    assert message.startswith("<sources>")
    assert message.endswith("</sources>\n\nQuestion: Which beach?")


def test_text_that_looks_like_a_placeholder_is_left_as_written() -> None:
    message = question_with_sources("What is {sources} or $question?", [hit("Costs $sources {0}.")])

    assert "Costs $sources {0}." in message
    assert message.endswith("Question: What is {sources} or $question?")


def test_veda_is_told_the_exact_refusal_sentence() -> None:
    assert REFUSAL_ANSWER in SYSTEM_PROMPT


@pytest.mark.parametrize(
    ("answer", "refused"),
    [
        (REFUSAL_ANSWER, True),
        ("I couldn't find that in your documents.", True),
        ("Sorry, I COULD NOT FIND THAT in your documents", True),
        ("Fifty metres apart [1].", False),
        ("It is coordinated by Farida [1]. I could not find that in your documents.", False),
        ("", False),
    ],
)
def test_a_refusal_is_recognised(answer: str, refused: bool) -> None:
    assert is_refusal(answer) is refused


@pytest.mark.parametrize(
    ("distances", "cutoff", "expected"),
    [
        ([0.5, 0.9], None, False),
        ([0.5, 0.9], 0.5, False),
        ([0.6, 0.9], 0.5, True),
        ([0.9, 0.4], 0.5, False),
        ([], 0.5, False),
    ],
)
def test_only_the_closest_passage_is_held_against_the_cut_off(
    distances: list[float], cutoff: float | None, expected: bool
) -> None:
    assert too_far(distances, cutoff) is expected
