"""The built-in sets together with the ones made from uploaded PDFs."""

import hashlib
import json
import uuid
from collections.abc import Callable, Mapping
from datetime import datetime
from pathlib import Path, PurePath
from typing import Any

from app.evaluation import constants as limits
from app.evaluation.constants import ACTIVE_STATES
from app.evaluation.datasets import Case, Dataset
from app.evaluation.errors import (
    CaseNotFoundError,
    DatasetNotFoundError,
    EmptySetError,
    NoTextError,
    PageWithoutTextError,
    QuestionLimitError,
    QuestionPagesError,
    RunInProgressError,
    SetLimitError,
    SetLockedError,
)
from app.evaluation.models import EvalDataset
from app.evaluation.repository import EvalStore
from app.providers.pdf import read_pages

UPLOADED_CATEGORY = "uploaded"


class QuestionSetService:
    def __init__(
        self,
        store: EvalStore,
        builtin: Mapping[str, Dataset],
        *,
        folder: Path,
        clock: Callable[[], datetime],
        max_pages: int,
    ) -> None:
        self._store = store
        self._builtin = builtin
        self._folder = folder
        self._clock = clock
        self._max_pages = max_pages

    def all(self) -> list[Dataset]:
        uploaded = [self._as_dataset(row) for row in self._store.list_datasets()]
        return [*self._builtin.values(), *uploaded]

    def get(self, set_id: str) -> Dataset:
        if set_id in self._builtin:
            return self._builtin[set_id]
        return self._as_dataset(self._row(set_id))

    def upload(self, *, title: str, file_name: str, content: bytes) -> Dataset:
        pages = read_pages(content, self._max_pages)
        text_pages = [number for number, text in enumerate(pages, start=1) if text]
        if not text_pages:
            raise NoTextError()
        if len(self._store.list_datasets()) >= limits.MAX_UPLOADED_SETS:
            raise SetLimitError()
        set_id = uuid.uuid4()
        # The stored name is ours; the uploaded one is only ever a title.
        fallback = PurePath(file_name).stem.strip() or "Uploaded document"
        row = EvalDataset(
            id=set_id,
            title=(title.strip() or fallback)[: limits.MAX_TITLE_LENGTH],
            pdf_hash=hashlib.sha256(content).hexdigest(),
            page_count=len(pages),
            text_pages=text_pages,
            approved=False,
            cases=[],
            next_case_number=1,
            created_at=self._clock(),
        )
        self._folder.mkdir(parents=True, exist_ok=True)
        self._pdf(set_id).write_bytes(content)
        try:
            self._store.save_dataset(row)
        except Exception:
            self._pdf(set_id).unlink(missing_ok=True)
            raise
        return self._as_dataset(row)

    def add_case(
        self,
        set_id: str,
        *,
        question: str,
        reference: str,
        pages: list[int],
        unanswerable: bool = False,
    ) -> Case:
        row = self._draft(set_id)
        if len(row.cases) >= limits.MAX_QUESTIONS_PER_SET:
            raise QuestionLimitError()
        case = self._case(
            row,
            {
                "id": f"q{row.next_case_number:02d}",
                "question": question,
                "reference": reference,
                "reference_pages": pages,
                "unanswerable": unanswerable,
            },
        )
        row.cases = [*row.cases, case.model_dump()]
        row.next_case_number += 1
        self._store.save_dataset(row)
        return case

    def update_case(self, set_id: str, case_id: str, changes: dict[str, Any]) -> Case:
        row = self._draft(set_id)
        current = self._stored_case(row, case_id)
        case = self._case(row, {**current, **changes})
        row.cases = [case.model_dump() if c["id"] == case_id else c for c in row.cases]
        self._store.save_dataset(row)
        return case

    def delete_case(self, set_id: str, case_id: str) -> None:
        row = self._draft(set_id)
        self._stored_case(row, case_id)
        row.cases = [c for c in row.cases if c["id"] != case_id]
        self._store.save_dataset(row)

    def approve(self, set_id: str) -> Dataset:
        row = self._draft(set_id)
        if not row.cases:
            raise EmptySetError()
        row.approved = True
        self._store.save_dataset(row)
        return self._as_dataset(row)

    def delete(self, set_id: str) -> None:
        """Past runs keep their questions and results; only the set and its PDF go."""
        if set_id in self._builtin:
            raise SetLockedError()
        row = self._row(set_id)
        if any(
            run.dataset_id == set_id and run.state in ACTIVE_STATES
            for run in self._store.list_runs(1)
        ):
            raise RunInProgressError()
        self._store.delete_dataset(row.id)
        self._pdf(row.id).unlink(missing_ok=True)

    def _row(self, set_id: str) -> EvalDataset:
        try:
            row = self._store.get_dataset(uuid.UUID(set_id))
        except ValueError:
            row = None
        if row is None:
            raise DatasetNotFoundError(f"No set {set_id}.")
        return row

    def _draft(self, set_id: str) -> EvalDataset:
        if set_id in self._builtin:
            raise SetLockedError()
        row = self._row(set_id)
        if row.approved:
            raise SetLockedError()
        return row

    def _stored_case(self, row: EvalDataset, case_id: str) -> dict[str, Any]:
        for case in row.cases:
            if case["id"] == case_id:
                return case
        raise CaseNotFoundError(f"No question {case_id} in set {row.id}.")

    def _case(self, row: EvalDataset, fields: dict[str, Any]) -> Case:
        pages = sorted(set(fields["reference_pages"]))
        unanswerable = bool(fields.get("unanswerable"))
        if unanswerable == bool(pages):
            raise QuestionPagesError()
        if not set(pages) <= set(row.text_pages):
            raise PageWithoutTextError()
        return Case(
            id=fields["id"],
            question=fields["question"],
            reference=fields["reference"],
            reference_pages=pages,
            unanswerable=unanswerable,
            category=UPLOADED_CATEGORY,
        )

    def _pdf(self, set_id: uuid.UUID) -> Path:
        return self._folder / f"{set_id}.pdf"

    def _as_dataset(self, row: EvalDataset) -> Dataset:
        content = row.pdf_hash + json.dumps(row.cases, sort_keys=True)
        return Dataset(
            id=str(row.id),
            title=row.title,
            description=f"Uploaded PDF, {row.page_count} pages.",
            cases=tuple(Case.model_validate(case) for case in row.cases),
            pdf_path=self._pdf(row.id),
            content_hash=hashlib.sha256(content.encode()).hexdigest(),
            page_count=row.page_count,
            approved=row.approved,
            builtin=False,
        )
