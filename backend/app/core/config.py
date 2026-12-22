import re
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    AnyHttpUrl,
    Field,
    SecretStr,
    ValidationError,
    ValidationInfo,
    field_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.constants import projects as project_limits
from app.core.errors import ConfigurationError

POSTGRES_URL_PREFIX = "postgresql"
MIN_SECRET_LENGTH = 32
PLACEHOLDER_MARKERS = ("change-me", "changeme", "replace-with", "your-secret", "example")
ORIGIN_PATTERN = re.compile(r"https?://[^/\s*]+")


class Settings(BaseSettings):
    """Every runtime setting, read from the environment or a .env file."""

    model_config = SettingsConfigDict(extra="ignore")

    app_env: Literal["local", "test", "production"]
    app_host: str = Field(min_length=1)
    app_port: int = Field(ge=1, le=65535)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"]
    max_request_bytes: int = Field(gt=0)

    ollama_base_url: AnyHttpUrl
    ollama_timeout_seconds: float = Field(gt=0)
    answer_model: str = Field(min_length=1)
    judge_model: str = Field(min_length=1)

    embedding_model: str = Field(min_length=1)
    embedding_cache_dir: Path
    embedding_device: Literal["cpu", "cuda"]

    data_dir: Path
    chroma_dir: Path
    database_url: SecretStr

    jwt_secret: SecretStr
    access_token_minutes: int = Field(ge=1, le=60)
    refresh_token_days: int = Field(ge=1)
    session_max_days: int = Field(ge=1)
    refresh_reuse_grace_seconds: int = Field(ge=0, le=60)
    login_max_failures: int = Field(ge=1)
    lockout_minutes: int = Field(ge=1)
    cookie_secure: bool
    cors_allowed_origins: Annotated[list[str], NoDecode]
    login_rate_limit_per_minute: int = Field(ge=1)
    refresh_rate_limit_per_minute: int = Field(ge=1)
    trust_proxy_headers: bool

    register_rate_limit_per_minute: int = Field(default=5, ge=1)
    forgot_password_rate_limit_per_minute: int = Field(default=3, ge=1)
    reset_password_rate_limit_per_minute: int = Field(default=5, ge=1)
    password_reset_minutes: int = Field(default=30, ge=5, le=1440)
    registration_code_minutes: int = Field(default=10, ge=5, le=60)
    registration_code_attempts: int = Field(default=5, ge=1, le=10)
    registration_resend_seconds: int = Field(default=60, ge=10, le=3600)
    registration_max_sends: int = Field(default=5, ge=1, le=20)
    verification_rate_limit_per_minute: int = Field(default=10, ge=1)
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from_address: str = Field(default="", validate_default=True)
    smtp_use_starttls: bool = True
    allow_registration: bool = True
    public_app_url: str = ""
    api_rate_limit_per_minute: int = Field(default=120, ge=1)
    upload_rate_limit_per_minute: int = Field(default=10, ge=1)
    max_upload_mb: int = Field(default=20, ge=1, le=100)
    max_pdf_pages: int = Field(default=300, ge=1, le=5000)
    max_documents_per_user: int = Field(default=50, ge=1)
    message_rate_limit_per_minute: int = Field(default=10, ge=1)
    chat_history_messages: int = Field(default=6, ge=0, le=50)
    ollama_context_tokens: int = Field(default=8192, ge=1024, le=131072)
    # Cosine distance, 0 (same) to 2 (opposite). 0.75 sits between real and off-topic questions on
    # the workshop catalogue. Set it empty to turn the check off: every question reaches the model.
    retrieval_max_distance: float | None = Field(default=0.75, ge=0, le=2)
    # Unset, or not downloaded: the hybrid + rerank strategy is not offered.
    rerank_model: str | None = None
    # Best rerank score (0 to 1) worth asking the model about. Unset: no cut-off.
    rerank_min_score: float | None = Field(default=None, ge=0, le=1)
    agent_time_limit_seconds: float = Field(default=120, gt=0)
    # Builds the knowledge graph and writes Graph RAG answers; the judge model when unset.
    # How close a question must be to an entity's name when it does not spell the name out.
    graph_seed_min_similarity: float = Field(default=0.5, ge=0, le=1)
    graph_model: str | None = None
    embed_batch_size: int = Field(default=32, ge=1, le=256)
    default_chunk_size: int = Field(
        default=800, ge=project_limits.MIN_CHUNK_SIZE, le=project_limits.MAX_CHUNK_SIZE
    )
    default_chunk_overlap: int = Field(default=120, ge=0, validate_default=True)
    default_top_k: int = Field(default=4, ge=project_limits.MIN_TOP_K, le=project_limits.MAX_TOP_K)
    default_temperature: float = Field(
        default=0.1,
        ge=project_limits.MIN_TEMPERATURE,
        le=project_limits.MAX_TEMPERATURE,
    )

    @field_validator("retrieval_max_distance", mode="before")
    @classmethod
    def empty_cutoff_means_off(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("database_url")
    @classmethod
    def require_postgres_url(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().startswith(POSTGRES_URL_PREFIX):
            raise ValueError("must be a PostgreSQL URL")
        return value

    @field_validator("jwt_secret")
    @classmethod
    def require_a_real_secret(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        if len(secret) < MIN_SECRET_LENGTH:
            raise ValueError(f"must be at least {MIN_SECRET_LENGTH} characters")
        lowered = secret.lower()
        if any(marker in lowered for marker in PLACEHOLDER_MARKERS):
            raise ValueError("must be a real random secret, not a placeholder")
        return value

    @field_validator("session_max_days")
    @classmethod
    def session_must_outlast_one_refresh_token(cls, value: int, info: ValidationInfo) -> int:
        refresh_days = info.data.get("refresh_token_days")
        if refresh_days is not None and value < refresh_days:
            raise ValueError("must be at least REFRESH_TOKEN_DAYS")
        return value

    @field_validator("smtp_from_address")
    @classmethod
    def sender_is_needed_with_smtp(cls, value: str, info: ValidationInfo) -> str:
        if info.data.get("smtp_host") and not value:
            raise ValueError("is required when SMTP_HOST is set")
        return value

    @field_validator("default_chunk_overlap")
    @classmethod
    def overlap_fits_the_chunk(cls, value: int, info: ValidationInfo) -> int:
        size = info.data.get("default_chunk_size")
        if size is not None and value > size * project_limits.MAX_OVERLAP_SHARE:
            raise ValueError("can be at most half of DEFAULT_CHUNK_SIZE")
        return value

    @field_validator("public_app_url")
    @classmethod
    def app_url_is_an_origin(cls, value: str) -> str:
        if value and not ORIGIN_PATTERN.fullmatch(value):
            raise ValueError("must look like https://host[:port], with no path")
        return value

    @property
    def graph_model_name(self) -> str:
        """The model that builds graphs and answers over them: the judge model unless set."""
        return self.graph_model or self.judge_model

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def app_url(self) -> str:
        """Where emailed links point: PUBLIC_APP_URL, else the first allowed frontend origin."""
        if self.public_app_url:
            return self.public_app_url
        return self.cors_allowed_origins[0] if self.cors_allowed_origins else ""

    @property
    def registration_enabled(self) -> bool:
        """Sign-up is confirmed by an emailed code, so it needs both the switch and email."""
        return self.allow_registration and self.password_reset_enabled

    @property
    def password_reset_enabled(self) -> bool:
        """Reset links are sent by email, so the flow exists only when email is configured."""
        return bool(self.smtp_host and self.smtp_from_address and self.app_url)

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def split_origins(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @field_validator("cors_allowed_origins")
    @classmethod
    def origins_must_be_explicit(cls, value: list[str]) -> list[str]:
        for origin in value:
            if not ORIGIN_PATTERN.fullmatch(origin):
                raise ValueError("each origin must look like https://host[:port], with no wildcard")
        return value


def load_settings(env_file: Path | None = Path(".env")) -> Settings:
    """Load settings, failing with a message that names each bad variable but never its value."""
    try:
        return Settings(_env_file=env_file)
    except ValidationError as error:
        problems = "; ".join(
            f"{str(issue['loc'][-1]).upper()}: {issue['msg']}" for issue in error.errors()
        )
        raise ConfigurationError(f"Invalid configuration: {problems}") from None
