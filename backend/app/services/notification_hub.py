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
from app.models.admin import UserNotification
from app.models.user import NotificationPreference, User

logger = logging.getLogger(__name__)

INBOX_PERSISTED_EVENTS: frozenset[str] = frozenset(
    {
        "risk.alert",
        "tilt.alert",
        "risk.hard_locked",
        "mentor.commented",
        "news.upcoming",
        "trade.stop_hunt",
        "debrief.ready",
    }
)


def _build_bilingual_inbox_notification(
    event_type: str,
    payload: dict[str, Any],
) -> tuple[str, str, str]:
    """Build (category, title, body_text) for persistent UserNotification rows."""
    if event_type == "risk.alert":
        dd = payload.get("daily_dd_pct", "-")
        hp = payload.get("daily_hp_remaining_pct", "-")
        return (
            "RISK",
            "⚠️ هشدار افت سرمایه | Risk Drawdown Alert",
            f"افت روزانه به {dd}% رسیده و جان ریسک باقی‌مانده {hp}% است. | Daily drawdown at {dd}% ({hp}% HP remaining).",
        )
    if event_type == "tilt.alert":
        score = payload.get("tilt_score", 0)
        hp = payload.get("daily_hp_remaining_pct", "-")
        return (
            "RISK",
            "🧠 هشدار فشار روانی معامله‌گر | Tilt Alert",
            f"شاخص فشار روانی به {score}/100 رسید (جان ریسک {hp}%). لطفاً پیش از معامله بعدی مکث کنید. | Tilt meter reached {score}/100.",
        )
    if event_type == "risk.hard_locked":
        mins = payload.get("duration_minutes", 30)
        reason = payload.get("reason", "PROP_GUARD")
        return (
            "RISK",
            "🔒 قفل حفاظتی متاتریدر فعال شد | Hard Lock Activated",
            f"حساب برای {mins} دقیقه به دلیل {reason} قفل شد. | Account hard-locked for {mins}m ({reason}).",
        )
    if event_type == "mentor.commented":
        mentor = str(payload.get("mentor_name") or "مربی")
        sym = str(payload.get("symbol") or "")
        txt = str(payload.get("comment_text") or "")[:240]
        return (
            "MENTOR",
            f"🎓 نظر جدید مربی {mentor} ({sym}) | Mentor Note",
            txt,
        )
    if event_type == "news.upcoming":
        ccy = str(payload.get("currency") or "USD")
        title = str(payload.get("title") or "Economic Event")
        mins = payload.get("minutes_away", 15)
        forecast = payload.get("forecast") or "-"
        previous = payload.get("previous") or "-"
        return (
            "NEWS",
            f"⏰ خبر مهم {ccy} تا {mins} دقیقه دیگر | Upcoming {ccy} News",
            f"{title} • پیش‌بینی: {forecast} | قبلی: {previous} | In {mins}m",
        )
    if event_type == "trade.stop_hunt":
        sym = str(payload.get("symbol") or "")
        lot = payload.get("left_on_table_r", 0)
        return (
            "SYSTEM",
            f"🎯 تشخیص شکار استاپ روی {sym} | Stop Hunt Detected",
            f"پس از خروج با حد ضرر، قیمت تا {lot}R به هدف اولیه رسید. | Price reached TP after SL (+{lot}R).",
        )
    if event_type == "debrief.ready":
        period = str(payload.get("period_type") or "DAILY")
        leak = str(payload.get("biggest_leak_title") or "تحلیل آماده است")
        return (
            "DEBRIEF",
            f"📋 گزارش هوشمند ({period}) آماده شد | AI Debrief Ready",
            f"نکته کلیدی: {leak}",
        )
    return ("SYSTEM", f"EdgePulse • {event_type}", str(payload.get("symbol") or event_type))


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

    async def _persist_inbox_notification(
        self,
        db: AsyncSession,
        user_id: UUID,
        event_type: str,
        payload: dict[str, Any],
        *,
        commit: bool = True,
    ) -> str | None:
        if event_type not in INBOX_PERSISTED_EVENTS:
            return None
        category, title, body_text = _build_bilingual_inbox_notification(event_type, payload)
        notif = UserNotification(
            user_id=user_id,
            broadcast_id=None,
            category=category,
            title=title[:200],
            body_text=body_text,
            media_type="TEXT",
            is_read=False,
        )
        db.add(notif)
        await db.flush()
        if commit:
            await db.commit()
        await self.redis_mgr.publish_user_event(
            str(user_id),
            "notification.new",
            {
                "id": str(notif.id),
                "category": notif.category,
                "title": notif.title,
                "body_text": notif.body_text,
                "media_type": notif.media_type,
                "created_at": notif.created_at.isoformat() if notif.created_at else datetime.now(timezone.utc).isoformat(),
            },
        )
        return str(notif.id)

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

        # Persist durable trade state before publishing invalidation frames.
        await db.commit()

        throttled = False
        if event_type in ("trade.opened", "trade.closed"):
            throttled = await self.should_throttle_scalper(
                user_id, prefs, event_type=event_type
            )

        # Realtime state synchronization must not depend on notification preferences.
        delivered_channels: list[str] = []
        await self.redis_mgr.publish_user_event(str(user_id), event_type, payload)
        if "WEB" in channels:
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

        notif_id = await self._persist_inbox_notification(db, user_id, event_type, payload)
        if notif_id and "IN_APP" not in delivered_channels:
            delivered_channels.append("IN_APP")

        return {
            "event_type": event_type,
            "throttled": throttled,
            "channels": delivered_channels,
            "notification_id": notif_id,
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

        # Commit the lock and inbox row before invalidating any remote cache.
        # The existing dispatcher owns inbox commits; unlocked events have no inbox row.
        notif_id = await self._persist_inbox_notification(db, user_id, event_type, payload)
        if notif_id is None:
            await db.commit()
        delivered_channels: list[str] = []
        await self.redis_mgr.publish_user_event(str(user_id), event_type, payload)
        if "WEB" in channels:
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
            push_title = (
                f"EdgePulse News • {payload.get('currency', '')}"
                if event_type == "news.upcoming"
                else "EdgePulse Risk Guardian"
            )
            push_body = (
                f"{payload.get('title', 'News')} in {payload.get('minutes_away', '')}m"
                if event_type == "news.upcoming"
                else f"{event_type} (HP: {payload.get('daily_hp_remaining_pct', '-')}%)"
            )
            push_res = await send_fcm_push(
                prefs.fcm_device_tokens,
                title=push_title,
                body=push_body,
                data_payload={"event_type": event_type, **payload},
                http_client=self.fcm_client,
            )
            delivered_channels.append("FCM_SENT" if push_res.get("sent", 0) > 0 else "FCM_QUEUED")

        if notif_id and "IN_APP" not in delivered_channels:
            delivered_channels.append("IN_APP")

        return {
            "event_type": event_type,
            "channels": delivered_channels,
            "notification_id": notif_id,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
