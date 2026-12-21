from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import RequestTooLargeError
from app.schemas.common import request_too_large_error


class RequestSizeLimitMiddleware:
    """Rejects bodies over the limit, by Content-Length up front or by bytes actually received."""

    def __init__(
        self, app: ASGIApp, max_bytes: int, path_limits: dict[tuple[str, str], int] | None = None
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.path_limits = path_limits or {}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        max_bytes = self.path_limits.get((scope["method"], scope["path"]), self.max_bytes)
        declared = Headers(scope=scope).get("content-length", "")
        if declared.isdigit() and int(declared) > max_bytes:
            error = request_too_large_error(max_bytes, scope.get("state", {}).get("trace_id", ""))
            await JSONResponse(error.model_dump(exclude_none=True), status_code=413)(
                scope, receive, send
            )
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > max_bytes:
                    raise RequestTooLargeError(max_bytes)
            return message

        await self.app(scope, limited_receive, send)
