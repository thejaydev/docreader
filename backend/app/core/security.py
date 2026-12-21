import hashlib
import hmac
import secrets
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

import jwt
from argon2 import PasswordHasher as Argon2PasswordHasher
from argon2 import Type
from argon2.exceptions import InvalidHashError, VerificationError

from app.constants.auth import ACCESS_TOKEN_TYPE, JWT_AUDIENCE, JWT_ISSUER, UserRole
from app.core.errors import TokenExpiredError, TokenInvalidError

JWT_ALGORITHM = "HS256"
MIN_SECRET_LENGTH = 32
REFRESH_TOKEN_BYTES = 32
REQUIRED_CLAIMS = ["iss", "aud", "sub", "role", "typ", "jti", "iat", "exp"]
DUMMY_PASSWORD = "dummy-password-used-to-keep-timing-uniform"  # noqa: S105


def _normalise(password: str) -> str:
    """NFKC, so the same password typed on different keyboards or OSes still matches."""
    return unicodedata.normalize("NFKC", password)


class PasswordHasher:
    """Argon2id hashing. Defaults follow RFC 9106's low-memory profile (64 MiB, 3 passes)."""

    def __init__(
        self, time_cost: int = 3, memory_cost_kib: int = 65536, parallelism: int = 4
    ) -> None:
        self._argon2 = Argon2PasswordHasher(
            time_cost=time_cost,
            memory_cost=memory_cost_kib,
            parallelism=parallelism,
            type=Type.ID,
        )
        self._dummy_hash: str | None = None

    def hash(self, password: str) -> str:
        return self._argon2.hash(_normalise(password))

    def verify(self, password: str, stored: str) -> bool:
        """True only for a matching password; a corrupt or foreign hash is just False."""
        return self._matches(password, stored)

    def needs_rehash(self, stored: str) -> bool:
        try:
            return self._argon2.check_needs_rehash(stored)
        except InvalidHashError:
            return True

    def verify_missing_account(self, password: str) -> None:
        """Spend the same time as a real check, so an unknown email is not detectable by speed."""
        if self._dummy_hash is None:
            self._dummy_hash = self.hash(DUMMY_PASSWORD)
        self._matches(password, self._dummy_hash)

    def _matches(self, password: str, stored: str) -> bool:
        try:
            return bool(self._argon2.verify(stored, _normalise(password)))
        except VerificationError, InvalidHashError:
            return False


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_refresh_token(token: str) -> str:
    """SHA-256 is enough here: the token is 256 random bits, so there is nothing to guess."""
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()


VERIFICATION_CODE_DIGITS = 6
VERIFICATION_CODE_LABEL = b"docreader-registration-code"


def generate_verification_code() -> str:
    return f"{secrets.randbelow(10**VERIFICATION_CODE_DIGITS):0{VERIFICATION_CODE_DIGITS}d}"


def hash_verification_code(secret: str, email: str, code: str) -> str:
    """Keyed hash: a 6-digit code has only a million values, so a plain hash would fall to a
    database leak. Binding the email stops a code from one address working for another."""
    key = hmac.new(secret.encode("utf-8"), VERIFICATION_CODE_LABEL, hashlib.sha256).digest()
    return hmac.new(key, f"{email}:{code}".encode(), hashlib.sha256).hexdigest()


def codes_match(expected_hash: str, secret: str, email: str, code: str) -> bool:
    return hmac.compare_digest(expected_hash, hash_verification_code(secret, email, code))


def generate_reset_token() -> str:
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_reset_token(token: str) -> str:
    """Same reasoning as for refresh tokens: 256 random bits, so a plain SHA-256 is enough."""
    return hash_refresh_token(token)


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    role: UserRole
    token_id: str
    issued_at: datetime
    expires_at: datetime


class AccessTokenCodec:
    """Creates and checks the short-lived signed access tokens."""

    def __init__(self, secret: str, ttl_seconds: int) -> None:
        if len(secret) < MIN_SECRET_LENGTH:
            raise ValueError(f"The signing secret must be at least {MIN_SECRET_LENGTH} characters.")
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive.")
        self._secret = secret
        self._ttl_seconds = ttl_seconds

    def encode(self, user_id: uuid.UUID, role: UserRole, now: datetime | None = None) -> str:
        issued = int((now or datetime.now(UTC)).timestamp())
        claims = {
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
            "sub": str(user_id),
            "role": role.value,
            "typ": ACCESS_TOKEN_TYPE,
            "jti": uuid.uuid4().hex,
            "iat": issued,
            "exp": issued + self._ttl_seconds,
        }
        return jwt.encode(claims, self._secret, algorithm=JWT_ALGORITHM)

    def decode(self, token: str, now: datetime | None = None) -> AccessClaims:
        """Return the claims of a genuine, unexpired access token or raise a token error."""
        moment = int((now or datetime.now(UTC)).timestamp())
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[JWT_ALGORITHM],
                audience=JWT_AUDIENCE,
                issuer=JWT_ISSUER,
                options={
                    "require": REQUIRED_CLAIMS,
                    "verify_exp": False,
                    "verify_iat": False,
                    "verify_nbf": False,
                },
            )
            if payload["typ"] != ACCESS_TOKEN_TYPE:
                raise TokenInvalidError("Not an access token.")
            issued, expires = int(payload["iat"]), int(payload["exp"])
            not_before = int(payload["nbf"]) if "nbf" in payload else None
            claims = AccessClaims(
                user_id=uuid.UUID(payload["sub"]),
                role=UserRole(payload["role"]),
                token_id=str(payload["jti"]),
                issued_at=datetime.fromtimestamp(issued, UTC),
                expires_at=datetime.fromtimestamp(expires, UTC),
            )
        except TokenInvalidError:
            raise
        except (jwt.PyJWTError, ValueError, TypeError, OverflowError, UnicodeError) as error:
            raise TokenInvalidError("The token could not be verified.") from error
        if issued > moment or (not_before is not None and not_before > moment):
            raise TokenInvalidError("The token is not valid yet.")
        if expires <= moment:
            raise TokenExpiredError("The token has expired.")
        return claims
