from fastapi import APIRouter, Depends

from app.api.dependencies import OllamaDep, SettingsDep, current_user
from app.schemas.models import ConfigResponse, ModelsResponse
from app.services.model_catalog import describe_config, describe_models

router = APIRouter(tags=["models"], dependencies=[Depends(current_user)])


@router.get("/models", response_model=ModelsResponse)
def list_models(settings: SettingsDep, ollama: OllamaDep) -> ModelsResponse:
    """List the configured answer, judge and embedding models and whether each is ready."""
    return describe_models(settings, ollama)


@router.get("/config", response_model=ConfigResponse)
def read_config(settings: SettingsDep) -> ConfigResponse:
    """Return the non-sensitive settings and limits the app is running with."""
    return describe_config(settings)
