from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.responses import api_success
from app.models.user import NotificationPreference, User
from app.schemas.notifications import (
    FcmDeviceRegisterRequest,
    NotificationPreferenceOut,
    NotificationPreferenceUpdate,
)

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
