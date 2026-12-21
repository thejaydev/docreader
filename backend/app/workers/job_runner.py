"""One background thread that indexes documents one at a time (embedding is CPU bound)."""

import logging
import threading

from app.services.ingestion import IngestionService

logger = logging.getLogger(__name__)

IDLE_WAIT_SECONDS = 5.0
STOP_WAIT_SECONDS = 30.0


class JobRunner:
    """Runs one server process's queue; several processes would need a shared recovery rule."""

    def __init__(self, ingestion: IngestionService) -> None:
        self._ingestion = ingestion
        self._wake = threading.Event()
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None

    def recover(self) -> None:
        self._ingestion.recover()

    def run_pending(self) -> None:
        """Index everything that is queued, in the calling thread."""
        while not self._stopping.is_set() and self._ingestion.run_next():
            pass

    def wake(self) -> None:
        self._wake.set()

    def start(self) -> None:
        self._stopping.clear()
        self._thread = threading.Thread(target=self._work, name="job-runner", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._stopping.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=STOP_WAIT_SECONDS)
            self._thread = None

    def _work(self) -> None:
        recovered = False
        while not self._stopping.is_set():
            self._wake.clear()
            try:
                if not recovered:
                    self.recover()
                    recovered = True
                self.run_pending()
            except Exception as error:  # a database outage must not end the worker
                logger.error("job_runner_error", extra={"exception_type": type(error).__name__})
            self._wake.wait(IDLE_WAIT_SECONDS)
