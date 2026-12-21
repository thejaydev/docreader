"""In-memory stand-in for the evaluation tables."""

import uuid

from app.evaluation.constants import ACTIVE_STATES, RunState
from app.evaluation.errors import RunInProgressError
from app.evaluation.models import EvalDataset, EvalResult, EvalRun


class InMemoryEvalStore:
    def __init__(self) -> None:
        self.runs: dict[uuid.UUID, EvalRun] = {}
        self.results: dict[uuid.UUID, list[EvalResult]] = {}
        self.datasets: dict[uuid.UUID, EvalDataset] = {}

    def add_run(self, run: EvalRun) -> None:
        if any(other.state in ACTIVE_STATES for other in self.runs.values()):
            raise RunInProgressError()
        self.runs[run.id] = run

    def get_run(self, run_id: uuid.UUID) -> EvalRun | None:
        return self.runs.get(run_id)

    def list_runs(self, limit: int) -> list[EvalRun]:
        newest = sorted(self.runs.values(), key=lambda run: run.created_at, reverse=True)
        return newest[:limit]

    def runs_in(self, state: RunState) -> list[EvalRun]:
        return [run for run in self.runs.values() if run.state == state]

    def save_run(self, run: EvalRun) -> None:
        self.runs[run.id] = run

    def add_result(self, result: EvalResult) -> None:
        self.results.setdefault(result.run_id, []).append(result)

    def save_result(self, result: EvalResult) -> None:
        pass

    def results_of(self, run_id: uuid.UUID) -> list[EvalResult]:
        return sorted(self.results.get(run_id, []), key=lambda result: result.position)

    def save_dataset(self, dataset: EvalDataset) -> None:
        self.datasets[dataset.id] = dataset

    def get_dataset(self, dataset_id: uuid.UUID) -> EvalDataset | None:
        return self.datasets.get(dataset_id)

    def list_datasets(self) -> list[EvalDataset]:
        return sorted(self.datasets.values(), key=lambda d: d.created_at, reverse=True)

    def delete_dataset(self, dataset_id: uuid.UUID) -> None:
        self.datasets.pop(dataset_id, None)

    def close(self) -> None:
        pass
