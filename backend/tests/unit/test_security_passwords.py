import time

import pytest

from app.core.security import PasswordHasher

PASSWORD = "Harbour-Lantern-47-Quiet!"
OTHER_PASSWORD = "Copper-Window-82-Slowly!"


@pytest.fixture
def hasher() -> PasswordHasher:
    """Cheap parameters keep the suite fast; the default-parameter test below uses the real ones."""
    return PasswordHasher(time_cost=1, memory_cost_kib=8, parallelism=1)


def test_a_hash_verifies_against_the_password_it_was_made_from(hasher: PasswordHasher) -> None:
    assert hasher.verify(PASSWORD, hasher.hash(PASSWORD)) is True


def test_a_different_password_does_not_verify(hasher: PasswordHasher) -> None:
    assert hasher.verify(OTHER_PASSWORD, hasher.hash(PASSWORD)) is False


def test_the_same_password_gets_a_different_hash_each_time(hasher: PasswordHasher) -> None:
    assert hasher.hash(PASSWORD) != hasher.hash(PASSWORD)


def test_the_stored_value_is_argon2id_and_never_contains_the_password(
    hasher: PasswordHasher,
) -> None:
    stored = hasher.hash(PASSWORD)

    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored


def test_the_default_parameters_meet_the_owasp_minimum() -> None:
    stored = PasswordHasher().hash(PASSWORD)

    assert "m=19456" in stored or "m=65536" in stored
    assert "t=2" in stored or "t=3" in stored


@pytest.mark.parametrize(
    "stored",
    [
        "",
        "not-a-hash",
        "$argon2id$v=19$m=8,t=1,p=1$c2FsdA$",
        "$2b$12$abcdefghijklmnopqrstuv",
        "\x00",
    ],
)
def test_a_corrupted_or_foreign_hash_fails_verification_instead_of_raising(
    hasher: PasswordHasher, stored: str
) -> None:
    assert hasher.verify(PASSWORD, stored) is False


@pytest.mark.parametrize(
    "password",
    ["x" * 128, "pässwörd-日本語-🔑-ok", "é-composed-vs-decomposed", "has a null \x00 byte inside"],
    ids=["max length", "unicode", "combining mark", "nul byte"],
)
def test_awkward_passwords_round_trip(hasher: PasswordHasher, password: str) -> None:
    assert hasher.verify(password, hasher.hash(password)) is True


def test_composed_and_decomposed_unicode_are_treated_as_the_same_password(
    hasher: PasswordHasher,
) -> None:
    composed = "caf\u00e9-lantern-2026"
    decomposed = "cafe\u0301-lantern-2026"
    assert composed != decomposed

    assert hasher.verify(decomposed, hasher.hash(composed)) is True


def test_a_hash_made_with_weaker_parameters_is_flagged_for_upgrade() -> None:
    weak = PasswordHasher(time_cost=1, memory_cost_kib=8, parallelism=1)
    stronger = PasswordHasher(time_cost=2, memory_cost_kib=16, parallelism=1)

    assert stronger.needs_rehash(weak.hash(PASSWORD)) is True
    assert stronger.needs_rehash(stronger.hash(PASSWORD)) is False


def test_an_unreadable_hash_is_flagged_for_upgrade_not_raised(hasher: PasswordHasher) -> None:
    assert hasher.needs_rehash("not-a-hash") is True


def test_checking_a_missing_account_costs_about_as_much_as_checking_a_real_one() -> None:
    real_cost = PasswordHasher()
    stored = real_cost.hash(PASSWORD)

    started = time.perf_counter()
    real_cost.verify(OTHER_PASSWORD, stored)
    real_time = time.perf_counter() - started
    started = time.perf_counter()
    real_cost.verify_missing_account(OTHER_PASSWORD)
    dummy_time = time.perf_counter() - started

    assert dummy_time > real_time * 0.5


def test_the_longest_allowed_password_hashes_in_bounded_time() -> None:
    hasher = PasswordHasher()

    started = time.perf_counter()
    hasher.hash("x" * 128)

    assert time.perf_counter() - started < 2.0
