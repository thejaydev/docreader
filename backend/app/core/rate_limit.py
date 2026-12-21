import ipaddress
import math
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

DEFAULT_MAX_KEYS = 10_000
IPV6_BUCKET_PREFIX = 64


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int


class SlidingWindowLimiter:
    """Allows `limit` hits per key in any `window_seconds` span. In memory, so one process only."""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        clock: Callable[[], datetime],
        max_keys: int = DEFAULT_MAX_KEYS,
    ) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._max_keys = max_keys
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._last_sweep = clock().timestamp()

    @property
    def size(self) -> int:
        return len(self._hits)

    def hit(self, key: str) -> RateLimitDecision:
        """Count one attempt. Refused attempts are not counted, so waiting always works."""
        with self._lock:
            now = self._clock().timestamp()
            self._sweep(now)
            history = self._hits.get(key)
            if history is None:
                self._make_room(now)
                history = self._hits[key] = deque()
            self._expire(history, now)
            if len(history) >= self._limit:
                return RateLimitDecision(False, max(1, math.ceil(history[0] + self._window - now)))
            history.append(now)
            return RateLimitDecision(True, 0)

    def _expire(self, history: deque[float], now: float) -> None:
        while history and now - history[0] >= self._window:
            history.popleft()

    def _sweep(self, now: float) -> None:
        """Forget keys whose attempts have all aged out, at most once per window."""
        if now - self._last_sweep < self._window:
            return
        self._last_sweep = now
        for key in list(self._hits):
            history = self._hits[key]
            self._expire(history, now)
            if not history:
                del self._hits[key]

    def _make_room(self, now: float) -> None:
        if len(self._hits) < self._max_keys:
            return
        for key in list(self._hits):
            history = self._hits[key]
            self._expire(history, now)
            if not history:
                del self._hits[key]
        while len(self._hits) >= self._max_keys:
            del self._hits[next(iter(self._hits))]


def client_ip(peer: str | None, forwarded_for: str | None, trust_proxy: bool) -> str:
    """The key identifying a caller. Forwarding headers count only behind a trusted proxy.

    A proxy appends the address it saw to the end of X-Forwarded-For; earlier entries are
    supplied by the caller and can be forged, so only the last one is used.
    """
    candidate = peer
    if trust_proxy and forwarded_for:
        last = forwarded_for.split(",")[-1].strip()
        if _is_ip(last):
            candidate = last
    if candidate is None:
        return "unknown"
    return _bucket(candidate)


def _is_ip(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def _bucket(address: str) -> str:
    """IPv6 callers share a bucket per /64, since one subscriber controls a whole prefix."""
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if parsed.version == 6:
        network = ipaddress.ip_network(f"{address}/{IPV6_BUCKET_PREFIX}", strict=False)
        return str(network.network_address)
    return str(parsed)
