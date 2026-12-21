import uuid
from datetime import datetime

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import EmailTakenError
from app.db.models import AuthEvent, PasswordResetToken, PendingRegistration, RefreshToken, User

EMAIL_CONSTRAINT = "uq_users_email"


def violated_constraint(error: IntegrityError) -> str | None:
    diagnostics = getattr(error.orig, "diag", None)
    return getattr(diagnostics, "constraint_name", None)


class SqlUserRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, user: User) -> None:
        self._session.add(user)
        self.flush()

    def flush(self) -> None:
        try:
            self._session.flush()
        except IntegrityError as error:
            if violated_constraint(error) == EMAIL_CONSTRAINT:
                raise EmailTakenError("The email address is already registered.") from error
            raise

    def get(self, user_id: uuid.UUID) -> User | None:
        return self._session.get(User, user_id)

    def get_for_update(self, user_id: uuid.UUID) -> User | None:
        statement = (
            select(User)
            .where(User.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.scalars(statement).first()

    def get_by_email(self, email: str) -> User | None:
        return self._session.scalars(select(User).where(User.email == email)).first()

    def get_by_email_for_update(self, email: str) -> User | None:
        statement = (
            select(User)
            .where(User.email == email)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.scalars(statement).first()

    def list_page(self, limit: int, offset: int, newest_first: bool = False) -> list[User]:
        order = (
            (User.created_at.desc(), User.id.desc()) if newest_first else (User.created_at, User.id)
        )
        statement = select(User).order_by(*order).limit(limit).offset(offset)
        return list(self._session.scalars(statement))

    def count(self) -> int:
        return self._session.scalar(select(func.count()).select_from(User)) or 0

    def count_active(self) -> int:
        statement = select(func.count()).select_from(User).where(User.is_active.is_(True))
        return self._session.scalar(statement) or 0

    def count_admins(self) -> int:
        statement = select(func.count()).select_from(User).where(User.role == "admin")
        return self._session.scalar(statement) or 0

    def count_active_admins_for_update(self) -> int:
        """Lock every active admin row, in id order, and say how many there are."""
        statement = (
            select(User.id)
            .where(User.role == "admin", User.is_active.is_(True))
            .order_by(User.id)
            .with_for_update()
        )
        return len(self._session.execute(statement).all())


class SqlRefreshTokenRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, token: RefreshToken) -> None:
        self._session.add(token)

    def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        statement = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        return self._session.scalars(statement).first()

    def get_by_hash_for_update(self, token_hash: str) -> RefreshToken | None:
        statement = (
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.scalars(statement).first()

    def family_has_active_token(self, family_id: uuid.UUID, now: datetime) -> bool:
        statement = (
            select(RefreshToken.id)
            .where(
                RefreshToken.family_id == family_id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .limit(1)
        )
        return self._session.scalars(statement).first() is not None

    def revoke_family(self, family_id: uuid.UUID, now: datetime) -> None:
        statement = (
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
            .execution_options(synchronize_session="fetch")
        )
        self._session.execute(statement)

    def revoke_all_for_user(self, user_id: uuid.UUID, now: datetime) -> int:
        statement = (
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
            .execution_options(synchronize_session="fetch")
        )
        return int(self._session.execute(statement).rowcount)  # type: ignore[attr-defined]

    def family_started_at(self, family_id: uuid.UUID) -> datetime | None:
        statement = select(func.min(RefreshToken.created_at)).where(
            RefreshToken.family_id == family_id
        )
        return self._session.scalar(statement)


class SqlAuthEventRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, event: AuthEvent) -> None:
        self._session.add(event)


class SqlPasswordResetTokenRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, token: PasswordResetToken) -> None:
        self._session.add(token)

    def get_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        statement = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        return self._session.scalars(statement).first()

    def get_by_hash_for_update(self, token_hash: str) -> PasswordResetToken | None:
        statement = (
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == token_hash)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.scalars(statement).first()

    def invalidate_unused_for_user(self, user_id: uuid.UUID, now: datetime) -> int:
        statement = (
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None))
            .values(used_at=now)
            .execution_options(synchronize_session="fetch")
        )
        return int(self._session.execute(statement).rowcount)  # type: ignore[attr-defined]


class SqlPendingRegistrationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, pending: PendingRegistration) -> bool:
        """One atomic INSERT: of several simultaneous sign-ups for an address, exactly one wins."""
        statement = (
            postgres_insert(PendingRegistration)
            .values(
                id=pending.id,
                email=pending.email,
                password_hash=pending.password_hash,
                code_hash=pending.code_hash,
                expires_at=pending.expires_at,
                attempts=pending.attempts,
                send_count=pending.send_count,
                last_sent_at=pending.last_sent_at,
                created_at=pending.created_at,
            )
            .on_conflict_do_nothing(index_elements=["email"])
            .returning(PendingRegistration.id)
        )
        return self._session.execute(statement).first() is not None

    def get_by_email_for_update(self, email: str) -> PendingRegistration | None:
        statement = (
            select(PendingRegistration)
            .where(PendingRegistration.email == email)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self._session.scalars(statement).first()

    def delete(self, pending: PendingRegistration) -> None:
        self._session.delete(pending)
        self._session.flush()

    def delete_expired(self, now: datetime) -> int:
        statement = delete(PendingRegistration).where(PendingRegistration.expires_at <= now)
        return int(self._session.execute(statement).rowcount)  # type: ignore[attr-defined]
