"""Lightweight thread-safe in-memory sliding-window rate limiter (no external Redis required)."""

import threading
import time
from collections import deque
from typing import Deque, Dict

from fastapi import HTTPException, Request

from app.config.settings import get_settings


class SlidingWindowRateLimiter:
    """Bounded per-key sliding window rate limiter safe for single-worker free-tier hosting."""

    def __init__(self, max_keys: int = 5000) -> None:
        self._lock = threading.Lock()
        self._buckets: Dict[str, Deque[float]] = {}
        self._max_keys = max_keys
        self._ops = 0

    def allow(self, key: str, max_requests: int, window_seconds: float) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            self._ops += 1
            if self._ops % 500 == 0 or len(self._buckets) > self._max_keys:
                stale = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
                for k in stale:
                    self._buckets.pop(k, None)
                while len(self._buckets) > self._max_keys:
                    oldest_key = next(iter(self._buckets))
                    self._buckets.pop(oldest_key, None)

            dq = self._buckets.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                return False
            dq.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def get_client_ip(request: Request) -> str:
    """Extract client IP safely behind Cloudflare/Render reverse proxies."""
    cf_ip = request.headers.get("cf-connecting-ip")
    if cf_ip:
        return cf_ip.strip()
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit(key_prefix: str, max_requests: int, window_seconds: int = 60):
    """FastAPI dependency enforcing sliding-window rate limits when RATE_LIMIT_ENABLED=true."""

    def _dependency(request: Request) -> None:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return
        ip = get_client_ip(request)
        if not rate_limiter.allow(f"{key_prefix}:{ip}", max_requests, float(window_seconds)):
            raise HTTPException(
                status_code=429,
                detail="Too many requests. Please wait a moment and try again.",
                headers={"Retry-After": str(window_seconds)},
            )

    return _dependency
