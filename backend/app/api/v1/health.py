from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.dependencies import (
    DatabaseDep,
    OllamaDep,
    SettingsDep,
    VectorStoreDep,
    current_user,
)
from app.schemas.health import LiveResponse, ReadyResponse
from app.services.readiness import run_readiness_checks

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=LiveResponse)
def live() -> LiveResponse:
    """Report that the process is up; checks no dependencies."""
    return LiveResponse(status="ok")


@router.get(
    "/ready",
    response_model=ReadyResponse,
    responses={503: {"model": ReadyResponse}},
    dependencies=[Depends(current_user)],
)
def ready(
    settings: SettingsDep,
    ollama: OllamaDep,
    database: DatabaseDep,
    vector_store: VectorStoreDep,
) -> JSONResponse:
    """Check storage, databases, embedding cache, Ollama and both chat models; 503 if not ready."""
    report = run_readiness_checks(settings, ollama, database, vector_store)
    status_code = 503 if report.status == "not_ready" else 200
    return JSONResponse(report.model_dump(mode="json", exclude_none=True), status_code=status_code)
