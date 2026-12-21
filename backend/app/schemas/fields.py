from typing import Annotated

from pydantic import AfterValidator, EmailStr, Field, SecretStr

from app.constants.auth import MAX_EMAIL_LENGTH, MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from app.core.password_rules import missing_password_requirements


def _normalise_email(value: str) -> str:
    if len(value) > MAX_EMAIL_LENGTH:
        raise ValueError(f"email must be at most {MAX_EMAIL_LENGTH} characters")
    return value.lower()


def _require_character_mix(value: SecretStr) -> SecretStr:
    missing = missing_password_requirements(value.get_secret_value())
    if missing:
        raise ValueError("must include " + ", ".join(missing))
    return value


Email = Annotated[EmailStr, AfterValidator(_normalise_email)]

# An existing password is only length-capped, so older accounts can still log in.
ExistingPassword = Annotated[SecretStr, Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)]
NewPassword = Annotated[
    SecretStr,
    Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH),
    AfterValidator(_require_character_mix),
]
