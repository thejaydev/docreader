from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import StrictRequest
from app.schemas.fields import Email, ExistingPassword, NewPassword
from app.schemas.users import UserResponse


class LoginRequest(StrictRequest):
    email: Email
    password: ExistingPassword


class ChangePasswordRequest(StrictRequest):
    current_password: ExistingPassword
    new_password: NewPassword

    @model_validator(mode="after")
    def new_password_must_differ(self) -> Self:
        if self.new_password.get_secret_value() == self.current_password.get_secret_value():
            raise ValueError("new_password must differ from current_password")
        return self


class RegisterRequest(StrictRequest):
    email: Email
    password: NewPassword


class VerifyRegistrationRequest(StrictRequest):
    email: Email
    code: Annotated[str, Field(pattern=r"^[0-9]{6}$")]


class ResendCodeRequest(StrictRequest):
    email: Email


class RegistrationStartedResponse(BaseModel):
    """Identical whether or not a code was sent, so it cannot be used to probe addresses."""

    expires_in_seconds: int
    resend_after_seconds: int


class ForgotPasswordRequest(StrictRequest):
    email: Email


URLSAFE_CHARACTERS = r"^[A-Za-z0-9_-]+$"
ResetToken = Annotated[str, Field(min_length=20, max_length=200, pattern=URLSAFE_CHARACTERS)]


class ResetPasswordRequest(StrictRequest):
    token: ResetToken
    new_password: NewPassword


class AuthOptionsResponse(BaseModel):
    """What the sign-in pages may offer, so they never show a link that cannot work."""

    registration_enabled: bool
    password_reset_enabled: bool


class TokenResponse(BaseModel):
    """Returned by login and refresh. The refresh token travels separately, as a cookie."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105  (the OAuth scheme name)
    expires_in: int = Field(gt=0, description="Seconds until the access token expires.")
    user: UserResponse
