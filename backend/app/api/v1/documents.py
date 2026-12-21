import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile

from app.api.dependencies import (
    AgentServiceDep,
    CurrentUser,
    DocumentServiceDep,
    GraphSearchServiceDep,
    JobRunnerDep,
    LimitersDep,
    SearchServiceDep,
    SettingsDep,
    enforce,
    limit_api_calls,
    limit_uploads,
)
from app.constants import projects as limits
from app.constants.projects import Strategy
from app.core.errors import (
    AnswerModelUnavailableError,
    OllamaUnavailableError,
    RequestTooLargeError,
)
from app.schemas.agent import StepResponse
from app.schemas.common import CursorPage
from app.schemas.documents import (
    DocumentDetailResponse,
    DocumentResponse,
    IndexingResponse,
    IndexRequest,
    IndexVersionResponse,
    JobResponse,
    ProjectDocumentResponse,
    SearchHitResponse,
    SearchRequest,
    SearchResponse,
    UploadLimitsResponse,
)
from app.schemas.graph import GraphEdgeResponse, GraphNodeResponse, GraphTraceResponse
from app.services.documents import DocumentView

router = APIRouter(tags=["documents"], dependencies=[Depends(limit_api_calls)])

PageLimit = Annotated[int, Query(ge=1, le=limits.MAX_PAGE_SIZE)]
PageCursor = Annotated[str | None, Query(max_length=limits.MAX_CURSOR_LENGTH)]


def _response(view: DocumentView) -> DocumentResponse:
    document = view.document
    return DocumentResponse(
        id=document.id,
        name=document.original_name,
        size_bytes=document.size_bytes,
        page_count=document.page_count,
        created_at=document.created_at,
        status=view.status,
        error_code=view.error_code,
        job_id=view.job_id,
        indexed_pages=view.indexed_pages,
    )


@router.post(
    "/documents",
    response_model=IndexingResponse,
    status_code=202,
    dependencies=[Depends(limit_uploads)],
)
def upload_document(
    user: CurrentUser,
    documents: DocumentServiceDep,
    runner: JobRunnerDep,
    settings: SettingsDep,
    file: Annotated[UploadFile, File()],
    project_id: Annotated[uuid.UUID | None, Form()] = None,
) -> IndexingResponse:
    """Upload a PDF, optionally into a project, and index it in the background."""
    max_bytes = settings.max_upload_bytes
    content = file.file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise RequestTooLargeError(max_bytes)
    view, job = documents.upload(
        owner_id=user.id, name=file.filename or "", content=content, project_id=project_id
    )
    runner.wake()
    return IndexingResponse(
        document=_response(view), job=JobResponse.model_validate(job) if job else None
    )


@router.get("/documents", response_model=CursorPage[DocumentResponse])
def list_documents(
    user: CurrentUser,
    documents: DocumentServiceDep,
    limit: PageLimit = limits.DEFAULT_PAGE_SIZE,
    cursor: PageCursor = None,
) -> CursorPage[DocumentResponse]:
    """My documents, newest first."""
    views, next_cursor = documents.list_documents(owner_id=user.id, limit=limit, cursor=cursor)
    return CursorPage[DocumentResponse](
        items=[_response(view) for view in views], next_cursor=next_cursor
    )


@router.get("/documents/limits", response_model=UploadLimitsResponse)
def upload_limits(user: CurrentUser, settings: SettingsDep) -> UploadLimitsResponse:
    """What an upload may be, so the screen can warn before sending a file."""
    return UploadLimitsResponse(max_upload_mb=settings.max_upload_mb)


@router.get("/documents/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: uuid.UUID, user: CurrentUser, documents: DocumentServiceDep
) -> DocumentDetailResponse:
    """One document with every way it has been indexed."""
    view, versions = documents.get_document(owner_id=user.id, document_id=document_id)
    return DocumentDetailResponse(
        **_response(view).model_dump(),
        index_versions=[IndexVersionResponse.model_validate(v) for v in versions],
    )


@router.delete("/documents/{document_id}", status_code=204, response_class=Response)
def delete_document(
    document_id: uuid.UUID, user: CurrentUser, documents: DocumentServiceDep
) -> None:
    """Delete a document, its file and its chunks."""
    documents.delete_document(owner_id=user.id, document_id=document_id)


@router.post("/documents/{document_id}/index", response_model=IndexingResponse, status_code=202)
def index_document(
    document_id: uuid.UUID,
    body: IndexRequest,
    user: CurrentUser,
    documents: DocumentServiceDep,
    runner: JobRunnerDep,
) -> IndexingResponse:
    """Index a document with a project's current chunking."""
    view, job = documents.request_index(
        owner_id=user.id, document_id=document_id, project_id=body.project_id
    )
    runner.wake()
    return IndexingResponse(
        document=_response(view), job=JobResponse.model_validate(job) if job else None
    )


@router.get("/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: uuid.UUID, user: CurrentUser, documents: DocumentServiceDep) -> JobResponse:
    """How far an indexing job has got."""
    return JobResponse.model_validate(documents.get_job(owner_id=user.id, job_id=job_id))


@router.get("/projects/{project_id}/documents", response_model=CursorPage[ProjectDocumentResponse])
def list_project_documents(
    project_id: uuid.UUID,
    user: CurrentUser,
    documents: DocumentServiceDep,
    limit: PageLimit = limits.DEFAULT_PAGE_SIZE,
    cursor: PageCursor = None,
) -> CursorPage[ProjectDocumentResponse]:
    """A project's documents and whether each is indexed with its current settings."""
    items, next_cursor = documents.list_project_documents(
        owner_id=user.id, project_id=project_id, limit=limit, cursor=cursor
    )
    return CursorPage[ProjectDocumentResponse](
        items=[
            ProjectDocumentResponse(**_response(view).model_dump(), index_status=status)
            for view, status in items
        ],
        next_cursor=next_cursor,
    )


@router.post(
    "/projects/{project_id}/documents/{document_id}", status_code=204, response_class=Response
)
def add_to_project(
    project_id: uuid.UUID,
    document_id: uuid.UUID,
    user: CurrentUser,
    documents: DocumentServiceDep,
) -> None:
    """Put an existing document in a project."""
    documents.add_to_project(owner_id=user.id, project_id=project_id, document_id=document_id)


@router.delete(
    "/projects/{project_id}/documents/{document_id}", status_code=204, response_class=Response
)
def remove_from_project(
    project_id: uuid.UUID,
    document_id: uuid.UUID,
    user: CurrentUser,
    documents: DocumentServiceDep,
) -> None:
    """Take a document out of a project without deleting it."""
    documents.remove_from_project(owner_id=user.id, project_id=project_id, document_id=document_id)


@router.post("/projects/{project_id}/search", response_model=SearchResponse)
def search_project(
    project_id: uuid.UUID,
    body: SearchRequest,
    user: CurrentUser,
    search: SearchServiceDep,
    agent: AgentServiceDep,
    graph: GraphSearchServiceDep,
    limiters: LimitersDep,
) -> SearchResponse:
    """The chunks a question would retrieve from this project; no answer is generated."""
    strategy = search.strategy_of(user.id, project_id, body.strategy)
    if strategy == Strategy.GRAPH:
        found = graph.search(owner_id=user.id, project_id=project_id, question=body.query)
        return SearchResponse(
            results=[SearchHitResponse.model_validate(hit) for hit in found.hits],
            graph=GraphTraceResponse(
                seeds=found.seeds,
                nodes=[GraphNodeResponse.model_validate(n) for n in found.nodes],
                edges=[GraphEdgeResponse.model_validate(e) for e in found.edges],
            ),
        )
    if strategy != Strategy.AGENTIC:
        hits = search.search(
            owner_id=user.id,
            project_id=project_id,
            query=body.query,
            top_k=body.top_k,
            strategy=strategy,
        )
        return SearchResponse(results=[SearchHitResponse.model_validate(hit) for hit in hits])
    # Every agentic search costs model runs, so it shares the allowance for questions.
    enforce(limiters.message_by_user.hit(str(user.id)))
    if not agent.has_sources(user.id, project_id):
        return SearchResponse(results=[])
    try:
        gathered, steps = agent.gather(
            owner_id=user.id, project_id=project_id, question=body.query, top_k=body.top_k
        )
    except OllamaUnavailableError as error:
        raise AnswerModelUnavailableError(str(error)) from error
    return SearchResponse(
        results=[SearchHitResponse.model_validate(hit) for hit in gathered],
        steps=[StepResponse.model_validate(step) for step in steps],
    )
