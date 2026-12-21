"""Admin-only evaluation routes."""

import uuid
from typing import Annotated, cast

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile

from app.api.dependencies import SettingsDep, limit_api_calls, limit_uploads, require_admin
from app.core.errors import RequestTooLargeError
from app.evaluation.constants import MAX_TITLE_LENGTH
from app.evaluation.datasets import Dataset
from app.evaluation.errors import EvaluationUnavailableError
from app.evaluation.question_sets import QuestionSetService
from app.evaluation.runner import RunService, ScoredRun
from app.evaluation.schemas import (
    CaseChanges,
    CaseRequest,
    CaseResponse,
    DatasetDetailResponse,
    DatasetList,
    DatasetResponse,
    ResultDetailResponse,
    ResultSummary,
    RunDetailResponse,
    RunList,
    RunResponse,
    StartRunRequest,
)

router = APIRouter(
    prefix="/api/v1/evaluation",
    tags=["evaluation"],
    dependencies=[Depends(require_admin), Depends(limit_api_calls)],
)


def get_run_service(request: Request) -> RunService:
    service = getattr(request.app.state, "evaluation_service", None)
    if service is None:
        raise EvaluationUnavailableError()
    return cast(RunService, service)


Runs = Annotated[RunService, Depends(get_run_service)]


def get_question_sets(runs: Runs) -> QuestionSetService:
    return runs.sets


Sets = Annotated[QuestionSetService, Depends(get_question_sets)]


def _summary(dataset: Dataset) -> DatasetResponse:
    return DatasetResponse(
        id=dataset.id,
        title=dataset.title,
        description=dataset.description,
        question_count=len(dataset.cases),
        page_count=dataset.page_count,
        approved=dataset.approved,
        builtin=dataset.builtin,
    )


def _detail(dataset: Dataset) -> DatasetDetailResponse:
    return DatasetDetailResponse(
        **_summary(dataset).model_dump(),
        cases=[CaseResponse.model_validate(case) for case in dataset.cases],
    )


def _run(scored: ScoredRun) -> RunResponse:
    computed = {"scores", "answers", "ragas", "refusals", "mean_steps"}
    fields = {
        name: getattr(scored.run, name) for name in RunResponse.model_fields if name not in computed
    }
    return RunResponse.model_validate(
        {**fields, **{name: getattr(scored, name) for name in computed}}, from_attributes=True
    )


@router.get("/datasets", response_model=DatasetList)
def list_datasets(sets: Sets) -> DatasetList:
    """The built-in question sets, then uploaded ones, newest first."""
    return DatasetList(items=[_summary(dataset) for dataset in sets.all()])


@router.post(
    "/datasets",
    response_model=DatasetDetailResponse,
    status_code=201,
    dependencies=[Depends(limit_uploads)],
)
def upload_dataset(
    sets: Sets,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(max_length=MAX_TITLE_LENGTH)] = "",
) -> DatasetDetailResponse:
    """Upload a PDF as a new draft set with no questions yet."""
    content = file.file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise RequestTooLargeError(settings.max_upload_bytes)
    return _detail(sets.upload(title=title, file_name=file.filename or "", content=content))


@router.get("/datasets/{dataset_id}", response_model=DatasetDetailResponse)
def get_dataset(dataset_id: str, sets: Sets) -> DatasetDetailResponse:
    """A set with its questions, expected answers and answer pages."""
    return _detail(sets.get(dataset_id))


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: str, sets: Sets) -> None:
    """Delete an uploaded set and its PDF. Past results are kept."""
    sets.delete(dataset_id)


@router.post("/datasets/{dataset_id}/cases", response_model=CaseResponse, status_code=201)
def add_case(dataset_id: str, body: CaseRequest, sets: Sets) -> CaseResponse:
    """Add a question to a draft set."""
    case = sets.add_case(
        dataset_id,
        question=body.question,
        reference=body.reference,
        pages=body.reference_pages,
        unanswerable=body.unanswerable,
    )
    return CaseResponse.model_validate(case)


@router.patch("/datasets/{dataset_id}/cases/{case_id}", response_model=CaseResponse)
def update_case(dataset_id: str, case_id: str, body: CaseChanges, sets: Sets) -> CaseResponse:
    """Change parts of a question in a draft set."""
    changes = body.model_dump(exclude_none=True)
    return CaseResponse.model_validate(sets.update_case(dataset_id, case_id, changes))


@router.delete("/datasets/{dataset_id}/cases/{case_id}", status_code=204)
def delete_case(dataset_id: str, case_id: str, sets: Sets) -> None:
    """Remove a question from a draft set."""
    sets.delete_case(dataset_id, case_id)


@router.post("/datasets/{dataset_id}/approve", response_model=DatasetDetailResponse)
def approve_dataset(dataset_id: str, sets: Sets) -> DatasetDetailResponse:
    """Lock a reviewed set so it can be run."""
    return _detail(sets.approve(dataset_id))


@router.post("/runs", response_model=RunResponse, status_code=202)
def start_run(body: StartRunRequest, request: Request, runs: Runs) -> RunResponse:
    """Queue a run, with or without generated answers. Only one run may be unfinished at a time."""
    run = runs.start(**body.model_dump())
    request.app.state.evaluation_worker.wake()
    return _run(ScoredRun(run, None, None, None, None))


@router.get("/runs", response_model=RunList)
def list_runs(runs: Runs) -> RunList:
    """The latest runs with their average scores, newest first."""
    return RunList(items=[_run(scored) for scored in runs.list_runs()])


@router.get("/runs/{run_id}", response_model=RunDetailResponse)
def get_run(run_id: uuid.UUID, runs: Runs) -> RunDetailResponse:
    """Progress, average scores and the score of every question so far."""
    scored = runs.get(run_id)
    return RunDetailResponse(
        **_run(scored).model_dump(),
        cases=[ResultSummary.model_validate(result) for result in runs.results(run_id)],
    )


@router.get("/runs/{run_id}/cases/{case_id}", response_model=ResultDetailResponse)
def get_result(run_id: uuid.UUID, case_id: str, runs: Runs) -> ResultDetailResponse:
    """One question: the expected pages and the passages that were retrieved."""
    return ResultDetailResponse.model_validate(runs.result(run_id, case_id), from_attributes=True)


@router.post("/runs/{run_id}/cancel", response_model=RunResponse)
def cancel_run(run_id: uuid.UUID, runs: Runs) -> RunResponse:
    """Stop a queued or running run; scores already made are kept."""
    return _run(runs.cancel(run_id))
