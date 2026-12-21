import pytest

from app.constants.auth import AuthEventType
from app.core.errors import DatabaseUnavailableError
from scripts.create_admin import main
from tests.fakes.auth import FakeClock, InMemoryAuthStore, SpyPasswordHasher

EMAIL = "meera.iyer@vnsgu.ac.in"
PASSWORD = "Harbour-Lantern-47-Quiet!"


class Terminal:
    """Scripted keyboard and screen for the command."""

    def __init__(self, *typed: str, interactive: bool = True) -> None:
        self._typed = list(typed)
        self.interactive = interactive
        self.prompts: list[str] = []
        self.output: list[str] = []

    def read_password(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self._typed.pop(0)

    def write(self, text: str) -> None:
        self.output.append(text)

    @property
    def screen(self) -> str:
        return "\n".join(self.output + self.prompts)


def run(
    store: InMemoryAuthStore,
    terminal: Terminal,
    argv: list[str] | None = None,
    environ: dict[str, str] | None = None,
) -> int:
    return main(
        argv if argv is not None else ["--email", EMAIL],
        read_password=terminal.read_password,
        is_interactive=lambda: terminal.interactive,
        write=terminal.write,
        environ=environ or {},
        unit_of_work=store.unit_of_work,
        hasher=SpyPasswordHasher(),
        clock=FakeClock(),
    )


def test_creates_an_admin_who_must_change_the_password_at_first_login(
    store: InMemoryAuthStore,
) -> None:
    terminal = Terminal(PASSWORD, PASSWORD)

    assert run(store, terminal) == 0

    (admin,) = store.users.values()
    assert (admin.email, admin.role, admin.must_change_password) == (EMAIL, "admin", True)
    assert len(store.events_of(AuthEventType.USER_CREATED)) == 1


def test_the_password_is_typed_twice_and_never_printed(store: InMemoryAuthStore) -> None:
    terminal = Terminal(PASSWORD, PASSWORD)

    run(store, terminal)

    assert len(terminal.prompts) == 2
    assert PASSWORD not in terminal.screen


def test_a_mismatched_confirmation_creates_nothing(store: InMemoryAuthStore) -> None:
    terminal = Terminal(PASSWORD, "Copper-Window-82-Slowly!")

    assert run(store, terminal) == 1

    assert store.users == {}
    assert "match" in terminal.screen.lower()


def test_a_weak_password_is_refused(store: InMemoryAuthStore) -> None:
    terminal = Terminal("short-pw-1", "short-pw-1")

    assert run(store, terminal) == 1

    assert store.users == {}
    assert "12" in terminal.screen


def test_an_email_that_already_exists_is_refused_in_any_case(store: InMemoryAuthStore) -> None:
    store.add_user(EMAIL, role="admin")
    terminal = Terminal(PASSWORD, PASSWORD)

    assert run(store, terminal, ["--email", "Meera.Iyer@VNSGU.ac.in"]) == 1

    assert len(store.users) == 1
    assert "already" in terminal.screen.lower()


def test_a_malformed_email_is_refused(store: InMemoryAuthStore) -> None:
    terminal = Terminal(PASSWORD, PASSWORD)

    assert run(store, terminal, ["--email", "meera@@vnsgu"]) == 1

    assert store.users == {}


def test_a_password_on_the_command_line_is_not_accepted_at_all(store: InMemoryAuthStore) -> None:
    with pytest.raises(SystemExit) as raised:
        run(store, Terminal(), ["--email", EMAIL, "--password", PASSWORD])

    assert raised.value.code == 2


def test_without_a_terminal_or_an_environment_password_it_stops(
    store: InMemoryAuthStore,
) -> None:
    terminal = Terminal(interactive=False)

    assert run(store, terminal) == 2

    assert store.users == {}
    assert terminal.prompts == []


def test_without_a_terminal_the_password_may_come_from_the_environment(
    store: InMemoryAuthStore,
) -> None:
    terminal = Terminal(interactive=False)

    assert run(store, terminal, environ={"ADMIN_PASSWORD": PASSWORD}) == 0

    assert len(store.users) == 1
    assert PASSWORD not in terminal.screen


def test_an_unreachable_database_is_a_clean_message_and_a_distinct_exit_code(
    store: InMemoryAuthStore,
) -> None:
    store.unavailable = True
    terminal = Terminal(PASSWORD, PASSWORD)

    assert run(store, terminal) == 3

    assert "database" in terminal.screen.lower()
    assert "Traceback" not in terminal.screen


def test_a_database_failure_at_save_time_creates_nothing(store: InMemoryAuthStore) -> None:
    store.fail_commit = True

    assert run(store, Terminal(PASSWORD, PASSWORD)) == 3

    assert store.users == {}


def test_the_database_error_class_is_what_the_service_raises(store: InMemoryAuthStore) -> None:
    store.unavailable = True
    with pytest.raises(DatabaseUnavailableError), store.unit_of_work():
        pass
