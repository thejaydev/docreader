from enum import StrEnum

MAX_EMAIL_LENGTH = 320
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

JWT_ISSUER = "docreader-api"
JWT_AUDIENCE = "docreader-clients"
ACCESS_TOKEN_TYPE = "access"  # noqa: S105  (the JWT "typ" claim value, not a secret)
REFRESH_COOKIE_NAME = "docreader_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"
LOGIN_RATE_WINDOW_SECONDS = 60


class UserRole(StrEnum):
    ADMIN = "admin"
    USER = "user"


class AuthEventType(StrEnum):
    LOGIN_SUCCEEDED = "login_succeeded"
    LOGIN_FAILED = "login_failed"
    ACCOUNT_LOCKED = "account_locked"
    ACCOUNT_UNLOCKED = "account_unlocked"
    TOKEN_REFRESHED = "token_refreshed"  # noqa: S105  (an event name, not a secret)
    TOKEN_REUSE_DETECTED = "token_reuse_detected"  # noqa: S105  (an event name, not a secret)
    LOGOUT = "logout"
    PASSWORD_CHANGED = "password_changed"  # noqa: S105  (an event name, not a secret)
    PASSWORD_RESET = "password_reset"  # noqa: S105  (an event name, not a secret)
    USER_CREATED = "user_created"
    USER_REGISTERED = "user_registered"
    REGISTRATION_CODE_SENT = "registration_code_sent"
    REGISTRATION_CODE_FAILED = "registration_code_failed"
    PASSWORD_RESET_REQUESTED = "password_reset_requested"  # noqa: S105  (an event name)
    USER_UPDATED = "user_updated"
