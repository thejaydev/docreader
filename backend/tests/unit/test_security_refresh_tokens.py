import base64
import re

from app.core.security import generate_refresh_token, hash_refresh_token


def test_a_token_carries_at_least_256_bits_of_randomness() -> None:
    token = generate_refresh_token()
    padding = "=" * (-len(token) % 4)

    assert len(base64.urlsafe_b64decode(token + padding)) >= 32


def test_a_token_is_safe_to_put_in_a_cookie() -> None:
    assert re.fullmatch(r"[A-Za-z0-9_-]+", generate_refresh_token())


def test_ten_thousand_tokens_are_all_different() -> None:
    assert len({generate_refresh_token() for _ in range(10_000)}) == 10_000


def test_the_stored_hash_is_64_hex_characters() -> None:
    assert re.fullmatch(r"[0-9a-f]{64}", hash_refresh_token(generate_refresh_token()))


def test_the_same_token_always_gives_the_same_hash() -> None:
    token = generate_refresh_token()

    assert hash_refresh_token(token) == hash_refresh_token(token)


def test_different_tokens_give_different_hashes() -> None:
    assert hash_refresh_token(generate_refresh_token()) != hash_refresh_token(
        generate_refresh_token()
    )


def test_the_hash_does_not_contain_the_token() -> None:
    token = generate_refresh_token()

    assert token not in hash_refresh_token(token)


def test_hashing_a_malformed_cookie_value_does_not_raise() -> None:
    for junk in ["", " ", "x" * 100_000, "\x00", "日本語", "a.b.c"]:
        assert len(hash_refresh_token(junk)) == 64
