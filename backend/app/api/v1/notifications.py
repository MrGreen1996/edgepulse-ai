from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.responses import AppError, api_success
from app.models.admin import UserNotification
from app.models.user import NotificationPreference, User
from app.schemas.notifications import (
    FcmDeviceRegisterRequest,
    NotificationPreferenceOut,
    NotificationPreferenceUpdate,
)
from app.services.quant_engine import ensure_utc
from app.services.storage import SupabaseStorageClient, storage_client

router = APIRouter(prefix="/notifications", tags=["Notifications"])


async def _get_or_create_prefs(
    db: AsyncSession,
    user: User,
) -> NotificationPreference:
    stmt = select(NotificationPreference).where(NotificationPreference.user_id == user.id)
    pref = (await db.execute(stmt)).scalar_one_or_none()
    if pref is None:
        pref = NotificationPreference(
            user_id=user.id,
            risk_alerts_channels=["TELEGRAM", "WEB", "MT_PANEL"],
            trade_qna_channels=["TELEGRAM", "WEB"],
            debrief_channels=["TELEGRAM", "WEB"],
            scalper_throttle_enabled=True,
            throttle_window_mins=15,
            throttle_max_trades=3,
            fcm_device_tokens=[],
        )
        db.add(pref)
        await db.commit()
        await db.refresh(pref)
    return pref


def _serialize_prefs(pref: NotificationPreference) -> dict:
    return NotificationPreferenceOut(
        id=pref.id,
        user_id=pref.user_id,
        risk_alerts_channels=list(pref.risk_alerts_channels or []),
        trade_qna_channels=list(pref.trade_qna_channels or []),
        debrief_channels=list(pref.debrief_channels or []),
        scalper_throttle_enabled=pref.scalper_throttle_enabled,
        throttle_window_mins=pref.throttle_window_mins,
        throttle_max_trades=pref.throttle_max_trades,
        registered_devices_count=len(pref.fcm_device_tokens or []),
    ).model_dump(mode="json")


@router.get("/preferences")
async def get_notification_preferences(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pref = await _get_or_create_prefs(db, current_user)
    return api_success(data=_serialize_prefs(pref))


@router.patch("/preferences")
async def update_notification_preferences(
    body: NotificationPreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pref = await _get_or_create_prefs(db, current_user)
    if body.risk_alerts_channels is not None:
        pref.risk_alerts_channels = list(dict.fromkeys(body.risk_alerts_channels))
    if body.trade_qna_channels is not None:
        pref.trade_qna_channels = list(dict.fromkeys(body.trade_qna_channels))
    if body.debrief_channels is not None:
        pref.debrief_channels = list(dict.fromkeys(body.debrief_channels))
    if body.scalper_throttle_enabled is not None:
        pref.scalper_throttle_enabled = body.scalper_throttle_enabled
    if body.throttle_window_mins is not None:
        pref.throttle_window_mins = body.throttle_window_mins
    if body.throttle_max_trades is not None:
        pref.throttle_max_trades = body.throttle_max_trades

    await db.commit()
    await db.refresh(pref)
    return api_success(data=_serialize_prefs(pref))


@router.post("/devices")
async def register_fcm_device(
    body: FcmDeviceRegisterRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pref = await _get_or_create_prefs(db, current_user)
    existing = list(pref.fcm_device_tokens or [])
    filtered = [d for d in existing if d.get("token") != body.device_token]
    filtered.append(
        {
            "token": body.device_token,
            "platform": body.platform,
            "device_name": body.device_name,
            "registered_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    pref.fcm_device_tokens = filtered
    await db.commit()
    await db.refresh(pref)
    return api_success(
        data={
            "registered": True,
            "registered_devices_count": len(pref.fcm_device_tokens),
        }
    )


@router.delete("/devices/{token}")
async def unregister_fcm_device(
    token: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pref = await _get_or_create_prefs(db, current_user)
    cleaned = token.strip()
    existing = list(pref.fcm_device_tokens or [])
    remaining = [
        d
        for d in existing
        if (d.get("token") if isinstance(d, dict) else d) != cleaned
    ]
    removed = len(remaining) != len(existing)
    if removed:
        pref.fcm_device_tokens = remaining
        await db.commit()
    return api_success(
        data={
            "unregistered": removed,
            "registered_devices_count": len(remaining),
        }
    )


@router.get("/inbox")
async def get_notifications_inbox(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    unread_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(UserNotification).where(UserNotification.user_id == current_user.id)
    if unread_only:
        stmt = stmt.where(UserNotification.is_read.is_(False))
    stmt = stmt.order_by(UserNotification.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await db.execute(stmt)).scalars().all()

    total_stmt = select(func.count(UserNotification.id)).where(UserNotification.user_id == current_user.id)
    if unread_only:
        total_stmt = total_stmt.where(UserNotification.is_read.is_(False))
    total = int((await db.execute(total_stmt)).scalar() or 0)
    unread_count = int(
        (
            await db.execute(
                select(func.count(UserNotification.id)).where(
                    UserNotification.user_id == current_user.id,
                    UserNotification.is_read.is_(False),
                )
            )
        ).scalar()
        or 0
    )

    items = []
    for n in rows:
        media_url: str | None = None
        if n.media_storage_path and storage_client.is_configured:
            try:
                media_url = await storage_client.create_signed_url(n.media_storage_path, expires_in=3600)
            except Exception:
                media_url = None
        items.append(
            {
                "id": str(n.id),
                "category": n.category,
                "title": n.title,
                "body_text": n.body_text,
                "media_type": n.media_type,
                "media_filename": n.media_filename,
                "media_url": media_url,
                "is_read": bool(n.is_read),
                "read_at": ensure_utc(n.read_at).isoformat() if n.read_at else None,
                "created_at": ensure_utc(n.created_at).isoformat() if n.created_at else None,
            }
        )

    return api_success(
        {
            "items": items,
            "unread_count": unread_count,
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.post("/inbox/{notification_id}/read")
async def mark_notification_read(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    notif = await db.get(UserNotification, notification_id)
    if notif is None or notif.user_id != current_user.id:
        raise AppError(
            code="NOTIFICATION_NOT_FOUND",
            message="Notification not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
        await db.commit()
    return api_success({"id": str(notif.id), "is_read": True})


@router.post("/inbox/read-all")
async def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    await db.execute(
        update(UserNotification)
        .where(
            UserNotification.user_id == current_user.id,
            UserNotification.is_read.is_(False),
        )
        .values(is_read=True, read_at=now)
    )
    await db.commit()
    return api_success({"marked_all_read": True})
