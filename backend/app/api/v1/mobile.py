from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.responses import api_success
from app.models.admin import UserNotification
from app.models.analytics import Playbook
from app.models.trading import Trade, TradingAccount
from app.models.user import User
from app.services.quant_engine import compute_effective_trade_weight, ensure_utc
from app.services.subscription import get_active_user_subscription, serialize_subscription

router = APIRouter(prefix="/mobile", tags=["Mobile Android API"])


@router.get("/bootstrap")
async def get_mobile_bootstrap(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sub, plan = await get_active_user_subscription(db, current_user.id)

    accounts = (
        await db.execute(
            select(TradingAccount)
            .where(TradingAccount.user_id == current_user.id)
            .order_by(TradingAccount.created_at.asc())
        )
    ).scalars().all()
    now = datetime.now(timezone.utc)

    trades = (
        await db.execute(
            select(Trade)
            .where(Trade.user_id == current_user.id, Trade.status == "CLOSED")
            .order_by(Trade.close_time.desc().nulls_last())
        )
    ).scalars().all()

    w_total = 0.0
    w_wins = 0.0
    total_pnl = 0.0
    for tr in trades:
        w = compute_effective_trade_weight(tr, "WEIGHTED")
        w_total += w
        if (tr.net_pnl or 0) > 0:
            w_wins += w
        total_pnl += float(tr.net_pnl or 0)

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

    playbooks = (
        await db.execute(
            select(Playbook)
            .where(Playbook.user_id == current_user.id, Playbook.is_active.is_(True))
            .order_by(Playbook.created_at.asc())
        )
    ).scalars().all()

    await db.commit()

    features = dict(plan.features_json or {})
    return api_success(
        {
            "user": {
                "id": str(current_user.id),
                "username": current_user.username,
                "full_name": current_user.full_name,
                "phone_number": current_user.phone_number,
                "telegram_id": current_user.telegram_id,
                "locale": current_user.locale,
                "timezone": current_user.timezone,
                "role": current_user.role,
                "onboarding_completed": bool(current_user.onboarding_completed),
                "tour_completed": bool(current_user.tour_completed),
                "history_import_consent": current_user.history_import_consent,
            },
            "subscription": serialize_subscription(sub, plan, accounts_used=len(accounts)),
            "accounts": [
                {
                    "id": str(a.id),
                    "broker_name": a.broker_name,
                    "account_number": a.account_number,
                    "platform": a.platform,
                    "currency": a.currency,
                    "account_type": a.account_type,
                    "current_balance": float(a.current_balance or 0),
                    "current_equity": float(a.current_equity or 0),
                    "is_hard_locked": bool(a.is_hard_locked),
                    "is_online": bool(
                        a.last_heartbeat_at is not None
                        and (now - ensure_utc(a.last_heartbeat_at)) <= timedelta(seconds=90)
                    ),
                }
                for a in accounts
            ],
            "dashboard_summary": {
                "closed_trades": len(trades),
                "weighted_win_rate_pct": round((w_wins / w_total) * 100.0, 2) if w_total > 0 else 0.0,
                "total_net_pnl": round(total_pnl, 2),
                "total_balance": round(sum(float(a.current_balance or 0) for a in accounts), 2),
                "total_equity": round(sum(float(a.current_equity or 0) for a in accounts), 2),
            },
            "unread_notifications_count": unread_count,
            "playbooks": [
                {"id": str(p.id), "name": p.name, "style_category": p.style_category}
                for p in playbooks
            ],
            "ws_stream_url": "/ws/v1/stream",
            "feature_flags": {
                "voice_journal": bool(features.get("voice_journal", True)),
                "vision_audit": bool(features.get("vision_audit", False)),
                "edge_chat": bool(features.get("edge_chat", True)),
                "prop_guard_hard_lock": bool(features.get("prop_guard_hard_lock", False)),
                "mentor_portal": bool(features.get("mentor_portal", False)),
                "what_if_simulator": bool(features.get("what_if_simulator", True)),
                "enriched_history_sync": True,
                "bilingual_fa_en": True,
            },
            "min_supported_version": "1.0.0",
            "latest_android_version": "1.0.0",
        }
    )
