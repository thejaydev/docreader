from fastapi import HTTPException


class ConfigurationError(Exception):
    """Raised at startup when a required setting is missing or invalid."""


class RequestTooLargeError(HTTPException):
    """Raised when a request body grows past the configured size limit.

    An HTTPException so FastAPI passes it through body parsing instead of turning it into a 400.
    """

    def __init__(self, max_bytes: int) -> None:
        super().__init__(status_code=413)
        self.max_bytes = max_bytes


class ApiError(Exception):
    """An expected failure that maps to a fixed HTTP status and a client-safe message.

    The message sent to clients is always the class's own `public_message`; any detail passed
    when raising is for logs and tests only, so internals can never leak through an error body.
    """

    status_code = 500
    code = "internal_error"
    public_message = "The server could not complete the request."

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or self.public_message)

    @property
    def headers(self) -> dict[str, str]:
        return {}

    @property
    def field_messages(self) -> dict[str, str]:
        """Fixed per-field messages, keyed like validation errors (for example `body.name`)."""
        return {}


class NotAuthenticatedError(ApiError):
    status_code = 401
    code = "not_authenticated"
    public_message = "Authentication is required."

    @property
    def headers(self) -> dict[str, str]:
        return {"WWW-Authenticate": "Bearer"}


class TokenInvalidError(NotAuthenticatedError):
    code = "token_invalid"
    public_message = "The access token is not valid."


class TokenExpiredError(TokenInvalidError):
    code = "token_expired"
    public_message = "The access token has expired."


class InvalidCredentialsError(ApiError):
    status_code = 401
    code = "invalid_credentials"
    public_message = "The email or password is incorrect."


class InvalidRefreshTokenError(ApiError):
    status_code = 401
    code = "invalid_refresh_token"
    public_message = "The session is no longer valid. Please log in again."


class RefreshInProgressError(ApiError):
    status_code = 401
    code = "refresh_in_progress"
    public_message = "This session was just refreshed. Retry with the new cookie."


class InvalidCurrentPasswordError(ApiError):
    status_code = 400
    code = "invalid_current_password"
    public_message = "The current password is incorrect."


class ForbiddenError(ApiError):
    status_code = 403
    code = "forbidden"
    public_message = "You do not have permission to do that."


class PasswordChangeRequiredError(ApiError):
    status_code = 403
    code = "password_change_required"
    public_message = "The password must be changed before this can be used."


class UserNotFoundError(ApiError):
    status_code = 404
    code = "not_found"
    public_message = "No such user."


class EmailTakenError(ApiError):
    status_code = 409
    code = "email_taken"
    public_message = "That email address is already registered."


class LastAdminError(ApiError):
    status_code = 409
    code = "last_admin"
    public_message = "There must always be at least one active administrator."


class CannotModifySelfError(ApiError):
    status_code = 409
    code = "cannot_modify_self"
    public_message = "You cannot demote or deactivate your own account."


class RegistrationDisabledError(ApiError):
    status_code = 403
    code = "registration_disabled"
    public_message = "Self-registration is turned off. Ask an administrator for an account."


class InvalidResetTokenError(ApiError):
    status_code = 400
    code = "invalid_reset_token"
    public_message = "This reset link is invalid or has expired. Request a new one."


class PasswordResetUnavailableError(ApiError):
    status_code = 503
    code = "password_reset_unavailable"
    public_message = (
        "Password reset by email is not set up. Ask an administrator to reset your password."
    )


class InvalidVerificationCodeError(ApiError):
    status_code = 400
    code = "invalid_verification_code"
    public_message = "That code is wrong or has expired. Check the email, or ask for a new code."


class EmailUnavailableError(ApiError):
    status_code = 503
    code = "email_unavailable"
    public_message = "Email delivery is not set up. Ask an administrator for an account."


class EmailDeliveryFailedError(ApiError):
    status_code = 503
    code = "email_delivery_failed"
    public_message = (
        "We couldn't send the email right now. Try again in a few minutes, "
        "or ask an administrator for help."
    )


class ProjectNotFoundError(ApiError):
    status_code = 404
    code = "not_found"
    public_message = "No such project."


class ProjectNameTakenError(ApiError):
    status_code = 409
    code = "project_name_taken"
    public_message = "You already have a project with that name."


class StrategyUnavailableError(ApiError):
    status_code = 422
    code = "strategy_unavailable"
    public_message = "That retrieval strategy is not available yet."


class ChunkOverlapTooLargeError(ApiError):
    status_code = 422
    code = "invalid_settings"
    public_message = "Chunk overlap can be at most half of the chunk size."

    @property
    def field_messages(self) -> dict[str, str]:
        return {"body.chunk_overlap": self.public_message}


class InvalidCursorError(ApiError):
    status_code = 422
    code = "invalid_cursor"
    public_message = "The page cursor is not valid."


class DocumentNotFoundError(ApiError):
    status_code = 404
    code = "not_found"
    public_message = "No such document."


class JobNotFoundError(ApiError):
    status_code = 404
    code = "not_found"
    public_message = "No such job."


class UnsupportedFileTypeError(ApiError):
    status_code = 415
    code = "unsupported_file_type"
    public_message = "Only PDF files can be uploaded."


class EmptyFileError(ApiError):
    status_code = 422
    code = "empty_file"
    public_message = "The file is empty."


class DamagedPdfError(ApiError):
    status_code = 422
    code = "damaged_pdf"
    public_message = "The PDF is damaged and could not be read."


class EncryptedPdfError(ApiError):
    status_code = 422
    code = "encrypted_pdf"
    public_message = "Password-protected PDFs are not supported."


class TooManyPagesError(ApiError):
    status_code = 422
    code = "too_many_pages"
    public_message = "The PDF has too many pages."


class DocumentLimitError(ApiError):
    status_code = 409
    code = "document_limit"
    public_message = "You have reached the document limit. Delete one first."


class DocumentBusyError(ApiError):
    status_code = 409
    code = "document_busy"
    public_message = "The document is being indexed. Try again when it finishes."


class SearchUnavailableError(ApiError):
    status_code = 503
    code = "search_unavailable"
    public_message = "Search is not available right now."


class AnswerModelUnavailableError(ApiError):
    status_code = 503
    code = "model_unavailable"
    public_message = "The answer model is not available right now."


class GraphBusyError(ApiError):
    status_code = 409
    code = "graph_busy"
    public_message = "This project's graph is already being built."


class GraphNoSourcesError(ApiError):
    status_code = 409
    code = "no_sources"
    public_message = "Add a source and wait until it is ready before building the graph."


class GraphNotReadyError(ApiError):
    status_code = 409
    code = "graph_not_ready"
    public_message = "This project has no graph yet. Build it from the Sources tab first."


class ChatNotFoundError(ApiError):
    status_code = 404
    code = "not_found"
    public_message = "No such chat."


class AnswerInProgressError(ApiError):
    status_code = 409
    code = "answer_in_progress"
    public_message = "This chat is still answering. Wait for it to finish or stop it."


class RateLimitedError(ApiError):
    status_code = 429
    code = "rate_limited"
    public_message = "Too many requests. Please wait and try again."

    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__()
        self.retry_after_seconds = retry_after_seconds

    @property
    def headers(self) -> dict[str, str]:
        return {"Retry-After": str(self.retry_after_seconds)}


class DatabaseUnavailableError(ApiError):
    """Raised when the database cannot be reached or queried."""

    status_code = 503
    code = "service_unavailable"
    public_message = "The service is temporarily unavailable. Please try again shortly."


class OllamaUnavailableError(Exception):
    """Raised when the Ollama server cannot be reached or gives an unusable reply."""


class VectorStoreUnavailableError(Exception):
    """Raised when the local vector store cannot be opened or does not answer."""


class MigrationScriptsMissingError(Exception):
    """Raised when the Alembic migration folder has no revisions."""


class InvalidEmbeddingError(Exception):
    """Raised when the embedding model returns empty, mismatched or non-finite vectors."""


class EmbeddingModelMissingError(Exception):
    """Raised when the embedding model is not in the local cache (no silent download)."""


class RerankingError(Exception):
    """Raised when the reranking model is missing or gives unusable scores."""
