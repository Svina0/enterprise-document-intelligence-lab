from collections import defaultdict, deque
import os
import threading
import time
from typing import Deque, Dict, Tuple


def get_rate_limit(env_key: str, default: int) -> int:
    raw = os.getenv(env_key, str(default))
    try:
        return max(1, int(raw))
    except ValueError:
        return default


class SlidingWindowRateLimiter:
    """In-memory per-IP sliding-window rate limiter protecting CPU-bound OCR on public demos."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)

    def check(self, client_ip: str, bucket: str, limit: int, window_seconds: float = 60.0) -> Tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (client_ip or "unknown", bucket)
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window_seconds - (now - q[0])) + 1)
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


RATE_LIMITER = SlidingWindowRateLimiter()
