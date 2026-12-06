from __future__ import annotations

import json
import logging
import asyncio
from datetime import datetime, timezone
from typing import Any

import redis.asyncio as aioredis
from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from fastapi.encoders import jsonable_encoder

from app.core.config import Settings, get_settings, normalize_redis_url

logger = logging.getLogger(__name__)


def build_arq_redis_settings(redis_url: str) -> RedisSettings:
    """Build ARQ RedisSettings supporting rediss:// TLS URLs cleanly."""
    normalized = normalize_redis_url(redis_url)
    return RedisSettings.from_dsn(normalized)


class RedisManager:
    """Manages TLS-capable Redis connections, Pub/Sub publishing, and ARQ pool."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: aioredis.Redis | None = None
        self._arq_pool: ArqRedis | None = None

    @property
    def client(self) -> aioredis.Redis:
        if self._client is None:
            self._client = aioredis.from_url(
                self.settings.redis_tls_url,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
                health_check_interval=30,
                socket_keepalive=True,
            )
        return self._client

    def set_client_for_testing(self, client: Any) -> None:
        self._client = client

    async def connect(self) -> None:
        _ = self.client
        try:
            await self.client.ping()
        except Exception as exc:
            logger.warning("Redis initial ping warning: %s", exc)
        try:
            self._arq_pool = await create_pool(
                build_arq_redis_settings(self.settings.REDIS_URL)
            )
        except Exception as exc:
            logger.warning("ARQ pool initialization warning: %s", exc)
            self._arq_pool = None

    async def close(self) -> None:
        if self._arq_pool is not None:
            await self._arq_pool.aclose()
            self._arq_pool = None
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def ping(self) -> bool:
        try:
            return bool(await self.client.ping())
        except Exception:
            return False

    async def publish_event(
        self,
        channel: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> int:
        timestamp = datetime.now(timezone.utc).isoformat()
        envelope = {
            "type": event_type,
            "timestamp": timestamp,
            "ts": timestamp,
            "payload": payload,
        }
        encoded = json.dumps(jsonable_encoder(envelope), ensure_ascii=False, allow_nan=False)
        for attempt in range(3):
            try:
                return int(await self.client.publish(channel, encoded))
            except (aioredis.ConnectionError, aioredis.TimeoutError, OSError) as exc:
                if attempt == 2:
                    logger.error("Failed publishing event %s to %s after retries: %s", event_type, channel, exc)
                    return 0
                await asyncio.sleep(0.1 * (2 ** attempt))
        return 0

    async def publish_user_event(
        self,
        user_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> int:
        return await self.publish_event(f"user:{user_id}:events", event_type, payload)

    async def publish_telegram_outbound(
        self,
        event_type: str,
        payload: dict[str, Any],
    ) -> int:
        return await self.publish_event("telegram:outbound", event_type, payload)

    async def enqueue_job(self, function_name: str, *args: Any, **kwargs: Any) -> bool:
        if self._arq_pool is None:
            if self._client is not None and hasattr(self._client, "enqueued_jobs"):
                self._client.enqueued_jobs.append((function_name, args, kwargs))
                return True
            return False
        try:
            await self._arq_pool.enqueue_job(function_name, *args, **kwargs)
            return True
        except Exception as exc:
            logger.warning("ARQ enqueue failed for %s: %s", function_name, exc)
            return False


redis_manager = RedisManager()
