"""In-process sliding window. For several API replicas, move this to Redis or the reverse proxy."""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

from app.core.config import get_settings

_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def allow(key: str, limit: int, window: int) -> bool:
    now = time.monotonic()
    with _lock:
        if len(_hits) > 20000:
            _hits.clear()
        q = _hits[key]
        while q and q[0] <= now - window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


def limit(name: str, count: int, window: int = 60):
    def dependency(request: Request):
        if not get_settings().rate_limit_enabled:
            return
        ip = request.client.host if request.client else "?"
        if not allow(f"{name}:{ip}", count, window):
            raise HTTPException(429, "Too many attempts. Please wait a moment and try again.")

    return dependency
