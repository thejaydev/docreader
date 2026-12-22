from pathlib import Path

import pytest

from app.core.config import load_settings
from app.core.errors import ConfigurationError
from tests.support import VALID_ENV


def test_loads_every_value_from_the_environment(valid_env: pytest.MonkeyPatch) -> None:
    settings = load_settings(env_file=None)

    assert settings.answer_model == "llama3.2:3b"
    assert settings.judge_model == "qwen2.5:7b"
    assert settings.ollama_timeout_seconds == 90
    assert settings.app_port == 8000
    assert settings.embedding_device == "cpu"
    assert settings.database_url.get_secret_value() == VALID_ENV["DATABASE_URL"]


def test_far_away_questions_are_refused_from_a_distance_of_0_75_by_default(
    valid_env: pytest.MonkeyPatch,
) -> None:
    assert load_settings(env_file=None).retrieval_max_distance == 0.75


def test_an_empty_retrieval_max_distance_turns_the_cutoff_off(
    valid_env: pytest.MonkeyPatch,
) -> None:
    valid_env.setenv("RETRIEVAL_MAX_DISTANCE", "")

    assert load_settings(env_file=None).retrieval_max_distance is None


def test_the_vector_store_folder_is_read_from_the_environment(
    valid_env: pytest.MonkeyPatch,
) -> None:
    valid_env.setenv("CHROMA_DIR", "/var/lib/docreader/chroma")

    assert load_settings(env_file=None).chroma_dir == Path("/var/lib/docreader/chroma")


def test_a_missing_vector_store_folder_is_named_in_the_error(
    valid_env: pytest.MonkeyPatch,
) -> None:
    valid_env.delenv("CHROMA_DIR")

    with pytest.raises(ConfigurationError, match="CHROMA_DIR"):
        load_settings(env_file=None)


def test_missing_variable_is_named_in_the_error(valid_env: pytest.MonkeyPatch) -> None:
    valid_env.delenv("JUDGE_MODEL")

    with pytest.raises(ConfigurationError, match="JUDGE_MODEL"):
        load_settings(env_file=None)


def test_zero_timeout_is_rejected(valid_env: pytest.MonkeyPatch) -> None:
    valid_env.setenv("OLLAMA_TIMEOUT_SECONDS", "0")

    with pytest.raises(ConfigurationError, match="OLLAMA_TIMEOUT_SECONDS"):
        load_settings(env_file=None)


def test_non_postgres_database_url_is_rejected_without_echoing_the_secret(
    valid_env: pytest.MonkeyPatch,
) -> None:
    valid_env.setenv("DATABASE_URL", "mysql://reports:Qm7-hunter-2026@10.0.4.12/reports")

    with pytest.raises(ConfigurationError) as raised:
        load_settings(env_file=None)

    assert "DATABASE_URL" in str(raised.value)
    assert "Qm7-hunter-2026" not in str(raised.value)


def test_auth_settings_are_read_from_the_environment(valid_env: pytest.MonkeyPatch) -> None:
    settings = load_settings(env_file=None)

    assert settings.access_token_minutes == 15
    assert settings.refresh_token_days == 7
    assert settings.session_max_days == 30
    assert settings.refresh_reuse_grace_seconds == 10
    assert settings.login_max_failures == 5
    assert settings.lockout_minutes == 15


def test_the_signing_secret_is_hidden_when_settings_are_printed(
    valid_env: pytest.MonkeyPatch,
) -> None:
    settings = load_settings(env_file=None)

    assert VALID_ENV["JWT_SECRET"] not in repr(settings)
    assert settings.jwt_secret.get_secret_value() == VALID_ENV["JWT_SECRET"]


def test_a_missing_signing_secret_is_named_in_the_error(valid_env: pytest.MonkeyPatch) -> None:
    valid_env.delenv("JWT_SECRET")

    with pytest.raises(ConfigurationError, match="JWT_SECRET"):
        load_settings(env_file=None)


def test_a_signing_secret_of_32_characters_is_accepted(valid_env: pytest.MonkeyPatch) -> None:
    valid_env.setenv("JWT_SECRET", "tR8vK2mQx7NzW4cYb9HdL3FjA6sPe1Ug")

    assert len(load_settings(env_file=None).jwt_secret.get_secret_value()) == 32


def test_a_signing_secret_of_31_characters_is_rejected_without_echoing_it(
    valid_env: pytest.MonkeyPatch,
) -> None:
    short_secret = "tR8vK2mQx7NzW4cYb9HdL3FjA6sPe1U"
    valid_env.setenv("JWT_SECRET", short_secret)

    with pytest.raises(ConfigurationError) as raised:
        load_settings(env_file=None)

    assert "JWT_SECRET" in str(raised.value)
    assert short_secret not in str(raised.value)


@pytest.mark.parametrize(
    "placeholder",
    [
        "change-me-change-me-change-me-change-me",
        "replace-with-a-long-random-string-1234",
        "your-secret-goes-here-your-secret-goes",
    ],
)
def test_a_placeholder_signing_secret_is_rejected(
    valid_env: pytest.MonkeyPatch, placeholder: str
) -> None:
    valid_env.setenv("JWT_SECRET", placeholder)

    with pytest.raises(ConfigurationError, match="JWT_SECRET"):
        load_settings(env_file=None)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ACCESS_TOKEN_MINUTES", "0"),
        ("ACCESS_TOKEN_MINUTES", "61"),
        ("REFRESH_TOKEN_DAYS", "0"),
        ("SESSION_MAX_DAYS", "0"),
        ("REFRESH_REUSE_GRACE_SECONDS", "-1"),
        ("REFRESH_REUSE_GRACE_SECONDS", "61"),
        ("LOGIN_MAX_FAILURES", "0"),
        ("LOCKOUT_MINUTES", "0"),
        ("ACCESS_TOKEN_MINUTES", "fifteen"),
    ],
)
def test_out_of_range_auth_settings_are_rejected_by_name(
    valid_env: pytest.MonkeyPatch, name: str, value: str
) -> None:
    valid_env.setenv(name, value)

    with pytest.raises(ConfigurationError, match=name):
        load_settings(env_file=None)


def test_the_session_limit_cannot_be_shorter_than_one_refresh_token(
    valid_env: pytest.MonkeyPatch,
) -> None:
    valid_env.setenv("REFRESH_TOKEN_DAYS", "14")
    valid_env.setenv("SESSION_MAX_DAYS", "7")

    with pytest.raises(ConfigurationError, match="SESSION_MAX_DAYS"):
        load_settings(env_file=None)


def test_a_grace_window_of_zero_is_allowed(valid_env: pytest.MonkeyPatch) -> None:
    valid_env.setenv("REFRESH_REUSE_GRACE_SECONDS", "0")

    assert load_settings(env_file=None).refresh_reuse_grace_seconds == 0


def test_cookie_proxy_and_rate_limit_settings_are_read(valid_env: pytest.MonkeyPatch) -> None:
    settings = load_settings(env_file=None)

    assert settings.cookie_secure is False
    assert settings.trust_proxy_headers is False
    assert settings.login_rate_limit_per_minute == 5
    assert settings.refresh_rate_limit_per_minute == 30


def test_cors_origins_are_split_into_a_list(valid_env: pytest.MonkeyPatch) -> None:
    valid_env.setenv("CORS_ALLOWED_ORIGINS", "http://localhost:5173, https://lab.vnsgu.ac.in")

    assert load_settings(env_file=None).cors_allowed_origins == [
        "http://localhost:5173",
        "https://lab.vnsgu.ac.in",
    ]


@pytest.mark.parametrize("origins", ["*", "http://localhost:5173,*", "localhost:5173", "ftp://x.y"])
def test_a_wildcard_or_malformed_cors_origin_is_rejected(
    valid_env: pytest.MonkeyPatch, origins: str
) -> None:
    valid_env.setenv("CORS_ALLOWED_ORIGINS", origins)

    with pytest.raises(ConfigurationError, match="CORS_ALLOWED_ORIGINS"):
        load_settings(env_file=None)


@pytest.mark.parametrize("name", ["LOGIN_RATE_LIMIT_PER_MINUTE", "REFRESH_RATE_LIMIT_PER_MINUTE"])
def test_a_rate_limit_below_one_is_rejected(valid_env: pytest.MonkeyPatch, name: str) -> None:
    valid_env.setenv(name, "0")

    with pytest.raises(ConfigurationError, match=name):
        load_settings(env_file=None)


class TestRegistrationAndEmailSettings:
    def test_registration_is_allowed_by_default_but_needs_email_to_be_available(
        self, valid_env: pytest.MonkeyPatch
    ) -> None:
        settings = load_settings(env_file=None)

        assert settings.allow_registration is True
        assert settings.registration_enabled is False
        assert settings.password_reset_enabled is False
        assert settings.password_reset_minutes == 30

    def test_registration_can_be_switched_on_when_email_is_configured(
        self, valid_env: pytest.MonkeyPatch
    ) -> None:
        valid_env.setenv("SMTP_HOST", "smtp.vnsgu.example")
        valid_env.setenv("SMTP_FROM_ADDRESS", "no-reply@vnsgu.example")
        valid_env.setenv("PUBLIC_APP_URL", "http://localhost:5173")
        valid_env.setenv("ALLOW_REGISTRATION", "true")

        settings = load_settings(env_file=None)

        assert settings.allow_registration is True
        assert settings.registration_enabled is True

    def test_registration_can_be_switched_off(self, valid_env: pytest.MonkeyPatch) -> None:
        valid_env.setenv("SMTP_HOST", "smtp.vnsgu.example")
        valid_env.setenv("SMTP_FROM_ADDRESS", "no-reply@vnsgu.example")
        valid_env.setenv("ALLOW_REGISTRATION", "false")

        settings = load_settings(env_file=None)

        assert settings.registration_enabled is False

    def test_registration_without_email_does_not_stop_the_app_from_starting(
        self, valid_env: pytest.MonkeyPatch
    ) -> None:
        valid_env.setenv("ALLOW_REGISTRATION", "true")

        assert load_settings(env_file=None).registration_enabled is False

    def test_the_verification_defaults_are_ten_minutes_five_tries_and_a_minute_between_codes(
        self, valid_env: pytest.MonkeyPatch
    ) -> None:
        settings = load_settings(env_file=None)

        assert settings.registration_code_minutes == 10
        assert settings.registration_code_attempts == 5
        assert settings.registration_resend_seconds == 60
        assert settings.registration_max_sends == 5

    @pytest.mark.parametrize(
        ("name", "value"),
        [
            ("REGISTRATION_CODE_MINUTES", "1"),
            ("REGISTRATION_CODE_ATTEMPTS", "0"),
            ("REGISTRATION_CODE_ATTEMPTS", "50"),
            ("REGISTRATION_RESEND_SECONDS", "1"),
        ],
    )
    def test_the_verification_limits_have_sane_bounds(
        self, valid_env: pytest.MonkeyPatch, name: str, value: str
    ) -> None:
        valid_env.setenv(name, value)

        with pytest.raises(ConfigurationError, match=name):
            load_settings(env_file=None)

    def test_reset_is_available_once_email_is_configured(
        self, valid_env: pytest.MonkeyPatch
    ) -> None:
        valid_env.setenv("SMTP_HOST", "smtp.vnsgu.example")
        valid_env.setenv("SMTP_FROM_ADDRESS", "no-reply@vnsgu.example")
        valid_env.setenv("PUBLIC_APP_URL", "http://localhost:5173")

        assert load_settings(env_file=None).password_reset_enabled is True

    def test_blank_email_lines_in_a_dotenv_file_mean_not_configured(
        self, valid_env: pytest.MonkeyPatch
    ) -> None:
        for name in ("SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM_ADDRESS"):
            valid_env.setenv(name, "")

        assert load_settings(env_file=None).password_reset_enabled is False

    def test_an_email_host_without_a_sender_is_named_in_the_error(
        self, valid_env: pytest.MonkeyPatch
    ) -> None:
        valid_env.setenv("SMTP_HOST", "smtp.vnsgu.example")
        valid_env.setenv("PUBLIC_APP_URL", "http://localhost:5173")

        with pytest.raises(ConfigurationError, match="SMTP_FROM_ADDRESS"):
            load_settings(env_file=None)

    def test_the_reset_link_address_defaults_to_the_first_allowed_frontend_origin(
        self, valid_env: pytest.MonkeyPatch
    ) -> None:
        valid_env.setenv("SMTP_HOST", "smtp.vnsgu.example")
        valid_env.setenv("SMTP_FROM_ADDRESS", "no-reply@vnsgu.example")
        valid_env.setenv("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:4173")

        settings = load_settings(env_file=None)

        assert settings.public_app_url == ""
        assert settings.app_url == "http://localhost:5173"
        assert settings.password_reset_enabled is True

    def test_an_explicit_app_address_wins_over_the_default(
        self, valid_env: pytest.MonkeyPatch
    ) -> None:
        valid_env.setenv("PUBLIC_APP_URL", "https://docreader.vnsgu.example")

        assert load_settings(env_file=None).app_url == "https://docreader.vnsgu.example"

    @pytest.mark.parametrize("value", ["localhost:5173", "http://localhost:5173/app", "*"])
    def test_the_app_address_must_be_a_bare_origin(
        self, valid_env: pytest.MonkeyPatch, value: str
    ) -> None:
        valid_env.setenv("PUBLIC_APP_URL", value)

        with pytest.raises(ConfigurationError, match="PUBLIC_APP_URL"):
            load_settings(env_file=None)

    @pytest.mark.parametrize("minutes", ["1", "5000"])
    def test_the_reset_link_lifetime_has_sane_limits(
        self, valid_env: pytest.MonkeyPatch, minutes: str
    ) -> None:
        valid_env.setenv("PASSWORD_RESET_MINUTES", minutes)

        with pytest.raises(ConfigurationError, match="PASSWORD_RESET_MINUTES"):
            load_settings(env_file=None)
