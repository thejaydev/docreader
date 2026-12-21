import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import ApiError, RequestTooLargeError
from app.core.trace import TRACE_ID_HEADER
from app.schemas.common import ErrorResponse, FieldError, request_too_large_error

logger = logging.getLogger(__name__)


def _error_response(request: Request, status_code: int, error: ErrorResponse) -> JSONResponse:
    return JSONResponse(
        error.model_dump(exclude_none=True),
        status_code=status_code,
        headers={TRACE_ID_HEADER: error.trace_id},
    )


def _trace_id(request: Request) -> str:
    return str(request.scope.get("state", {}).get("trace_id", ""))


async def handle_validation_error(request: Request, error: Exception) -> JSONResponse:
    """Report each invalid field by name, without echoing the submitted values."""
    assert isinstance(error, RequestValidationError)  # noqa: S101
    field_errors = [
        FieldError(field=".".join(str(part) for part in issue["loc"]), message=issue["msg"])
        for issue in error.errors()
    ]
    body = ErrorResponse(
        code="validation_error",
        message="The request has invalid fields.",
        trace_id=_trace_id(request),
        field_errors=field_errors,
    )
    return _error_response(request, 422, body)


async def handle_api_error(request: Request, error: Exception) -> JSONResponse:
    """Turn an expected failure into its fixed status and client-safe message."""
    assert isinstance(error, ApiError)  # noqa: S101
    trace_id = _trace_id(request)
    if error.status_code >= 500:
        logger.error(
            "request_failed",
            extra={"exception_type": type(error).__name__, "trace_id": trace_id},
        )
    field_errors = [
        FieldError(field=field, message=message) for field, message in error.field_messages.items()
    ]
    body = ErrorResponse(
        code=error.code,
        message=error.public_message,
        trace_id=trace_id,
        field_errors=field_errors or None,
    )
    response = _error_response(request, error.status_code, body)
    response.headers.update(error.headers)
    return response


async def handle_request_too_large(request: Request, error: Exception) -> JSONResponse:
    """Answer 413 in the standard error shape."""
    assert isinstance(error, RequestTooLargeError)  # noqa: S101
    body = request_too_large_error(error.max_bytes, _trace_id(request))
    return _error_response(request, 413, body)


async def handle_http_error(request: Request, error: Exception) -> JSONResponse:
    """Give routing errors such as 404 and 405 the standard error shape."""
    assert isinstance(error, StarletteHTTPException)  # noqa: S101
    phrase = HTTPStatus(error.status_code).phrase
    body = ErrorResponse(
        code=phrase.lower().replace(" ", "_"),
        message=error.detail if isinstance(error.detail, str) else phrase,
        trace_id=_trace_id(request),
    )
    return _error_response(request, error.status_code, body)


async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    """Hide internals from the client; log the failure type under the trace ID."""
    trace_id = _trace_id(request)
    logger.error(
        "unhandled_exception",
        extra={"exception_type": type(error).__name__, "trace_id": trace_id},
    )
    body = ErrorResponse(
        code="internal_error",
        message="The server could not complete the request.",
        trace_id=trace_id,
    )
    return _error_response(request, 500, body)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(RequestTooLargeError, handle_request_too_large)
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
