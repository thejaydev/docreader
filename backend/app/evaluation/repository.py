import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Protocol

from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError, InterfaceError, OperationalError
from sqlalchemy.orm import Session

from app.core.errors import DatabaseUnavailableError
from app.evaluation.constants import ACTIVE_STATES, RunState
from app.evaluation.errors import RunInProgressError
from app.evaluation.models import EvalDataset, EvalResult, EvalRun


class EvalStore(Protocol):
    """Each call is its own transaction."""

    def save_dataset(self, dataset: EvalDataset) -> None: ...

    def get_dataset(self, dataset_id: uuid.UUID) -> EvalDataset | None: ...

    def list_datasets(self) -> list[EvalDataset]: ...

    def delete_dataset(self, dataset_id: uuid.UUID) -> None: ...

    def add_run(self, run: EvalRun) -> None: ...

    def get_run(self, run_id: uuid.UUID) -> EvalRun | None: ...

    def list_runs(self, limit: int) -> list[EvalRun]: ...

    def runs_in(self, state: RunState) -> list[EvalRun]: ...

    def save_run(self, run: EvalRun) -> None: ...

    def add_result(self, result: EvalResult) -> None: ...

    def save_result(self, result: EvalResult) -> None: ...

    def results_of(self, run_id: uuid.UUID) -> list[EvalResult]: ...


class SqlEvalStore:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def save_dataset(self, dataset: EvalDataset) -> None:
        with self._session() as session:
            session.merge(dataset)
            session.commit()

    def get_dataset(self, dataset_id: uuid.UUID) -> EvalDataset | None:
        with self._session() as session:
            return session.get(EvalDataset, dataset_id)

    def list_datasets(self) -> list[EvalDataset]:
        statement = select(EvalDataset).order_by(EvalDataset.created_at.desc())
        with self._session() as session:
            return list(session.scalars(statement))

    def delete_dataset(self, dataset_id: uuid.UUID) -> None:
        with self._session() as session:
            dataset = session.get(EvalDataset, dataset_id)
            if dataset is not None:
                session.delete(dataset)
                session.commit()

    def add_run(self, run: EvalRun) -> None:
        run.active = True
        try:
            with self._session() as session:
                session.add(run)
                session.commit()
        except IntegrityError as error:
            raise RunInProgressError() from error

    def get_run(self, run_id: uuid.UUID) -> EvalRun | None:
        with self._session() as session:
            return session.get(EvalRun, run_id)

    def list_runs(self, limit: int) -> list[EvalRun]:
        statement = select(EvalRun).order_by(EvalRun.created_at.desc()).limit(limit)
        with self._session() as session:
            return list(session.scalars(statement))

    def runs_in(self, state: RunState) -> list[EvalRun]:
        with self._session() as session:
            return list(session.scalars(select(EvalRun).where(EvalRun.state == state.value)))

    def save_run(self, run: EvalRun) -> None:
        run.active = True if run.state in ACTIVE_STATES else None
        with self._session() as session:
            session.merge(run)
            session.commit()

    def add_result(self, result: EvalResult) -> None:
        with self._session() as session:
            session.add(result)
            session.commit()

    def save_result(self, result: EvalResult) -> None:
        with self._session() as session:
            session.merge(result)
            session.commit()

    def results_of(self, run_id: uuid.UUID) -> list[EvalResult]:
        statement = (
            select(EvalResult).where(EvalResult.run_id == run_id).order_by(EvalResult.position)
        )
        with self._session() as session:
            return list(session.scalars(statement))

    @contextmanager
    def _session(self) -> Iterator[Session]:
        try:
            with Session(self._engine, expire_on_commit=False) as session:
                yield session
        except (OperationalError, InterfaceError) as error:
            raise DatabaseUnavailableError("The database could not be reached.") from error
