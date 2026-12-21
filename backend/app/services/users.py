import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.constants.auth import AuthEventType, UserRole
from app.core.errors import CannotModifySelfError, LastAdminError, UserNotFoundError
from app.core.security import PasswordHasher
from app.db.models import AuthEvent, User
from app.repositories.protocols import AuthUnitOfWork, UnitOfWorkFactory

Clock = Callable[[], datetime]


class UserService:
    """Administrator operations on accounts. Every change is audited with who made it."""

    def __init__(
        self, unit_of_work: UnitOfWorkFactory, hasher: PasswordHasher, clock: Clock
    ) -> None:
        self._unit_of_work = unit_of_work
        self._hasher = hasher
        self._clock = clock

    def create_user(
        self,
        *,
        actor_id: uuid.UUID | None,
        email: str,
        password: str,
        role: UserRole = UserRole.USER,
        must_change_password: bool = True,
        trace_id: str | None = None,
    ) -> User:
        now = self._clock()
        user = User(
            id=uuid.uuid4(),
            email=email.lower(),
            password_hash=self._hasher.hash(password),
            role=role.value,
            is_active=True,
            must_change_password=must_change_password,
            failed_login_count=0,
            locked_until=None,
            password_changed_at=now,
            created_at=now,
            last_login_at=None,
        )
        with self._unit_of_work() as uow:
            uow.users.add(user)
            self._record(uow, AuthEventType.USER_CREATED, user.id, trace_id, _actor(actor_id), now)
            uow.commit()
        return user

    def list_users(
        self, *, limit: int, offset: int, newest_first: bool = False
    ) -> tuple[list[User], int]:
        with self._unit_of_work() as uow:
            return uow.users.list_page(limit, offset, newest_first), uow.users.count()

    def get_user(self, user_id: uuid.UUID) -> User:
        with self._unit_of_work() as uow:
            user = uow.users.get(user_id)
            if user is None:
                raise UserNotFoundError(f"No user {user_id}.")
            return user

    def update_user(
        self,
        *,
        actor_id: uuid.UUID | None,
        user_id: uuid.UUID,
        email: str | None = None,
        role: UserRole | None = None,
        is_active: bool | None = None,
        trace_id: str | None = None,
    ) -> User:
        now = self._clock()
        with self._unit_of_work() as uow:
            active_admins = uow.users.count_active_admins_for_update()
            target = uow.users.get_for_update(user_id)
            if target is None:
                raise UserNotFoundError(f"No user {user_id}.")

            new_email = email.lower() if email is not None else target.email
            new_role = role.value if role is not None else target.role
            new_active = is_active if is_active is not None else target.is_active
            was_active_admin = target.is_active and target.role == UserRole.ADMIN
            stays_active_admin = new_active and new_role == UserRole.ADMIN
            if was_active_admin and not stays_active_admin:
                if actor_id == target.id:
                    raise CannotModifySelfError("An administrator cannot remove their own access.")
                if active_admins - 1 < 1:
                    raise LastAdminError("That would leave no active administrator.")
            if actor_id == target.id and target.is_active and not new_active:
                raise CannotModifySelfError("An administrator cannot deactivate themselves.")

            changed: list[str] = []
            if new_email != target.email:
                target.email = new_email
                changed.append("email")
            if new_role != target.role:
                target.role = new_role
                changed.append("role")
            if new_active != target.is_active:
                target.is_active = new_active
                changed.append("is_active")
                if not new_active:
                    uow.refresh_tokens.revoke_all_for_user(target.id, now)
            if not changed:
                return target

            uow.users.flush()
            detail = {**_actor(actor_id), "changed": changed}
            self._record(uow, AuthEventType.USER_UPDATED, target.id, trace_id, detail, now)
            uow.commit()
            return target

    def reset_password(
        self,
        *,
        actor_id: uuid.UUID | None,
        user_id: uuid.UUID,
        new_password: str,
        must_change_password: bool = True,
        trace_id: str | None = None,
    ) -> None:
        now = self._clock()
        new_hash = self._hasher.hash(new_password)
        with self._unit_of_work() as uow:
            target = uow.users.get_for_update(user_id)
            if target is None:
                raise UserNotFoundError(f"No user {user_id}.")
            target.password_hash = new_hash
            target.password_changed_at = now
            target.must_change_password = must_change_password
            target.failed_login_count = 0
            target.locked_until = None
            uow.refresh_tokens.revoke_all_for_user(target.id, now)
            self._record(
                uow, AuthEventType.PASSWORD_RESET, target.id, trace_id, _actor(actor_id), now
            )
            uow.commit()

    def unlock_user(
        self, *, actor_id: uuid.UUID | None, user_id: uuid.UUID, trace_id: str | None = None
    ) -> None:
        now = self._clock()
        with self._unit_of_work() as uow:
            target = uow.users.get_for_update(user_id)
            if target is None:
                raise UserNotFoundError(f"No user {user_id}.")
            if target.locked_until is None and target.failed_login_count == 0:
                return
            target.locked_until = None
            target.failed_login_count = 0
            self._record(
                uow, AuthEventType.ACCOUNT_UNLOCKED, target.id, trace_id, _actor(actor_id), now
            )
            uow.commit()

    @staticmethod
    def _record(
        uow: AuthUnitOfWork,
        event_type: AuthEventType,
        user_id: uuid.UUID,
        trace_id: str | None,
        detail: dict[str, Any],
        now: datetime,
    ) -> None:
        uow.events.add(
            AuthEvent(
                id=uuid.uuid4(),
                user_id=user_id,
                event_type=event_type.value,
                ip_address=None,
                trace_id=trace_id,
                detail=detail,
                created_at=now,
            )
        )


def _actor(actor_id: uuid.UUID | None) -> dict[str, Any]:
    return {"actor_id": str(actor_id) if actor_id is not None else None}
