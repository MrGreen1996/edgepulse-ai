from __future__ import annotations

import asyncio
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.redis import redis_manager


class SlidingWindowRateLimiter:
    """Lightweight Redis + in-memory sliding-window limiter with 429 JSON responses."""

    def __init__(self) -> None:
        self._memory_windows: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def check_and_consume(
        self,
        bucket_key: str,
        max_requests: int,
        window_seconds: int = 60,
    ) -> tuple[bool, int, int]:
        now = time.time()
        redis_client: Any = None
        try:
            redis_client = redis_manager.client
        except RuntimeError:
            redis_client = None

        # Use Redis atomic counter per fixed minute slot when Redis is real; use deque when in memory
        if redis_client is not None and not hasattr(redis_client, "kv"):
            slot = int(now // window_seconds)
            rkey = f"rl:{bucket_key}:{slot}"
            try:
                count = int(await redis_client.incr(rkey))
                if count == 1:
                    await redis_client.expire(rkey, window_seconds)
                remaining = max(0, max_requests - count)
                retry_after = max(1, int(window_seconds - (now % window_seconds)))
                return count <= max_requests, remaining, retry_after
            except Exception:
                pass

        async with self._lock:
            if len(self._memory_windows) > 500:
                stale_keys = [
                    k
                    for k, dq in self._memory_windows.items()
                    if not dq or dq[-1] <= (now - window_seconds)
                ]
                for sk in stale_keys:
                    del self._memory_windows[sk]

            q = self._memory_windows[bucket_key]
            cutoff = now - window_seconds
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - q[0])))
                return False, 0, retry_after
            q.append(now)
            return True, max(0, max_requests - len(q)), 0

    def reset_memory(self) -> None:
        self._memory_windows.clear()


rate_limiter = SlidingWindowRateLimiter()


def resolve_rate_limit_rule(request: Request) -> tuple[str, int, int] | None:
    path = request.url.path
    method = request.method.upper()
    if path == "/api/v1/auth/login" and method == "POST":
        client_ip = request.client.host if request.client else "unknown"
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            client_ip = forwarded.split(",")[0].strip() or client_ip
        return f"login:{client_ip}", 20, 60

    if path.startswith("/api/v1/ai/"):
        auth_header = request.headers.get("authorization", "")
        ident = auth_header[-24:] if auth_header else (request.client.host if request.client else "anon")
        return f"ai:{ident}", 30, 60

    return None


async def enforce_rate_limit(request: Request) -> JSONResponse | None:
    settings = get_settings()
    if not settings.RATE_LIMIT_ENABLED:
        return None
    if settings.APP_ENV == "test" and not getattr(
        request.app.state, "enforce_rate_limit_in_test", False
    ):
        return None

    rule = resolve_rate_limit_rule(request)
    if rule is None:
        return None

    bucket_key, max_requests, window_secs = rule
    allowed, _remaining, retry_after = await rate_limiter.check_and_consume(
        bucket_key=bucket_key,
        max_requests=max_requests,
        window_seconds=window_secs,
    )
    if not allowed:
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": str(retry_after)},
            content={
                "success": False,
                "data": None,
                "meta": {"retry_after_seconds": retry_after, "limit": max_requests},
                "error": {
                    "code": "RATE_LIMIT_EXCEEDED",
                    "message": "Too many requests; please slow down.",
                },
            },
        )
    return None
