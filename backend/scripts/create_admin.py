"""Create the first administrator. Run once after the migrations:

    python -m scripts.create_admin --email you@example.com

The password is asked for twice at the terminal and is never accepted as an argument or
printed. Without a terminal (Docker, CI), set ADMIN_PASSWORD in the environment instead.
"""

import argparse
import getpass
import os
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from pydantic import TypeAdapter, ValidationError

from app.constants.auth import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, UserRole
from app.core.config import load_settings
from app.core.errors import ConfigurationError, DatabaseUnavailableError, EmailTakenError
from app.core.security import PasswordHasher
from app.db.database import Database
from app.repositories.protocols import UnitOfWorkFactory
from app.schemas.fields import Email, NewPassword
from app.services.users import UserService

EXIT_OK = 0
EXIT_REFUSED = 1
EXIT_NO_PASSWORD_SOURCE = 2
EXIT_UNAVAILABLE = 3
PASSWORD_ENV_VAR = "ADMIN_PASSWORD"  # noqa: S105  (the name of the variable, not a password)


def main(
    argv: list[str] | None = None,
    *,
    read_password: Callable[[str], str] = getpass.getpass,
    is_interactive: Callable[[], bool] = lambda: sys.stdin.isatty(),
    write: Callable[[str], None] = print,
    environ: Mapping[str, str] = os.environ,
    unit_of_work: UnitOfWorkFactory | None = None,
    hasher: PasswordHasher | None = None,
    clock: Callable[[], datetime] | None = None,
) -> int:
    parser = argparse.ArgumentParser(description="Create the first administrator account.")
    parser.add_argument("--email", required=True, help="the administrator's login email")
    arguments = parser.parse_args(argv)

    try:
        email = TypeAdapter(Email).validate_python(arguments.email)
    except ValidationError:
        write("That does not look like a valid email address.")
        return EXIT_REFUSED

    password = _obtain_password(read_password, is_interactive, write, environ)
    if isinstance(password, int):
        return password

    try:
        TypeAdapter(NewPassword).validate_python(password)
    except ValidationError:
        write(
            f"The password must be {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters and "
            "include a lowercase letter, an uppercase letter, a number and a special character."
        )
        return EXIT_REFUSED

    try:
        factory = unit_of_work or _database_unit_of_work()
        service = UserService(
            unit_of_work=factory,
            hasher=hasher or PasswordHasher(),
            clock=clock or (lambda: datetime.now(UTC)),
        )
        service.create_user(
            actor_id=None,
            email=email,
            password=password,
            role=UserRole.ADMIN,
            must_change_password=True,
        )
    except EmailTakenError:
        write("An account with that email address already exists.")
        return EXIT_REFUSED
    except DatabaseUnavailableError, ConfigurationError:
        write(
            "Could not reach the database. Start it with `docker compose up -d` "
            "and check DATABASE_URL in .env."
        )
        return EXIT_UNAVAILABLE

    write(f"Created administrator {email}. They must change the password at first login.")
    return EXIT_OK


def _obtain_password(
    read_password: Callable[[str], str],
    is_interactive: Callable[[], bool],
    write: Callable[[str], None],
    environ: Mapping[str, str],
) -> str | int:
    if is_interactive():
        first = read_password("Password: ")
        if read_password("Repeat password: ") != first:
            write("The two passwords do not match.")
            return EXIT_REFUSED
        return first
    from_environment = environ.get(PASSWORD_ENV_VAR)
    if from_environment:
        return from_environment
    write(f"No terminal to ask on. Set {PASSWORD_ENV_VAR} in the environment instead.")
    return EXIT_NO_PASSWORD_SOURCE


def _database_unit_of_work() -> UnitOfWorkFactory:
    settings = load_settings()
    return Database(settings.database_url.get_secret_value()).unit_of_work


if __name__ == "__main__":
    raise SystemExit(main())
