import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.dependencies import (
    AdminUser,
    UserServiceDep,
    limit_api_calls,
    require_admin,
    trace_id_of,
)
from app.schemas.common import Page
from app.schemas.users import (
    AdminUserResponse,
    CreateUserRequest,
    ResetPasswordRequest,
    UpdateUserRequest,
)

router = APIRouter(
    prefix="/users",
    tags=["users"],
    dependencies=[Depends(require_admin), Depends(limit_api_calls)],
)

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


@router.post("", response_model=AdminUserResponse, status_code=201)
def create_user(
    body: CreateUserRequest, request: Request, admin: AdminUser, users: UserServiceDep
) -> AdminUserResponse:
    """Create an account. The new user must change the password at first login by default."""
    user = users.create_user(
        actor_id=admin.id,
        email=body.email,
        password=body.password.get_secret_value(),
        role=body.role,
        must_change_password=body.must_change_password,
        trace_id=trace_id_of(request),
    )
    return AdminUserResponse.model_validate(user, from_attributes=True)


@router.get("", response_model=Page[AdminUserResponse])
def list_users(
    users: UserServiceDep,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    offset: Annotated[int, Query(ge=0)] = 0,
    order: Literal["oldest", "newest"] = "oldest",
) -> Page[AdminUserResponse]:
    """List accounts by creation date, one page at a time."""
    items, total = users.list_users(limit=limit, offset=offset, newest_first=order == "newest")
    return Page[AdminUserResponse](
        items=[AdminUserResponse.model_validate(u, from_attributes=True) for u in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{user_id}", response_model=AdminUserResponse)
def get_user(user_id: uuid.UUID, users: UserServiceDep) -> AdminUserResponse:
    """One account by ID."""
    return AdminUserResponse.model_validate(users.get_user(user_id), from_attributes=True)


@router.patch("/{user_id}", response_model=AdminUserResponse)
def update_user(
    user_id: uuid.UUID,
    body: UpdateUserRequest,
    request: Request,
    admin: AdminUser,
    users: UserServiceDep,
) -> AdminUserResponse:
    """Change an account's email, role or active flag. Deactivating signs the user out."""
    user = users.update_user(
        actor_id=admin.id,
        user_id=user_id,
        email=body.email,
        role=body.role,
        is_active=body.is_active,
        trace_id=trace_id_of(request),
    )
    return AdminUserResponse.model_validate(user, from_attributes=True)


@router.post("/{user_id}/reset-password", status_code=204, response_class=Response)
def reset_password(
    user_id: uuid.UUID,
    body: ResetPasswordRequest,
    request: Request,
    admin: AdminUser,
    users: UserServiceDep,
) -> None:
    """Set a new password for a user and sign them out everywhere."""
    users.reset_password(
        actor_id=admin.id,
        user_id=user_id,
        new_password=body.new_password.get_secret_value(),
        must_change_password=body.must_change_password,
        trace_id=trace_id_of(request),
    )


@router.post("/{user_id}/unlock", status_code=204, response_class=Response)
def unlock_user(
    user_id: uuid.UUID, request: Request, admin: AdminUser, users: UserServiceDep
) -> None:
    """Clear a lockout caused by repeated failed logins."""
    users.unlock_user(actor_id=admin.id, user_id=user_id, trace_id=trace_id_of(request))
