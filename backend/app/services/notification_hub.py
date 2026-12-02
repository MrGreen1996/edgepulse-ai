from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redis import RedisManager
from app.models.user import NotificationPreference, User


class NotificationDispatcher:
    """Omnichannel notification router with Smart Scalper Throttling & FCM adapter."""

    def __init__(self, redis_mgr: RedisManager) -> None:
        self.redis_mgr = redis_mgr

    async def should_throttle_scalper(
        self,
        user_id: UUID,
        prefs: NotificationPreference | None,
        event_type: str = "trade.opened",
    ) -> bool:
        if prefs is not None and not prefs.scalper_throttle_enabled:
            return False
        window_mins = prefs.throttle_window_mins if prefs else 15
        max_trades = prefs.throttle_max_trades if prefs else 3
        key = f"throttle:trades:{user_id}"
        try:
            if event_type == "trade.opened":
                count = await self.redis_mgr.client.incr(key)
                if count == 1:
                    await self.redis_mgr.client.expire(key, window_mins * 60)
                return int(count) > max_trades
            raw_count = await self.redis_mgr.client.get(key)
            return int(raw_count or 0) > max_trades
        except Exception:
            return False

    async def dispatch_trade_event(
        self,
        db: AsyncSession,
        user_id: UUID,
        event_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        stmt = select(NotificationPreference).where(NotificationPreference.user_id == user_id)
        prefs = (await db.execute(stmt)).scalar_one_or_none()
        channels = prefs.trade_qna_channels if prefs else ["TELEGRAM", "WEB"]

        throttled = False
        if event_type in ("trade.opened", "trade.closed"):
            throttled = await self.should_throttle_scalper(
                user_id, prefs, event_type=event_type
            )

        delivered_channels: list[str] = []
        if "WEB" in channels:
            await self.redis_mgr.publish_user_event(str(user_id), event_type, payload)
            delivered_channels.append("WEB")

        if "TELEGRAM" in channels:
            tg_id = (
                await db.execute(select(User.telegram_id).where(User.id == user_id))
            ).scalar_one_or_none()
            tg_payload = {
                **payload,
                "user_id": str(user_id),
                "telegram_id": tg_id,
                "throttled": throttled,
            }
            await self.redis_mgr.publish_telegram_outbound(event_type, tg_payload)
            delivered_channels.append("TELEGRAM")

        if "FCM" in channels and prefs and prefs.fcm_device_tokens:
            delivered_channels.append("FCM_QUEUED")

        return {
            "event_type": event_type,
            "throttled": throttled,
            "channels": delivered_channels,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
