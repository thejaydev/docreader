"""What the runner needs from a judge; `ragas_provider` is the real one."""

from dataclasses import dataclass
from typing import Protocol

# Higher is better for all of them except noise sensitivity.
METRICS = (
    "context_precision",
    "context_recall",
    "context_entity_recall",
    "noise_sensitivity",
    "faithfulness",
    "response_relevancy",
    "answer_correctness",
)


@dataclass(frozen=True)
class JudgeSample:
    question: str
    answer: str
    reference: str
    contexts: list[str]


class Judge(Protocol):
    model: str

    def ready(self) -> bool: ...

    def score(self, sample: JudgeSample) -> dict[str, float | None]:
        """Every metric in METRICS; None where the judge gave no usable score."""
        ...
