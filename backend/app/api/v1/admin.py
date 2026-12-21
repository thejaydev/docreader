from fastapi import APIRouter, Depends

from app.api.dependencies import StatsServiceDep, limit_api_calls, require_admin
from app.schemas.stats import AdminStatsResponse

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin), Depends(limit_api_calls)],
)


@router.get("/stats", response_model=AdminStatsResponse)
def get_admin_stats(stats: StatsServiceDep) -> AdminStatsResponse:
    """How many accounts and documents there are. Counts only, never names or contents."""
    return AdminStatsResponse.model_validate(stats.totals())
