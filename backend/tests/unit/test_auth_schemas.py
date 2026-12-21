import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.constants.auth import UserRole
from app.schemas.auth import ChangePasswordRequest, LoginRequest, TokenResponse
from app.schemas.common import Page
from app.schemas.users import (
    AdminUserResponse,
    CreateUserRequest,
    ResetPasswordRequest,
    UpdateUserRequest,
    UserResponse,
)

PASSWORD = "Harbour-Lantern-47-Quiet!"
OTHER_PASSWORD = "Copper-Window-82-Slowly!"
ARGON2_HASH = "$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHRzb21l$RdescudvJCsgt3ub+b+dWRWJTmaaJObG"
JOINED_AT = datetime(2026, 12, 19, 9, 30, tzinfo=UTC)


@dataclass
class StoredUser:
    """Mimics a database row, including the columns that must never reach a client."""

    id: uuid.UUID
    email: str
    password_hash: str
    role: str
    is_active: bool
    must_change_password: bool
    failed_login_count: int
    locked_until: datetime | None
    password_changed_at: datetime
    created_at: datetime
    last_login_at: datetime | None


def stored_user() -> StoredUser:
    return StoredUser(
        id=uuid.UUID("0b6f2d3e-7a41-4c58-9a1e-5d2c8f4b1e70"),
        email="priya.shah@vnsgu.ac.in",
        password_hash=ARGON2_HASH,
        role="user",
        is_active=True,
        must_change_password=False,
        failed_login_count=2,
        locked_until=None,
        password_changed_at=JOINED_AT,
        created_at=JOINED_AT,
        last_login_at=None,
    )


class TestLoginRequest:
    def test_email_is_lowercased(self) -> None:
        request = LoginRequest(email="Priya.Shah@VNSGU.ac.in", password=PASSWORD)

        assert request.email == "priya.shah@vnsgu.ac.in"

    def test_malformed_email_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="email"):
            LoginRequest(email="priya.shah@@vnsgu", password=PASSWORD)

    def test_unknown_fields_are_rejected_so_a_role_cannot_be_smuggled_in(self) -> None:
        with pytest.raises(ValidationError, match="role"):
            LoginRequest.model_validate(
                {"email": "priya.shah@vnsgu.ac.in", "password": PASSWORD, "role": "admin"}
            )

    def test_empty_password_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="password"):
            LoginRequest(email="priya.shah@vnsgu.ac.in", password="")

    def test_a_128_character_password_is_accepted_and_129_is_not(self) -> None:
        LoginRequest(email="priya.shah@vnsgu.ac.in", password="x" * 128)

        with pytest.raises(ValidationError, match="password"):
            LoginRequest(email="priya.shah@vnsgu.ac.in", password="x" * 129)

    def test_the_password_is_hidden_when_the_request_is_printed(self) -> None:
        request = LoginRequest(email="priya.shah@vnsgu.ac.in", password=PASSWORD)

        assert PASSWORD not in repr(request)
        assert PASSWORD not in str(request.model_dump())


class TestChangePasswordRequest:
    def test_valid_request_is_accepted(self) -> None:
        request = ChangePasswordRequest(current_password=OTHER_PASSWORD, new_password=PASSWORD)

        assert request.new_password.get_secret_value() == PASSWORD

    def test_new_password_shorter_than_12_characters_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="new_password"):
            ChangePasswordRequest(current_password=OTHER_PASSWORD, new_password="short-pw-1")

    def test_new_password_must_differ_from_the_current_one(self) -> None:
        with pytest.raises(ValidationError, match="differ"):
            ChangePasswordRequest(current_password=PASSWORD, new_password=PASSWORD)

    def test_new_password_over_128_characters_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="new_password"):
            ChangePasswordRequest(current_password=OTHER_PASSWORD, new_password="y" * 129)


class TestCreateUserRequest:
    def test_defaults_to_a_regular_user_who_must_change_the_password(self) -> None:
        request = CreateUserRequest(email="arjun.mehta@vnsgu.ac.in", password=PASSWORD)

        assert request.role is UserRole.USER
        assert request.must_change_password is True

    def test_an_unknown_role_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="role"):
            CreateUserRequest.model_validate(
                {"email": "arjun.mehta@vnsgu.ac.in", "password": PASSWORD, "role": "superuser"}
            )

    def test_a_weak_initial_password_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="password"):
            CreateUserRequest(email="arjun.mehta@vnsgu.ac.in", password="short-pw-1")

    def test_fields_the_admin_may_not_set_at_creation_are_rejected(self) -> None:
        with pytest.raises(ValidationError, match="failed_login_count"):
            CreateUserRequest.model_validate(
                {"email": "arjun.mehta@vnsgu.ac.in", "password": PASSWORD, "failed_login_count": 9}
            )


class TestUpdateUserRequest:
    def test_a_single_field_update_is_accepted(self) -> None:
        request = UpdateUserRequest(is_active=False)

        assert request.is_active is False
        assert request.role is None

    def test_an_empty_update_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="at least one"):
            UpdateUserRequest()

    def test_an_explicit_null_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="role"):
            UpdateUserRequest.model_validate({"role": None})

    def test_email_is_normalised_and_role_is_checked(self) -> None:
        request = UpdateUserRequest.model_validate(
            {"email": "Arjun.Mehta@VNSGU.ac.in", "role": "admin"}
        )

        assert request.email == "arjun.mehta@vnsgu.ac.in"
        assert request.role is UserRole.ADMIN

    def test_the_password_hash_cannot_be_written_through_an_update(self) -> None:
        with pytest.raises(ValidationError, match="password_hash"):
            UpdateUserRequest.model_validate({"password_hash": ARGON2_HASH})


class TestResetPasswordRequest:
    def test_forces_a_change_at_next_login_by_default(self) -> None:
        request = ResetPasswordRequest(new_password=PASSWORD)

        assert request.must_change_password is True

    def test_a_weak_password_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="new_password"):
            ResetPasswordRequest(new_password="short-pw-1")


class TestResponses:
    def test_a_user_response_never_exposes_the_hash_or_lockout_state(self) -> None:
        body = UserResponse.model_validate(stored_user(), from_attributes=True).model_dump()

        assert "password_hash" not in body
        assert "failed_login_count" not in body
        assert body["role"] is UserRole.USER
        assert body["email"] == "priya.shah@vnsgu.ac.in"

    def test_the_admin_view_adds_lockout_state_but_still_not_the_hash(self) -> None:
        body = AdminUserResponse.model_validate(stored_user(), from_attributes=True).model_dump()

        assert body["failed_login_count"] == 2
        assert body["locked_until"] is None
        assert "password_hash" not in body

    def test_token_response_carries_a_bearer_token_and_the_user(self) -> None:
        user = UserResponse.model_validate(stored_user(), from_attributes=True)

        response = TokenResponse(
            access_token="eyJhbGciOiJIUzI1NiJ9.e30.x", expires_in=900, user=user
        )

        assert response.token_type == "bearer"
        assert response.model_dump()["user"]["email"] == "priya.shah@vnsgu.ac.in"

    def test_a_token_lifetime_of_zero_is_rejected(self) -> None:
        user = UserResponse.model_validate(stored_user(), from_attributes=True)

        with pytest.raises(ValidationError, match="expires_in"):
            TokenResponse(access_token="eyJhbGciOiJIUzI1NiJ9.e30.x", expires_in=0, user=user)


class TestPage:
    def test_wraps_items_with_the_paging_numbers(self) -> None:
        user = UserResponse.model_validate(stored_user(), from_attributes=True)

        page = Page[UserResponse](items=[user], total=41, limit=20, offset=20)

        assert (page.total, page.limit, page.offset) == (41, 20, 20)
        assert page.items[0].email == "priya.shah@vnsgu.ac.in"

    def test_negative_paging_numbers_are_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Page[UserResponse](items=[], total=-1, limit=20, offset=0)
