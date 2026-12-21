from fastapi import APIRouter, Depends

from app.api.dependencies import CurrentUser, StatsServiceDep, limit_api_calls
from app.schemas.stats import StatsResponse

router = APIRouter(prefix="/stats", tags=["stats"], dependencies=[Depends(limit_api_calls)])


@router.get("", response_model=StatsResponse)
def get_stats(user: CurrentUser, stats: StatsServiceDep) -> StatsResponse:
    """How many projects, documents and chat sessions the signed-in user has."""
    return StatsResponse.model_validate(stats.count_for(user.id))
