import json
from collections.abc import AsyncGenerator, Callable, Generator
from typing import Any

import anyio
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send


def encode_event(name: str, data: dict[str, Any]) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


class EventStreamResponse(StreamingResponse):
    """Server-sent events from a blocking generator, closed properly if the reader leaves."""

    def __init__(self, events: Generator[str], on_close: Callable[[], None]) -> None:
        async def forward() -> AsyncGenerator[str]:
            while (event := await run_in_threadpool(next, events, None)) is not None:
                yield event

        super().__init__(
            forward(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )
        self._events = events
        self._on_close = on_close

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            # Shielded: this must run even though a disconnect cancels the request.
            with anyio.CancelScope(shield=True):
                await run_in_threadpool(self._events.close)
                await run_in_threadpool(self._on_close)
