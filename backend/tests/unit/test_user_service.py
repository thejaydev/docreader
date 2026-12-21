import uuid
from datetime import timedelta

import pytest

from app.constants.auth import AuthEventType, UserRole
from app.core.errors import (
    CannotModifySelfError,
    DatabaseUnavailableError,
    EmailTakenError,
    LastAdminError,
    UserNotFoundError,
)
from app.services.auth import AuthService
from app.services.users import UserService
from tests.fakes.auth import NOW, PASSWORD, FakeClock, InMemoryAuthStore, SpyPasswordHasher

TRACE = "0f8b3c1e5a7d4b2c9e6f1a3d5c7b9e2f"
NEW_EMAIL = "arjun.mehta@vnsgu.ac.in"
NEW_PASSWORD = "Copper-Window-82-Slowly!"


class TestCreateUser:
    def test_stores_a_lowercase_email_a_real_hash_and_the_forced_change_flag(
        self, user_service: UserService, store: InMemoryAuthStore, hasher: SpyPasswordHasher
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")

        user = user_service.create_user(
            actor_id=admin.id, email="Arjun.Mehta@VNSGU.ac.in", password=PASSWORD, trace_id=TRACE
        )

        assert user.email == NEW_EMAIL
        assert user.role == "user"
        assert user.must_change_password is True
        assert user.is_active is True
        assert user.created_at == NOW
        assert PASSWORD not in user.password_hash
        assert hasher.verify(PASSWORD, user.password_hash)

    def test_can_create_another_admin(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")

        user = user_service.create_user(
            actor_id=admin.id,
            email=NEW_EMAIL,
            password=PASSWORD,
            role=UserRole.ADMIN,
            must_change_password=False,
        )

        assert (user.role, user.must_change_password) == ("admin", False)

    def test_audits_who_created_whom(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")

        user = user_service.create_user(
            actor_id=admin.id, email=NEW_EMAIL, password=PASSWORD, trace_id=TRACE
        )

        (event,) = store.events_of(AuthEventType.USER_CREATED)
        assert event.user_id == user.id
        assert event.detail == {"actor_id": str(admin.id)}
        assert event.trace_id == TRACE
        assert PASSWORD not in str(event.detail)

    def test_a_system_caller_with_no_actor_is_allowed_for_the_bootstrap_script(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        user_service.create_user(actor_id=None, email=NEW_EMAIL, password=PASSWORD)

        (event,) = store.events_of(AuthEventType.USER_CREATED)
        assert event.detail == {"actor_id": None}

    @pytest.mark.parametrize("email", [NEW_EMAIL, "ARJUN.MEHTA@VNSGU.AC.IN"])
    def test_a_duplicate_email_in_any_case_is_refused_and_nothing_is_saved(
        self, user_service: UserService, store: InMemoryAuthStore, email: str
    ) -> None:
        store.add_user(NEW_EMAIL)

        with pytest.raises(EmailTakenError):
            user_service.create_user(actor_id=None, email=email, password=PASSWORD)

        assert len(store.users) == 1
        assert store.events_of(AuthEventType.USER_CREATED) == []

    def test_a_database_failure_creates_nothing(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        store.fail_commit = True

        with pytest.raises(DatabaseUnavailableError):
            user_service.create_user(actor_id=None, email=NEW_EMAIL, password=PASSWORD)

        assert store.users == {}


class TestListAndGet:
    def test_pages_are_ordered_by_creation_time_then_id_and_cover_everyone_once(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        same_moment = NOW
        for number in range(7):
            store.add_user(f"student{number}@vnsgu.ac.in", created_at=same_moment)
        store.add_user("earlier@vnsgu.ac.in", created_at=NOW - timedelta(days=1))

        first, total = user_service.list_users(limit=3, offset=0)
        second, _ = user_service.list_users(limit=3, offset=3)
        third, _ = user_service.list_users(limit=3, offset=6)
        seen = [u.id for u in first + second + third]

        assert total == 8
        assert first[0].email == "earlier@vnsgu.ac.in"
        assert len(seen) == len(set(seen)) == 8

    def test_an_offset_past_the_end_gives_an_empty_page_with_the_true_total(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        store.add_user()

        items, total = user_service.list_users(limit=20, offset=50)

        assert (items, total) == ([], 1)

    def test_get_user_returns_the_user_or_raises(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        user = store.add_user()

        assert user_service.get_user(user.id).email == user.email
        with pytest.raises(UserNotFoundError):
            user_service.get_user(uuid.uuid4())


class TestUpdateUser:
    def test_changing_the_role_is_saved_and_audited_by_field_name_only(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(NEW_EMAIL)

        updated = user_service.update_user(
            actor_id=admin.id, user_id=target.id, role=UserRole.ADMIN, trace_id=TRACE
        )

        assert updated.role == "admin"
        (event,) = store.events_of(AuthEventType.USER_UPDATED)
        assert event.user_id == target.id
        assert event.detail == {"actor_id": str(admin.id), "changed": ["role"]}

    def test_changing_the_email_lowercases_it(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(NEW_EMAIL)

        user_service.update_user(actor_id=admin.id, user_id=target.id, email="Arjun.M@VNSGU.ac.in")

        assert target.email == "arjun.m@vnsgu.ac.in"

    def test_an_email_already_taken_by_someone_else_is_refused_and_rolled_back(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(NEW_EMAIL)

        with pytest.raises(EmailTakenError):
            user_service.update_user(
                actor_id=admin.id, user_id=target.id, email="MEERA.IYER@vnsgu.ac.in"
            )

        assert target.email == NEW_EMAIL

    def test_setting_the_same_email_again_is_a_quiet_no_op(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(NEW_EMAIL)

        user_service.update_user(actor_id=admin.id, user_id=target.id, email=NEW_EMAIL)

        assert store.events_of(AuthEventType.USER_UPDATED) == []

    def test_deactivating_signs_the_user_out_everywhere(
        self,
        user_service: UserService,
        auth_service: AuthService,
        store: InMemoryAuthStore,
        clock: FakeClock,
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(NEW_EMAIL)
        auth_service.login(NEW_EMAIL, PASSWORD)
        auth_service.login(NEW_EMAIL, PASSWORD)

        user_service.update_user(actor_id=admin.id, user_id=target.id, is_active=False)

        assert target.is_active is False
        assert store.active_tokens_of(target, clock()) == []

    def test_reactivating_restores_the_ability_to_log_in(
        self,
        user_service: UserService,
        auth_service: AuthService,
        store: InMemoryAuthStore,
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(NEW_EMAIL, is_active=False)

        user_service.update_user(actor_id=admin.id, user_id=target.id, is_active=True)

        assert auth_service.login(NEW_EMAIL, PASSWORD).user.id == target.id

    def test_an_unknown_user_is_not_found(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")

        with pytest.raises(UserNotFoundError):
            user_service.update_user(actor_id=admin.id, user_id=uuid.uuid4(), is_active=False)

    @pytest.mark.parametrize(
        "change", [{"role": UserRole.USER}, {"is_active": False}], ids=["demote", "deactivate"]
    )
    def test_an_admin_cannot_demote_or_deactivate_themselves(
        self, user_service: UserService, store: InMemoryAuthStore, change: dict[str, object]
    ) -> None:
        store.add_user("second.admin@vnsgu.ac.in", role="admin")
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")

        with pytest.raises(CannotModifySelfError):
            user_service.update_user(actor_id=admin.id, user_id=admin.id, **change)  # type: ignore[arg-type]

        assert (admin.role, admin.is_active) == ("admin", True)

    def test_an_admin_may_still_change_their_own_email(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")

        user_service.update_user(actor_id=admin.id, user_id=admin.id, email="meera@vnsgu.ac.in")

        assert admin.email == "meera@vnsgu.ac.in"

    @pytest.mark.parametrize(
        "change", [{"role": UserRole.USER}, {"is_active": False}], ids=["demote", "deactivate"]
    )
    def test_the_last_active_admin_can_never_be_removed(
        self, user_service: UserService, store: InMemoryAuthStore, change: dict[str, object]
    ) -> None:
        only_admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        store.add_user("inactive.admin@vnsgu.ac.in", role="admin", is_active=False)

        with pytest.raises(LastAdminError):
            user_service.update_user(
                actor_id=uuid.uuid4(),
                user_id=only_admin.id,
                **change,  # type: ignore[arg-type]
            )

        assert (only_admin.role, only_admin.is_active) == ("admin", True)

    def test_a_database_failure_changes_nothing(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(NEW_EMAIL)
        store.fail_commit = True

        with pytest.raises(DatabaseUnavailableError):
            user_service.update_user(actor_id=admin.id, user_id=target.id, role=UserRole.ADMIN)

        assert target.role == "user"


class TestResetPassword:
    def test_sets_a_new_password_forces_a_change_and_signs_everyone_out(
        self,
        user_service: UserService,
        auth_service: AuthService,
        store: InMemoryAuthStore,
        clock: FakeClock,
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(NEW_EMAIL)
        auth_service.login(NEW_EMAIL, PASSWORD)
        clock.advance(60)

        user_service.reset_password(
            actor_id=admin.id, user_id=target.id, new_password=NEW_PASSWORD, trace_id=TRACE
        )

        assert target.must_change_password is True
        assert target.password_changed_at == clock()
        assert store.active_tokens_of(target, clock()) == []
        assert auth_service.login(NEW_EMAIL, NEW_PASSWORD).user.id == target.id
        (event,) = store.events_of(AuthEventType.PASSWORD_RESET)
        assert event.detail == {"actor_id": str(admin.id)}
        assert NEW_PASSWORD not in str(event.detail)

    def test_the_forced_change_can_be_turned_off(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(NEW_EMAIL)

        user_service.reset_password(
            actor_id=admin.id,
            user_id=target.id,
            new_password=NEW_PASSWORD,
            must_change_password=False,
        )

        assert target.must_change_password is False

    def test_a_reset_also_clears_a_lockout(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(
            NEW_EMAIL, failed_login_count=5, locked_until=NOW + timedelta(minutes=10)
        )

        user_service.reset_password(actor_id=admin.id, user_id=target.id, new_password=NEW_PASSWORD)

        assert (target.failed_login_count, target.locked_until) == (0, None)

    def test_an_admin_may_reset_their_own_password(
        self, user_service: UserService, store: InMemoryAuthStore, clock: FakeClock
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")

        user_service.reset_password(actor_id=admin.id, user_id=admin.id, new_password=NEW_PASSWORD)

        assert store.active_tokens_of(admin, clock()) == []

    def test_an_unknown_user_is_not_found(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        with pytest.raises(UserNotFoundError):
            user_service.reset_password(
                actor_id=None, user_id=uuid.uuid4(), new_password=NEW_PASSWORD
            )

    def test_a_database_failure_keeps_the_old_password(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        target = store.add_user(NEW_EMAIL)
        old_hash = target.password_hash
        store.fail_commit = True

        with pytest.raises(DatabaseUnavailableError):
            user_service.reset_password(actor_id=None, user_id=target.id, new_password=NEW_PASSWORD)

        assert target.password_hash == old_hash


class TestUnlock:
    def test_clears_the_lock_and_audits_the_actor(
        self, user_service: UserService, auth_service: AuthService, store: InMemoryAuthStore
    ) -> None:
        admin = store.add_user("meera.iyer@vnsgu.ac.in", role="admin")
        target = store.add_user(
            NEW_EMAIL, failed_login_count=5, locked_until=NOW + timedelta(minutes=10)
        )

        user_service.unlock_user(actor_id=admin.id, user_id=target.id, trace_id=TRACE)

        assert (target.failed_login_count, target.locked_until) == (0, None)
        (event,) = store.events_of(AuthEventType.ACCOUNT_UNLOCKED)
        assert (event.user_id, event.detail) == (target.id, {"actor_id": str(admin.id)})
        assert auth_service.login(NEW_EMAIL, PASSWORD).user.id == target.id

    def test_unlocking_an_account_that_is_not_locked_is_quietly_fine(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        target = store.add_user(NEW_EMAIL)

        user_service.unlock_user(actor_id=None, user_id=target.id)

        assert store.events_of(AuthEventType.ACCOUNT_UNLOCKED) == []

    def test_unlocking_does_not_reactivate_a_disabled_account(
        self, user_service: UserService, store: InMemoryAuthStore
    ) -> None:
        target = store.add_user(
            NEW_EMAIL,
            is_active=False,
            failed_login_count=5,
            locked_until=NOW + timedelta(minutes=10),
        )

        user_service.unlock_user(actor_id=None, user_id=target.id)

        assert target.is_active is False

    def test_an_unknown_user_is_not_found(self, user_service: UserService) -> None:
        with pytest.raises(UserNotFoundError):
            user_service.unlock_user(actor_id=None, user_id=uuid.uuid4())
