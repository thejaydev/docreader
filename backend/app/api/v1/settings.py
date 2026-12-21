from dataclasses import asdict

from fastapi import APIRouter, Depends

from app.api.dependencies import CurrentUser, ProjectServiceDep, limit_api_calls
from app.constants import projects as limits
from app.schemas.projects import (
    IntegerRange,
    NumberRange,
    OverlapRange,
    SettingDefaultsResponse,
    SettingLimits,
    SettingValues,
)

router = APIRouter(prefix="/settings", tags=["settings"], dependencies=[Depends(limit_api_calls)])


@router.get("/defaults", response_model=SettingDefaultsResponse)
def get_setting_defaults(user: CurrentUser, projects: ProjectServiceDep) -> SettingDefaultsResponse:
    """What a new project starts with, and the range each setting accepts."""
    return SettingDefaultsResponse(
        defaults=SettingValues(**asdict(projects.defaults)),
        limits=SettingLimits(
            chunk_size=IntegerRange(min=limits.MIN_CHUNK_SIZE, max=limits.MAX_CHUNK_SIZE),
            chunk_overlap=OverlapRange(min=0, max_share_of_chunk_size=limits.MAX_OVERLAP_SHARE),
            top_k=IntegerRange(min=limits.MIN_TOP_K, max=limits.MAX_TOP_K),
            temperature=NumberRange(min=limits.MIN_TEMPERATURE, max=limits.MAX_TEMPERATURE),
        ),
        strategies=list(projects.strategies.available),
    )
