"""Start the API: `python3 main.py` from this folder, with the virtual environment active."""

import sys

import uvicorn

from app.core.config import load_settings
from app.core.errors import ConfigurationError


def run() -> int:
    """Start the server, or explain in plain words why the configuration stops it."""
    try:
        settings = load_settings()
    except ConfigurationError as error:
        print(f"Cannot start: {error}", file=sys.stderr)
        return 1
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=settings.app_host,
        port=settings.app_port,
        log_level=settings.log_level.lower(),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
