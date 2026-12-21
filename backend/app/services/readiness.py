import os

from app.core.config import Settings
from app.core.errors import (
    DatabaseUnavailableError,
    OllamaUnavailableError,
    VectorStoreUnavailableError,
)
from app.db.database import DatabaseServer
from app.providers.chroma import VectorStoreServer
from app.providers.embeddings import embedding_model_cached
from app.providers.ollama import OllamaServer, is_model_installed
from app.schemas.health import CheckStatus, HealthCheck, ReadyResponse, ReadyStatus


def run_readiness_checks(
    settings: Settings,
    ollama: OllamaServer,
    database: DatabaseServer,
    vector_store: VectorStoreServer,
) -> ReadyResponse:
    """Check storage, both databases, embedding cache, Ollama and both chat models, with fixes."""
    installed, ollama_check = _check_ollama(settings, ollama)
    checks = [
        _check_data_dir(settings),
        _check_database(database),
        _check_vector_store(settings, vector_store),
        _check_embedding_model(settings),
        ollama_check,
        _check_chat_model("answer_model", settings.answer_model, installed, missing="fail"),
        _check_chat_model("judge_model", settings.judge_model, installed, missing="warn"),
    ]
    return ReadyResponse(status=_overall_status(checks), checks=checks)


def _overall_status(checks: list[HealthCheck]) -> ReadyStatus:
    statuses = {check.status for check in checks}
    if "fail" in statuses:
        return "not_ready"
    return "degraded" if "warn" in statuses else "ready"


def _check_data_dir(settings: Settings) -> HealthCheck:
    path = settings.data_dir
    if path.is_dir() and os.access(path, os.W_OK):
        return HealthCheck(name="data_dir", status="pass", detail="Data folder is writable.")
    return HealthCheck(
        name="data_dir",
        status="fail",
        detail="Data folder is missing or not writable.",
        remediation=f"Create it and make it writable: mkdir -p {path}",
    )


def _check_database(database: DatabaseServer) -> HealthCheck:
    try:
        database.ping()
        current = database.current_revision()
    except DatabaseUnavailableError as error:
        return HealthCheck(
            name="database",
            status="fail",
            detail=str(error),
            remediation="Start it with `docker compose up -d` and check DATABASE_URL.",
        )
    head = database.head_revision()
    if current != head:
        return HealthCheck(
            name="database",
            status="fail",
            detail=f"Schema is at {current or 'no migration'}; the latest is {head}.",
            remediation="Apply the migrations: alembic upgrade head",
        )
    return HealthCheck(name="database", status="pass", detail=f"Schema is at {head}.")


def _check_vector_store(settings: Settings, vector_store: VectorStoreServer) -> HealthCheck:
    try:
        vector_store.ping()
    except VectorStoreUnavailableError as error:
        return HealthCheck(
            name="vector_store",
            status="fail",
            detail=str(error),
            remediation=(
                f"Check that CHROMA_DIR ({settings.chroma_dir}) is on a writable disk, "
                "then restart the app."
            ),
        )
    return HealthCheck(name="vector_store", status="pass", detail="ChromaDB opened.")


def _check_embedding_model(settings: Settings) -> HealthCheck:
    if embedding_model_cached(settings.embedding_model, settings.embedding_cache_dir):
        return HealthCheck(
            name="embedding_model",
            status="pass",
            detail=f"{settings.embedding_model} is in the local cache.",
        )
    return HealthCheck(
        name="embedding_model",
        status="fail",
        detail=f"{settings.embedding_model} is not in the local cache.",
        remediation="Download it once while online: python -m scripts.prepare_models",
    )


def _check_ollama(settings: Settings, ollama: OllamaServer) -> tuple[list[str] | None, HealthCheck]:
    try:
        installed = ollama.list_installed_models()
    except OllamaUnavailableError as error:
        check = HealthCheck(
            name="ollama",
            status="fail",
            detail=str(error),
            remediation=(
                "Start it with `ollama serve` and check OLLAMA_BASE_URL "
                f"({settings.ollama_base_url})."
            ),
        )
        return None, check
    return installed, HealthCheck(name="ollama", status="pass", detail="Ollama is reachable.")


def _check_chat_model(
    name: str, configured: str, installed: list[str] | None, missing: CheckStatus
) -> HealthCheck:
    if installed is None:
        return HealthCheck(
            name=name, status=missing, detail="Cannot verify: Ollama is unreachable."
        )
    if is_model_installed(configured, installed):
        return HealthCheck(name=name, status="pass", detail=f"{configured} is installed.")
    return HealthCheck(
        name=name,
        status=missing,
        detail=f"{configured} is not installed.",
        remediation=f"ollama pull {configured}",
    )
