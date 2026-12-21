import uuid
from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.constants.auth import UserRole
from app.schemas.common import StrictRequest
from app.schemas.fields import Email, NewPassword


class UserResponse(BaseModel):
    """What any logged-in user may see about an account: never the hash or lockout state."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: UserRole
    is_active: bool
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None


class AdminUserResponse(UserResponse):
    """The admin view, which adds lockout state."""

    failed_login_count: int
    locked_until: datetime | None
    password_changed_at: datetime


class CreateUserRequest(StrictRequest):
    email: Email
    password: NewPassword
    role: UserRole = UserRole.USER
    must_change_password: bool = True


class UpdateUserRequest(StrictRequest):
    """A partial update: send only the fields to change, and send at least one."""

    email: Email | None = None
    role: UserRole | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def require_a_real_change(self) -> Self:
        provided = {name: getattr(self, name) for name in self.model_fields_set}
        if not provided:
            raise ValueError("at least one field must be provided")
        nulled = sorted(name for name, value in provided.items() if value is None)
        if nulled:
            raise ValueError(f"{', '.join(nulled)} cannot be null")
        return self


class ResetPasswordRequest(StrictRequest):
    new_password: NewPassword
    must_change_password: bool = True
