"""Stands in for RAGAS: no model, fixed scores."""

from app.core.errors import OllamaUnavailableError
from app.evaluation.judge import METRICS, JudgeSample


class FakeJudge:
    model = "qwen2.5:7b"

    def __init__(self) -> None:
        self.available = True
        self.unreachable = False
        self.failing: set[str] = set()
        self.samples: list[JudgeSample] = []

    def ready(self) -> bool:
        return self.available

    def score(self, sample: JudgeSample) -> dict[str, float | None]:
        if self.unreachable:
            raise OllamaUnavailableError("The judge model stopped answering.")
        self.samples.append(sample)
        return {name: None if name in self.failing else 0.5 for name in METRICS}
