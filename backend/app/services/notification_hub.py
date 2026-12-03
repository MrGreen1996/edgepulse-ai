from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.redis import RedisManager
from app.models.user import NotificationPreference, User

logger = logging.getLogger(__name__)


async def send_fcm_push(
    device_tokens: list[dict[str, Any]],
    title: str,
    body: str,
    data_payload: dict[str, Any] | None = None,
    *,
    settings: Settings | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    """Send lightweight async push notifications via Firebase Cloud Messaging HTTP API."""
    cfg = settings or get_settings()
    tokens = [
        str(item.get("token")).strip()
        for item in (device_tokens or [])
        if isinstance(item, dict) and item.get("token")
    ]
    if not tokens:
        return {"sent": 0, "skipped": "no_tokens"}
    if not cfg.FCM_SERVER_KEY and http_client is None:
        return {"sent": 0, "skipped": "fcm_unconfigured"}

    payload = {
        "registration_ids": tokens,
        "notification": {"title": title, "body": body},
        "data": {k: str(v) for k, v in (data_payload or {}).items()},
    }
    headers = {
        "Authorization": f"key={cfg.FCM_SERVER_KEY or 'mock-fcm-key'}",
        "Content-Type": "application/json",
    }

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=8.0, trust_env=False)
    try:
        resp = await client.post(
            "https://fcm.googleapis.com/fcm/send",
            json=payload,
            headers=headers,
        )
        ok = 200 <= resp.status_code < 300
        return {"sent": len(tokens) if ok else 0, "status_code": resp.status_code}
    except Exception as exc:
        logger.warning("FCM push failed: %s", exc)
        return {"sent": 0, "error": str(exc)}
    finally:
        if owns_client:
            await client.aclose()


class NotificationDispatcher:
    """Omnichannel notification router with Smart Scalper Throttling & FCM adapter."""

    def __init__(
        self,
        redis_mgr: RedisManager,
        fcm_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.redis_mgr = redis_mgr
        self.fcm_client = fcm_client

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
            push_res = await send_fcm_push(
                prefs.fcm_device_tokens,
                title=f"EdgePulse • {payload.get('symbol', 'Trade')}",
                body=f"{event_type}: {payload.get('direction', '')}",
                data_payload={"event_type": event_type, **payload},
                http_client=self.fcm_client,
            )
            delivered_channels.append("FCM_SENT" if push_res.get("sent", 0) > 0 else "FCM_QUEUED")

        return {
            "event_type": event_type,
            "throttled": throttled,
            "channels": delivered_channels,
            "ts": datetime.now(timezone.utc).isoformat(),
        }

    async def dispatch_risk_event(
        self,
        db: AsyncSession,
        user_id: UUID,
        event_type: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        stmt = select(NotificationPreference).where(NotificationPreference.user_id == user_id)
        prefs = (await db.execute(stmt)).scalar_one_or_none()
        channels = prefs.risk_alerts_channels if prefs else ["TELEGRAM", "WEB", "MT_PANEL"]

        delivered_channels: list[str] = []
        if "WEB" in channels:
            await self.redis_mgr.publish_user_event(str(user_id), event_type, payload)
            delivered_channels.append("WEB")

        if "TELEGRAM" in channels:
            tg_id = (
                await db.execute(select(User.telegram_id).where(User.id == user_id))
            ).scalar_one_or_none()
            await self.redis_mgr.publish_telegram_outbound(
                event_type,
                {**payload, "user_id": str(user_id), "telegram_id": tg_id},
            )
            delivered_channels.append("TELEGRAM")

        if "FCM" in channels and prefs and prefs.fcm_device_tokens:
            push_res = await send_fcm_push(
                prefs.fcm_device_tokens,
                title="EdgePulse Risk Guardian",
                body=f"{event_type} (HP: {payload.get('daily_hp_remaining_pct', '-')}%)",
                data_payload={"event_type": event_type, **payload},
                http_client=self.fcm_client,
            )
            delivered_channels.append("FCM_SENT" if push_res.get("sent", 0) > 0 else "FCM_QUEUED")

        return {
            "event_type": event_type,
            "channels": delivered_channels,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
