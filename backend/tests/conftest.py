from collections.abc import Callable
from pathlib import Path

import pytest

from app.constants.auth import UserRole
from app.core.config import Settings, load_settings
from app.core.security import AccessTokenCodec
from app.db.models import User
from app.services.auth import AuthService
from app.services.password_reset import PasswordResetService
from app.services.registration import RegistrationService
from app.services.users import UserService
from tests.fakes.auth import FakeClock, InMemoryAuthStore, SpyPasswordHasher
from tests.support import VALID_ENV, make_embedding_cache


@pytest.fixture
def valid_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name, value in VALID_ENV.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


@pytest.fixture
def settings(valid_env: pytest.MonkeyPatch) -> Settings:
    return load_settings(env_file=None)


@pytest.fixture
def ready_settings(settings: Settings, tmp_path: Path) -> Settings:
    """Settings whose data folder and embedding cache exist, so storage checks pass."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    cache_dir = tmp_path / "models"
    make_embedding_cache(cache_dir, settings.embedding_model)
    # The fake embedder places every question far from the stored text, so the distance cutoff stays
    # off here; the tests about the cutoff set it themselves.
    return settings.model_copy(
        update={
            "data_dir": data_dir,
            "embedding_cache_dir": cache_dir,
            "retrieval_max_distance": None,
        }
    )


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def store() -> InMemoryAuthStore:
    return InMemoryAuthStore()


@pytest.fixture
def hasher() -> SpyPasswordHasher:
    return SpyPasswordHasher()


@pytest.fixture
def codec(settings: Settings) -> AccessTokenCodec:
    return AccessTokenCodec(
        secret=settings.jwt_secret.get_secret_value(),
        ttl_seconds=settings.access_token_minutes * 60,
    )


@pytest.fixture
def auth_service(
    settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    codec: AccessTokenCodec,
    clock: FakeClock,
) -> AuthService:
    return AuthService(
        settings=settings,
        unit_of_work=store.unit_of_work,
        hasher=hasher,
        codec=codec,
        clock=clock,
    )


@pytest.fixture
def user_service(
    store: InMemoryAuthStore, hasher: SpyPasswordHasher, clock: FakeClock
) -> UserService:
    return UserService(unit_of_work=store.unit_of_work, hasher=hasher, clock=clock)


@pytest.fixture
def bearer(codec: AccessTokenCodec, clock: FakeClock) -> Callable[[User], dict[str, str]]:
    """Authorization header for a user, signed with the app's own secret and clock."""

    def headers_for(user: User) -> dict[str, str]:
        token = codec.encode(user.id, UserRole(user.role), now=clock())
        return {"Authorization": f"Bearer {token}"}

    return headers_for


@pytest.fixture
def mail_settings(settings: Settings) -> Settings:
    """Settings with email switched on, so password reset is available."""
    return settings.model_copy(
        update={
            "smtp_host": "smtp.vnsgu.example",
            "smtp_from_address": "no-reply@vnsgu.example",
            "public_app_url": "http://localhost:5173",
            "allow_registration": True,
        }
    )


@pytest.fixture
def reset_service(
    mail_settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    clock: FakeClock,
) -> PasswordResetService:
    return PasswordResetService(
        settings=mail_settings, unit_of_work=store.unit_of_work, hasher=hasher, clock=clock
    )


@pytest.fixture
def mail_auth_service(
    mail_settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    codec: AccessTokenCodec,
    clock: FakeClock,
) -> AuthService:
    return AuthService(
        settings=mail_settings,
        unit_of_work=store.unit_of_work,
        hasher=hasher,
        codec=codec,
        clock=clock,
    )


@pytest.fixture
def registration_service(
    mail_settings: Settings,
    store: InMemoryAuthStore,
    hasher: SpyPasswordHasher,
    mail_auth_service: AuthService,
    clock: FakeClock,
) -> RegistrationService:
    return RegistrationService(
        settings=mail_settings,
        unit_of_work=store.unit_of_work,
        hasher=hasher,
        auth=mail_auth_service,
        clock=clock,
    )
