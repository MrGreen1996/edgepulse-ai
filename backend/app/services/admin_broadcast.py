from __future__ import annotations

import html
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import httpx
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.redis import RedisManager
from app.core.responses import AppError
from app.models.admin import AdminBroadcast, SubscriptionPlan, UserNotification, UserSubscription
from app.models.trading import TradingAccount
from app.models.user import User
from app.services.storage import SupabaseStorageClient, storage_client
from app.services.subscription import ensure_default_plans_seeded

logger = logging.getLogger(__name__)

VALID_AUDIENCES: frozenset[str] = frozenset({"ALL", "PLAN", "USER", "ACTIVE_ONLY", "EA_CONNECTED"})
VALID_MEDIA_TYPES: frozenset[str] = frozenset({"TEXT", "PHOTO", "VIDEO", "VOICE", "DOCUMENT"})
TELEGRAM_METHOD_BY_MEDIA: dict[str, tuple[str, str]] = {
    "PHOTO": ("sendPhoto", "photo"),
    "VIDEO": ("sendVideo", "video"),
    "VOICE": ("sendVoice", "voice"),
    "DOCUMENT": ("sendDocument", "document"),
}


def _safe_filename(name: str | None, media_type: str) -> str:
    raw = (name or "").strip()
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", raw).strip("._")
    if cleaned:
        return cleaned[:120]
    ext_map = {
        "PHOTO": "broadcast.jpg",
        "VIDEO": "broadcast.mp4",
        "VOICE": "broadcast.ogg",
        "DOCUMENT": "broadcast.pdf",
    }
    return ext_map.get(media_type, "attachment.bin")


class AdminBroadcastService:
    def __init__(
        self,
        storage: SupabaseStorageClient | None = None,
        http_client: httpx.AsyncClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.storage = storage or storage_client
        self._injected_client = http_client
        self.settings = settings or get_settings()

    async def resolve_recipients(
        self,
        db: AsyncSession,
        audience_type: str,
        target_user_id: UUID | None = None,
        target_plan_code: str | None = None,
    ) -> list[User]:
        aud = audience_type.strip().upper()
        if aud not in VALID_AUDIENCES:
            raise AppError(
                code="INVALID_AUDIENCE",
                message=f"Unsupported audience type: {audience_type}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if aud == "USER":
            if target_user_id is None:
                raise AppError(
                    code="TARGET_USER_REQUIRED",
                    message="target_user_id is required when audience_type is USER",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            user = await db.get(User, target_user_id)
            if user is None:
                raise AppError(
                    code="USER_NOT_FOUND",
                    message="Target user not found",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            return [user]

        if aud == "ALL":
            return list(
                (await db.execute(select(User).order_by(User.created_at.desc()))).scalars().all()
            )

        users = list(
            (
                await db.execute(
                    select(User).where(User.is_active.is_(True)).order_by(User.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        if aud == "ACTIVE_ONLY":
            return users

        if aud == "EA_CONNECTED":
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=15)
            connected_uids = set(
                (
                    await db.execute(
                        select(TradingAccount.user_id).where(
                            TradingAccount.last_heartbeat_at >= cutoff,
                        )
                    )
                )
                .scalars()
                .all()
            )
            return [u for u in users if u.id in connected_uids]

        desired_code = (target_plan_code or "").strip().upper()
        if not desired_code:
            raise AppError(
                code="TARGET_PLAN_REQUIRED",
                message="target_plan_code is required when audience_type is PLAN",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        await ensure_default_plans_seeded(db)
        plans = (await db.execute(select(SubscriptionPlan))).scalars().all()
        plan_code_by_id = {p.id: p.code.upper() for p in plans}
        subs = (
            await db.execute(
                select(UserSubscription)
                .where(UserSubscription.status == "ACTIVE")
                .order_by(UserSubscription.created_at.desc())
            )
        ).scalars().all()
        user_plan_code: dict[UUID, str] = {}
        now = datetime.now(timezone.utc)
        for sub in subs:
            if sub.user_id in user_plan_code:
                continue
            if sub.expires_at is not None:
                exp = sub.expires_at if sub.expires_at.tzinfo else sub.expires_at.replace(tzinfo=timezone.utc)
                if exp <= now:
                    continue
            code = plan_code_by_id.get(sub.plan_id, "FREE")
            user_plan_code[sub.user_id] = code

        return [
            u
            for u in users
            if user_plan_code.get(u.id, "FREE") == desired_code
        ]

    @staticmethod
    def _format_telegram_html(title: str, body_text: str, limit: int = 4096) -> str:
        safe_title = html.escape(title.strip())
        safe_body = html.escape(body_text.strip())
        msg = f"📣 <b>{safe_title}</b>\n\n{safe_body}" if safe_title else safe_body
        if len(msg) > limit:
            msg = msg[: max(0, limit - 3)] + "..."
        return msg

    async def _send_telegram_direct(
        self,
        client: httpx.AsyncClient,
        bot_token: str,
        chat_id: int,
        media_type: str,
        title: str,
        body_text: str,
        file_bytes: bytes | None,
        filename: str | None,
        mime_type: str | None,
        signed_media_url: str | None,
    ) -> bool:
        base_url = f"https://api.telegram.org/bot{bot_token}"
        if media_type == "TEXT":
            resp = await client.post(
                f"{base_url}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": self._format_telegram_html(title, body_text, limit=4096),
                    "parse_mode": "HTML",
                },
            )
            return resp.status_code < 400 and bool(resp.json().get("ok", True))

        method, field_name = TELEGRAM_METHOD_BY_MEDIA[media_type]
        caption = self._format_telegram_html(title, body_text, limit=1024)
        url = f"{base_url}/{method}"

        if file_bytes:
            resp = await client.post(
                url,
                data={
                    "chat_id": str(chat_id),
                    "caption": caption,
                    "parse_mode": "HTML",
                },
                files={
                    field_name: (
                        filename or "attachment",
                        file_bytes,
                        mime_type or "application/octet-stream",
                    )
                },
            )
            return resp.status_code < 400 and bool(resp.json().get("ok", True))

        if signed_media_url:
            resp = await client.post(
                url,
                json={
                    "chat_id": chat_id,
                    field_name: signed_media_url,
                    "caption": caption,
                    "parse_mode": "HTML",
                },
            )
            return resp.status_code < 400 and bool(resp.json().get("ok", True))

        resp = await client.post(
            f"{base_url}/sendMessage",
            json={
                "chat_id": chat_id,
                "text": self._format_telegram_html(title, body_text, limit=4096),
                "parse_mode": "HTML",
            },
        )
        return resp.status_code < 400 and bool(resp.json().get("ok", True))

    async def dispatch_broadcast(
        self,
        db: AsyncSession,
        redis_mgr: RedisManager,
        *,
        admin_user: User,
        audience_type: str,
        media_type: str,
        title: str,
        body_text: str,
        channels: list[str] | None = None,
        target_user_id: UUID | None = None,
        target_plan_code: str | None = None,
        media_bytes: bytes | None = None,
        media_filename: str | None = None,
        media_mime_type: str | None = None,
    ) -> dict[str, Any]:
        aud = audience_type.strip().upper()
        mtype = media_type.strip().upper()
        if mtype not in VALID_MEDIA_TYPES:
            raise AppError(
                code="INVALID_MEDIA_TYPE",
                message=f"Unsupported media type: {media_type}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        normalized_channels = [
            c.strip().upper()
            for c in (channels or ["IN_APP", "TELEGRAM"])
            if c.strip().upper() in {"IN_APP", "TELEGRAM"}
        ]
        if not normalized_channels:
            normalized_channels = ["IN_APP"]

        recipients = await self.resolve_recipients(
            db=db,
            audience_type=aud,
            target_user_id=target_user_id,
            target_plan_code=target_plan_code,
        )

        broadcast_id = uuid.uuid4()
        safe_name = _safe_filename(media_filename, mtype) if media_bytes else media_filename
        storage_path: str | None = None
        signed_media_url: str | None = None

        if media_bytes and mtype != "TEXT":
            storage_path = f"broadcasts/{broadcast_id}/{safe_name}"
            try:
                await self.storage.upload_bytes(
                    object_path=storage_path,
                    data=media_bytes,
                    content_type=media_mime_type or "application/octet-stream",
                    upsert=True,
                )
                if self.storage.is_configured:
                    signed_media_url = await self.storage.create_signed_url(storage_path, expires_in=3600)
            except Exception as exc:
                logger.warning("Broadcast media upload warning: %s", exc)

        broadcast = AdminBroadcast(
            id=broadcast_id,
            admin_user_id=admin_user.id,
            audience_type=aud,
            target_user_id=target_user_id if aud == "USER" else None,
            target_plan_code=target_plan_code.strip().upper() if (aud == "PLAN" and target_plan_code) else None,
            media_type=mtype,
            title=title.strip()[:200],
            body_text=body_text.strip(),
            media_storage_path=storage_path,
            media_filename=safe_name,
            media_mime_type=media_mime_type,
            channels=normalized_channels,
            total_recipients=len(recipients),
            telegram_sent_count=0,
            telegram_failed_count=0,
        )
        db.add(broadcast)
        await db.flush()

        in_app_count = 0
        if "IN_APP" in normalized_channels:
            for recipient in recipients:
                notif = UserNotification(
                    user_id=recipient.id,
                    broadcast_id=broadcast.id,
                    category="BROADCAST",
                    title=broadcast.title,
                    body_text=broadcast.body_text,
                    media_type=mtype,
                    media_storage_path=storage_path,
                    media_filename=safe_name,
                    is_read=False,
                )
                db.add(notif)
                in_app_count += 1

        tg_sent = 0
        tg_failed = 0
        if "TELEGRAM" in normalized_channels:
            tg_users = [u for u in recipients if u.telegram_id is not None]
            token = (self.settings.TELEGRAM_BOT_TOKEN or "").strip()
            has_usable_token = ":" in token and not token.startswith("123456:TEST")

            if self._injected_client is not None or has_usable_token:
                client_to_use = self._injected_client or httpx.AsyncClient(timeout=20.0)
                close_after = self._injected_client is None
                try:
                    bot_token_eff = token or "test-token"
                    for u in tg_users:
                        try:
                            ok = await self._send_telegram_direct(
                                client=client_to_use,
                                bot_token=bot_token_eff,
                                chat_id=int(u.telegram_id),  # type: ignore[arg-type]
                                media_type=mtype,
                                title=broadcast.title,
                                body_text=broadcast.body_text,
                                file_bytes=media_bytes,
                                filename=safe_name,
                                mime_type=media_mime_type,
                                signed_media_url=signed_media_url,
                            )
                            if ok:
                                tg_sent += 1
                            else:
                                tg_failed += 1
                        except Exception as exc:
                            logger.warning("Telegram direct broadcast failed for %s: %s", u.telegram_id, exc)
                            tg_failed += 1
                finally:
                    if close_after:
                        await client_to_use.aclose()
            else:
                for u in tg_users:
                    await redis_mgr.publish_telegram_outbound(
                        "admin.broadcast",
                        {
                            "broadcast_id": str(broadcast.id),
                            "telegram_id": int(u.telegram_id),  # type: ignore[arg-type]
                            "media_type": mtype,
                            "title": broadcast.title,
                            "body_text": broadcast.body_text,
                            "media_url": signed_media_url,
                            "media_filename": safe_name,
                        },
                    )
                    tg_sent += 1

        broadcast.telegram_sent_count = tg_sent
        broadcast.telegram_failed_count = tg_failed
        await db.commit()
        await db.refresh(broadcast)

        if "IN_APP" in normalized_channels:
            for recipient in recipients:
                await redis_mgr.publish_user_event(
                    str(recipient.id),
                    "notification.new",
                    {
                        "broadcast_id": str(broadcast.id),
                        "category": "BROADCAST",
                        "title": broadcast.title,
                        "media_type": mtype,
                    },
                )

        return {
            "id": str(broadcast.id),
            "audience_type": broadcast.audience_type,
            "target_user_id": str(broadcast.target_user_id) if broadcast.target_user_id else None,
            "target_plan_code": broadcast.target_plan_code,
            "media_type": broadcast.media_type,
            "title": broadcast.title,
            "body_text": broadcast.body_text,
            "media_storage_path": broadcast.media_storage_path,
            "media_filename": broadcast.media_filename,
            "channels": broadcast.channels,
            "total_recipients": broadcast.total_recipients,
            "in_app_created_count": in_app_count,
            "telegram_sent_count": broadcast.telegram_sent_count,
            "telegram_failed_count": broadcast.telegram_failed_count,
            "created_at": broadcast.created_at.isoformat() if broadcast.created_at else None,
        }
