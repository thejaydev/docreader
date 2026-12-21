from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from typing import Protocol

from fastapi import FastAPI


class Closeable(Protocol):
    def close(self) -> None: ...


class Worker(Closeable, Protocol):
    def start(self) -> None: ...


def build_lifespan(
    resources: Sequence[Closeable],
    directories: Sequence[Path] = (),
    workers: Sequence[Worker] = (),
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """Create folders on startup; close shared resources once uvicorn has drained requests."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)
        for worker in workers:
            worker.start()
        try:
            yield
        finally:
            # Workers stop first, while the things they use are still open.
            for worker in workers:
                worker.close()
            for resource in resources:
                resource.close()

    return lifespan
