"""
In-memory Sliding Window Rate Limiter
Protects authentication, PIN verification, and voucher endpoints against brute-force
and API abuse without adding external infrastructure dependencies.
"""

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_and_record(self, key: str, max_requests: int, window_seconds: int) -> Tuple[bool, int]:
        """
        Checks whether `key` is within `max_requests` per `window_seconds`.
        Returns (allowed: bool, retry_after_seconds: int).
        """
        now = time.monotonic()
        cutoff = now - window_seconds

        with self._lock:
            q = self._buckets[key]
            while q and q[0] <= cutoff:
                q.popleft()

            if len(q) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - q[0])) + 1)
                return False, retry_after

            q.append(now)
            return True, 0

    def reset(self, key_prefix: str = "") -> None:
        with self._lock:
            if not key_prefix:
                self._buckets.clear()
            else:
                for k in list(self._buckets.keys()):
                    if k.startswith(key_prefix):
                        del self._buckets[k]


from fastapi import Request
from app.config import config

rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    """
    Resolve client IP safely. Only trusts X-Forwarded-For when TRUST_PROXY_HEADERS=true
    (e.g. behind Render/Nginx), using the rightmost proxy-appended hop to resist header spoofing.
    """
    if config.TRUST_PROXY_HEADERS:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            hops = [part.strip() for part in forwarded.split(",") if part.strip()]
            if hops:
                return hops[-1]
    return request.client.host if request.client else "unknown"
