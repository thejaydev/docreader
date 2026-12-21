"""In-memory stand-ins for the auth repositories, with commit-or-roll-back behaviour."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Self

from sqlalchemy import inspect

from app.core.errors import DatabaseUnavailableError, EmailTakenError
from app.core.security import (
    PasswordHasher,
    generate_refresh_token,
    generate_reset_token,
    hash_refresh_token,
    hash_reset_token,
)
from app.db.models import (
    AuthEvent,
    ChatMessage,
    ChatSession,
    Document,
    GraphBuild,
    GraphEntity,
    GraphRelation,
    IndexVersion,
    Job,
    PasswordResetToken,
    PendingRegistration,
    Project,
    ProjectDocument,
    ProjectSettings,
    RefreshToken,
    User,
)
from tests.fakes.chats import InMemoryChats
from tests.fakes.documents import InMemoryDocuments, InMemoryJobs
from tests.fakes.graphs import InMemoryGraphs
from tests.fakes.messages import InMemoryMessages
from tests.fakes.projects import InMemoryProjects

NOW = datetime(2026, 12, 19, 9, 30, tzinfo=UTC)
PASSWORD = "Harbour-Lantern-47-Quiet!"
FAST_HASHER = PasswordHasher(time_cost=1, memory_cost_kib=8, parallelism=1)


class FakeClock:
    """A clock the test moves by hand, so expiry and lockout checks are exact."""

    def __init__(self, start: datetime = NOW) -> None:
        self.current = start

    def __call__(self) -> datetime:
        return self.current

    def advance(self, seconds: float = 0, *, days: float = 0) -> None:
        self.current += timedelta(seconds=seconds, days=days)


class SpyPasswordHasher(PasswordHasher):
    """Cheap Argon2 parameters that also count how often each check runs."""

    def __init__(self) -> None:
        super().__init__(time_cost=1, memory_cost_kib=8, parallelism=1)
        self.hash_calls = 0
        self.verify_calls = 0
        self.missing_account_calls = 0

    def hash(self, password: str) -> str:
        self.hash_calls += 1
        return super().hash(password)

    def verify(self, password: str, stored: str) -> bool:
        self.verify_calls += 1
        return super().verify(password, stored)

    def verify_missing_account(self, password: str) -> None:
        self.missing_account_calls += 1
        super().verify_missing_account(password)


def _values(row: Any) -> dict[str, Any]:
    return {column.key: getattr(row, column.key) for column in inspect(type(row)).column_attrs}


def _restore(row: Any, values: dict[str, Any]) -> None:
    for key, value in values.items():
        setattr(row, key, value)


class InMemoryAuthStore:
    """Holds users, refresh tokens and audit events, and lets a test seed or inspect them."""

    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}
        self.tokens: dict[uuid.UUID, RefreshToken] = {}
        self.reset_tokens: dict[uuid.UUID, PasswordResetToken] = {}
        self.pending: dict[uuid.UUID, PendingRegistration] = {}
        self.events: list[AuthEvent] = []
        self.projects: dict[uuid.UUID, Project] = {}
        self.project_settings: dict[uuid.UUID, ProjectSettings] = {}
        self.documents: dict[uuid.UUID, Document] = {}
        self.links: dict[tuple[uuid.UUID, uuid.UUID], ProjectDocument] = {}
        self.versions: dict[uuid.UUID, IndexVersion] = {}
        self.jobs: dict[uuid.UUID, Job] = {}
        self.chats: dict[uuid.UUID, ChatSession] = {}
        self.messages: dict[uuid.UUID, ChatMessage] = {}
        self.graph_builds: dict[uuid.UUID, GraphBuild] = {}
        self.graph_entities: dict[uuid.UUID, GraphEntity] = {}
        self.graph_relations: dict[uuid.UUID, GraphRelation] = {}
        self.fail_commit = False
        self.unavailable = False
        self.commit_count = 0

    def unit_of_work(self) -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(self)

    def add_user(
        self,
        email: str = "priya.shah@vnsgu.ac.in",
        password: str = PASSWORD,
        *,
        role: str = "user",
        hasher: PasswordHasher | None = None,
        **fields: Any,
    ) -> User:
        values: dict[str, Any] = {
            "id": uuid.uuid4(),
            "email": email,
            "password_hash": (hasher or FAST_HASHER).hash(password),
            "role": role,
            "is_active": True,
            "must_change_password": False,
            "failed_login_count": 0,
            "locked_until": None,
            "password_changed_at": NOW,
            "created_at": NOW,
            "last_login_at": None,
        }
        values.update(fields)
        user = User(**values)
        self.users[user.id] = user
        return user

    def add_refresh_token(
        self,
        user: User,
        *,
        family_id: uuid.UUID | None = None,
        created_at: datetime = NOW,
        expires_at: datetime | None = None,
        revoked_at: datetime | None = None,
    ) -> tuple[RefreshToken, str]:
        raw = generate_refresh_token()
        token = RefreshToken(
            id=uuid.uuid4(),
            user_id=user.id,
            token_hash=hash_refresh_token(raw),
            family_id=family_id or uuid.uuid4(),
            expires_at=expires_at or created_at + timedelta(days=7),
            revoked_at=revoked_at,
            created_at=created_at,
        )
        self.tokens[token.id] = token
        return token, raw

    def add_reset_token(
        self,
        user: User,
        *,
        created_at: datetime = NOW,
        expires_at: datetime | None = None,
        used_at: datetime | None = None,
    ) -> tuple[PasswordResetToken, str]:
        raw = generate_reset_token()
        token = PasswordResetToken(
            id=uuid.uuid4(),
            user_id=user.id,
            token_hash=hash_reset_token(raw),
            expires_at=expires_at or created_at + timedelta(minutes=30),
            used_at=used_at,
            created_at=created_at,
        )
        self.reset_tokens[token.id] = token
        return token, raw

    def reset_tokens_of(self, user: User) -> list[PasswordResetToken]:
        return sorted(
            (t for t in self.reset_tokens.values() if t.user_id == user.id),
            key=lambda t: t.created_at,
        )

    def delete_user(self, user: User) -> None:
        """Mimic the database: tokens go with the user, audit events keep a null user."""
        self.users.pop(user.id, None)
        for token_id in [t.id for t in self.tokens.values() if t.user_id == user.id]:
            del self.tokens[token_id]
        for reset_id in [t.id for t in self.reset_tokens.values() if t.user_id == user.id]:
            del self.reset_tokens[reset_id]
        for event in self.events:
            if event.user_id == user.id:
                event.user_id = None

    def tokens_of(self, user: User) -> list[RefreshToken]:
        return sorted(
            (t for t in self.tokens.values() if t.user_id == user.id), key=lambda t: t.created_at
        )

    def active_tokens_of(self, user: User, now: datetime) -> list[RefreshToken]:
        return [t for t in self.tokens_of(user) if t.revoked_at is None and t.expires_at > now]

    def events_of(self, event_type: str) -> list[AuthEvent]:
        return [e for e in self.events if e.event_type == event_type]

    def snapshot(self) -> dict[str, list[tuple[Any, dict[str, Any]]]]:
        return {
            "users": [(u, _values(u)) for u in self.users.values()],
            "tokens": [(t, _values(t)) for t in self.tokens.values()],
            "resets": [(t, _values(t)) for t in self.reset_tokens.values()],
            "pending": [(p, _values(p)) for p in self.pending.values()],
            "events": [(e, _values(e)) for e in self.events],
            "projects": [(p, _values(p)) for p in self.projects.values()],
            "settings": [(s, _values(s)) for s in self.project_settings.values()],
            "documents": [(d, _values(d)) for d in self.documents.values()],
            "links": [(link, _values(link)) for link in self.links.values()],
            "versions": [(v, _values(v)) for v in self.versions.values()],
            "jobs": [(j, _values(j)) for j in self.jobs.values()],
            "chats": [(c, _values(c)) for c in self.chats.values()],
            "messages": [(m, _values(m)) for m in self.messages.values()],
            "builds": [(b, _values(b)) for b in self.graph_builds.values()],
            "entities": [(e, _values(e)) for e in self.graph_entities.values()],
            "facts": [(r, _values(r)) for r in self.graph_relations.values()],
        }

    def restore(self, snapshot: dict[str, list[tuple[Any, dict[str, Any]]]]) -> None:
        for row, values in (
            snapshot["users"]
            + snapshot["tokens"]
            + snapshot["resets"]
            + snapshot["pending"]
            + snapshot["events"]
            + snapshot["projects"]
            + snapshot["settings"]
            + snapshot["documents"]
            + snapshot["links"]
            + snapshot["versions"]
            + snapshot["jobs"]
            + snapshot["chats"]
            + snapshot["messages"]
            + snapshot["builds"]
            + snapshot["entities"]
            + snapshot["facts"]
        ):
            _restore(row, values)
        self.users = {row.id: row for row, _ in snapshot["users"]}
        self.tokens = {row.id: row for row, _ in snapshot["tokens"]}
        self.reset_tokens = {row.id: row for row, _ in snapshot["resets"]}
        self.pending = {row.id: row for row, _ in snapshot["pending"]}
        self.events = [row for row, _ in snapshot["events"]]
        self.projects = {row.id: row for row, _ in snapshot["projects"]}
        self.project_settings = {row.project_id: row for row, _ in snapshot["settings"]}
        self.documents = {row.id: row for row, _ in snapshot["documents"]}
        self.links = {(row.project_id, row.document_id): row for row, _ in snapshot["links"]}
        self.versions = {row.id: row for row, _ in snapshot["versions"]}
        self.jobs = {row.id: row for row, _ in snapshot["jobs"]}
        self.chats = {row.id: row for row, _ in snapshot["chats"]}
        self.messages = {row.id: row for row, _ in snapshot["messages"]}
        self.graph_builds = {row.id: row for row, _ in snapshot["builds"]}
        self.graph_entities = {row.id: row for row, _ in snapshot["entities"]}
        self.graph_relations = {row.id: row for row, _ in snapshot["facts"]}


class _Users:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add(self, user: User) -> None:
        if any(existing.email == user.email for existing in self._store.users.values()):
            raise EmailTakenError("That email address is already registered.")
        if user.id is None:
            user.id = uuid.uuid4()
        self._store.users[user.id] = user

    def get(self, user_id: uuid.UUID) -> User | None:
        return self._store.users.get(user_id)

    def get_for_update(self, user_id: uuid.UUID) -> User | None:
        return self.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        return next((u for u in self._store.users.values() if u.email == email), None)

    def get_by_email_for_update(self, email: str) -> User | None:
        return self.get_by_email(email)

    def list_page(self, limit: int, offset: int, newest_first: bool = False) -> list[User]:
        ordered = sorted(
            self._store.users.values(),
            key=lambda u: (u.created_at, str(u.id)),
            reverse=newest_first,
        )
        return ordered[offset : offset + limit]

    def count(self) -> int:
        return len(self._store.users)

    def count_active(self) -> int:
        return sum(user.is_active for user in self._store.users.values())

    def count_admins(self) -> int:
        return sum(user.role == "admin" for user in self._store.users.values())

    def count_active_admins_for_update(self) -> int:
        return sum(1 for u in self._store.users.values() if u.is_active and u.role == "admin")

    def flush(self) -> None:
        emails = [u.email for u in self._store.users.values()]
        if len(emails) != len(set(emails)):
            raise EmailTakenError("That email address is already registered.")


class _RefreshTokens:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add(self, token: RefreshToken) -> None:
        if token.id is None:
            token.id = uuid.uuid4()
        self._store.tokens[token.id] = token

    def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        return self.get_by_hash_for_update(token_hash)

    def family_has_active_token(self, family_id: uuid.UUID, now: datetime) -> bool:
        return any(
            t.family_id == family_id and t.revoked_at is None and t.expires_at > now
            for t in self._store.tokens.values()
        )

    def get_by_hash_for_update(self, token_hash: str) -> RefreshToken | None:
        return next((t for t in self._store.tokens.values() if t.token_hash == token_hash), None)

    def revoke_family(self, family_id: uuid.UUID, now: datetime) -> None:
        for token in self._store.tokens.values():
            if token.family_id == family_id and token.revoked_at is None:
                token.revoked_at = now

    def revoke_all_for_user(self, user_id: uuid.UUID, now: datetime) -> int:
        revoked = 0
        for token in self._store.tokens.values():
            if token.user_id == user_id and token.revoked_at is None:
                token.revoked_at = now
                revoked += 1
        return revoked

    def family_started_at(self, family_id: uuid.UUID) -> datetime | None:
        created = [t.created_at for t in self._store.tokens.values() if t.family_id == family_id]
        return min(created) if created else None


class _PasswordResets:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add(self, token: PasswordResetToken) -> None:
        if token.id is None:
            token.id = uuid.uuid4()
        self._store.reset_tokens[token.id] = token

    def get_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        return next(
            (t for t in self._store.reset_tokens.values() if t.token_hash == token_hash), None
        )

    def get_by_hash_for_update(self, token_hash: str) -> PasswordResetToken | None:
        return self.get_by_hash(token_hash)

    def invalidate_unused_for_user(self, user_id: uuid.UUID, now: datetime) -> int:
        changed = 0
        for token in self._store.reset_tokens.values():
            if token.user_id == user_id and token.used_at is None:
                token.used_at = now
                changed += 1
        return changed


class _PendingRegistrations:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add(self, pending: PendingRegistration) -> bool:
        if any(p.email == pending.email for p in self._store.pending.values()):
            return False
        if pending.id is None:
            pending.id = uuid.uuid4()
        self._store.pending[pending.id] = pending
        return True

    def get_by_email_for_update(self, email: str) -> PendingRegistration | None:
        return next((p for p in self._store.pending.values() if p.email == email), None)

    def delete(self, pending: PendingRegistration) -> None:
        self._store.pending.pop(pending.id, None)

    def delete_expired(self, now: datetime) -> int:
        expired = [p.id for p in self._store.pending.values() if p.expires_at <= now]
        for pending_id in expired:
            del self._store.pending[pending_id]
        return len(expired)


class _Events:
    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store

    def add(self, event: AuthEvent) -> None:
        if event.id is None:
            event.id = uuid.uuid4()
        self._store.events.append(event)


class InMemoryUnitOfWork:
    """Works like a database transaction: nothing sticks unless commit() is called."""

    def __init__(self, store: InMemoryAuthStore) -> None:
        self._store = store
        self._committed = False
        self._snapshot: dict[str, list[tuple[Any, dict[str, Any]]]] = {}
        self.users = _Users(store)
        self.refresh_tokens = _RefreshTokens(store)
        self.password_resets = _PasswordResets(store)
        self.pending_registrations = _PendingRegistrations(store)
        self.events = _Events(store)
        self.projects = InMemoryProjects(store)
        self.documents = InMemoryDocuments(store)
        self.jobs = InMemoryJobs(store)
        self.chats = InMemoryChats(store)
        self.messages = InMemoryMessages(store)
        self.graphs = InMemoryGraphs(store)

    def __enter__(self) -> Self:
        if self._store.unavailable:
            raise DatabaseUnavailableError("Could not reach the database.")
        self._snapshot = self._store.snapshot()
        return self

    def __exit__(self, *exc_info: object) -> None:  # matches AuthUnitOfWork.__exit__
        if not self._committed:
            self._store.restore(self._snapshot)

    def commit(self) -> None:
        if self._store.fail_commit:
            raise DatabaseUnavailableError("Could not reach the database.")
        self._committed = True
        self._store.commit_count += 1
