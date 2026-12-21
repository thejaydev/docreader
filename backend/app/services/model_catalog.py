from app.core.config import Settings
from app.core.errors import OllamaUnavailableError
from app.providers.embeddings import embedding_model_cached
from app.providers.ollama import OllamaServer, is_model_installed
from app.schemas.models import ConfigResponse, ModelsResponse, ModelStatus


def describe_models(settings: Settings, ollama: OllamaServer) -> ModelsResponse:
    """List the configured models and whether each one is ready to use."""
    try:
        installed = ollama.list_installed_models()
    except OllamaUnavailableError:
        installed = None

    def chat_ready(name: str) -> bool:
        return installed is not None and is_model_installed(name, installed)

    return ModelsResponse(
        ollama_reachable=installed is not None,
        installed_ollama_models=installed or [],
        models=[
            ModelStatus(
                role="answer", name=settings.answer_model, ready=chat_ready(settings.answer_model)
            ),
            ModelStatus(
                role="judge", name=settings.judge_model, ready=chat_ready(settings.judge_model)
            ),
            ModelStatus(
                role="embedding",
                name=settings.embedding_model,
                ready=embedding_model_cached(
                    settings.embedding_model, settings.embedding_cache_dir
                ),
            ),
        ],
    )


def describe_config(settings: Settings) -> ConfigResponse:
    """Expose only the non-sensitive settings."""
    return ConfigResponse(
        app_env=settings.app_env,
        answer_model=settings.answer_model,
        judge_model=settings.judge_model,
        embedding_model=settings.embedding_model,
        embedding_device=settings.embedding_device,
        max_request_bytes=settings.max_request_bytes,
        ollama_timeout_seconds=settings.ollama_timeout_seconds,
    )
