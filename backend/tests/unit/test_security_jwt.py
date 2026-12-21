import base64
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest

from app.constants.auth import JWT_AUDIENCE, JWT_ISSUER, UserRole
from app.core.errors import TokenExpiredError, TokenInvalidError
from app.core.security import AccessTokenCodec

SECRET = "k7Vq2mXr9TzB4nLw8YcHd3FjA6sPe1UgZo5Rt0QiNx"
USER_ID = uuid.UUID("0b6f2d3e-7a41-4c58-9a1e-5d2c8f4b1e70")
NOW = datetime(2026, 12, 19, 9, 30, tzinfo=UTC)
TTL_SECONDS = 900


@pytest.fixture
def codec() -> AccessTokenCodec:
    return AccessTokenCodec(secret=SECRET, ttl_seconds=TTL_SECONDS)


def valid_claims() -> dict[str, Any]:
    issued = int(NOW.timestamp())
    return {
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "sub": str(USER_ID),
        "role": "user",
        "typ": "access",
        "jti": uuid.uuid4().hex,
        "iat": issued,
        "exp": issued + TTL_SECONDS,
    }


def forge(
    secret: str = SECRET,
    algorithm: str = "HS256",
    drop: tuple[str, ...] = (),
    **overrides: Any,
) -> str:
    claims = {**valid_claims(), **overrides}
    for name in drop:
        claims.pop(name)
    return jwt.encode(claims, secret, algorithm=algorithm)


def test_a_token_round_trips_its_claims(codec: AccessTokenCodec) -> None:
    claims = codec.decode(codec.encode(USER_ID, UserRole.ADMIN, now=NOW), now=NOW)

    assert claims.user_id == USER_ID
    assert claims.role is UserRole.ADMIN
    assert claims.issued_at == NOW
    assert claims.expires_at == NOW + timedelta(seconds=TTL_SECONDS)
    assert len(claims.token_id) >= 16


def test_every_token_gets_its_own_id(codec: AccessTokenCodec) -> None:
    first = codec.decode(codec.encode(USER_ID, UserRole.USER, now=NOW), now=NOW)
    second = codec.decode(codec.encode(USER_ID, UserRole.USER, now=NOW), now=NOW)

    assert first.token_id != second.token_id


def test_the_payload_holds_only_the_expected_claims(codec: AccessTokenCodec) -> None:
    payload = jwt.decode(
        codec.encode(USER_ID, UserRole.USER, now=NOW), options={"verify_signature": False}
    )

    assert set(payload) == {"iss", "aud", "sub", "role", "typ", "jti", "iat", "exp"}


def test_a_token_is_accepted_one_second_before_it_expires(codec: AccessTokenCodec) -> None:
    token = codec.encode(USER_ID, UserRole.USER, now=NOW)

    codec.decode(token, now=NOW + timedelta(seconds=TTL_SECONDS - 1))


@pytest.mark.parametrize("seconds_late", [0, 1, 3600])
def test_a_token_is_rejected_from_the_moment_it_expires(
    codec: AccessTokenCodec, seconds_late: int
) -> None:
    token = codec.encode(USER_ID, UserRole.USER, now=NOW)

    with pytest.raises(TokenExpiredError):
        codec.decode(token, now=NOW + timedelta(seconds=TTL_SECONDS + seconds_late))


FORGERIES = {
    "wrong secret": lambda: forge(secret="Z" * 43),
    "unsigned (alg none)": lambda: jwt.encode(valid_claims(), "", algorithm="none"),
    "other signing algorithm": lambda: forge(algorithm="HS384"),
    "wrong issuer": lambda: forge(iss="someone-else"),
    "wrong audience": lambda: forge(aud="another-api"),
    "refresh type": lambda: forge(typ="refresh"),
    "unknown role": lambda: forge(role="superuser"),
    "subject is not a uuid": lambda: forge(sub="1 OR 1=1"),
    "not valid yet": lambda: forge(nbf=int(NOW.timestamp()) + 60),
    "issued in the future": lambda: forge(iat=int(NOW.timestamp()) + 60),
    "no expiry": lambda: forge(drop=("exp",)),
    "no subject": lambda: forge(drop=("sub",)),
    "no token id": lambda: forge(drop=("jti",)),
    "no issuer": lambda: forge(drop=("iss",)),
    "no audience": lambda: forge(drop=("aud",)),
    "no role": lambda: forge(drop=("role",)),
    "no type": lambda: forge(drop=("typ",)),
    "no issued-at": lambda: forge(drop=("iat",)),
}


@pytest.mark.parametrize("make_token", FORGERIES.values(), ids=FORGERIES.keys())
def test_a_forged_or_incomplete_token_is_invalid_not_expired(
    codec: AccessTokenCodec, make_token: Any
) -> None:
    with pytest.raises(TokenInvalidError) as raised:
        codec.decode(make_token(), now=NOW)

    assert not isinstance(raised.value, TokenExpiredError)


def test_changing_the_role_in_the_payload_breaks_the_signature(codec: AccessTokenCodec) -> None:
    header, payload, signature = codec.encode(USER_ID, UserRole.USER, now=NOW).split(".")
    body = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    body["role"] = "admin"
    edited = base64.urlsafe_b64encode(json.dumps(body).encode()).rstrip(b"=").decode()

    with pytest.raises(TokenInvalidError):
        codec.decode(f"{header}.{edited}.{signature}", now=NOW)


@pytest.mark.parametrize(
    "junk",
    [
        "",
        " ",
        "a.b.c",
        "....",
        "x" * 10_000,
        "日本語",
        "Bearer abc",
        "eyJhbGciOiJIUzI1NiJ9.bm90IGpzb24.c2ln",
    ],
    ids=["empty", "space", "three letters", "dots", "huge", "unicode", "scheme prefix", "non-json"],
)
def test_garbage_is_invalid_and_never_raises_anything_else(
    codec: AccessTokenCodec, junk: str
) -> None:
    with pytest.raises(TokenInvalidError):
        codec.decode(junk, now=NOW)


def test_a_token_signed_for_one_deployment_is_rejected_by_another() -> None:
    mine = AccessTokenCodec(secret=SECRET, ttl_seconds=TTL_SECONDS)
    theirs = AccessTokenCodec(secret="Q" * 43, ttl_seconds=TTL_SECONDS)

    with pytest.raises(TokenInvalidError):
        mine.decode(theirs.encode(USER_ID, UserRole.ADMIN, now=NOW), now=NOW)


@pytest.mark.parametrize("secret", ["", "short", "a" * 31])
def test_a_signing_secret_under_32_characters_is_refused(secret: str) -> None:
    with pytest.raises(ValueError, match="32"):
        AccessTokenCodec(secret=secret, ttl_seconds=TTL_SECONDS)


def test_a_lifetime_of_zero_or_less_is_refused() -> None:
    with pytest.raises(ValueError, match="ttl"):
        AccessTokenCodec(secret=SECRET, ttl_seconds=0)
