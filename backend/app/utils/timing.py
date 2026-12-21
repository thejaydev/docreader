import time


def elapsed_ms(started: float) -> float:
    """Milliseconds since a time.perf_counter() reading, rounded to 0.1."""
    return round((time.perf_counter() - started) * 1000, 1)
