import logging
import time

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.utils.timing import elapsed_ms

access_logger = logging.getLogger("app.access")


class RequestLoggingMiddleware:
    """Logs one event per request: method, path, status and duration, never bodies or queries."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = time.perf_counter()
        status_code = 500

        async def capture_status(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, capture_status)
        finally:
            access_logger.info(
                "request_completed",
                extra={
                    "method": scope["method"],
                    "path": scope["path"],
                    "status_code": status_code,
                    "duration_ms": elapsed_ms(started),
                    "trace_id": scope.get("state", {}).get("trace_id", ""),
                },
            )
