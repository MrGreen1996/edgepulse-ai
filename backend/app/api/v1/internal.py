from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_redis, verify_bot_internal_access
from app.api.v1.ai import get_gemini_service
from app.core.config import Settings, get_settings
from app.core.redis import RedisManager
from app.core.responses import AppError, api_success
from app.core.security import (
    generate_ea_token,
    generate_strong_password,
    hash_ea_token,
    hash_password,
    hash_token,
    normalize_e164_phone,
)
from app.models.ai_gamification import (
    GamificationProfile,
    RiskAndPropProfile,
    TraderDnaProfile,
)
from app.models.trading import GhostTrade, Trade, TradingAccount
from app.models.user import AuthToken, NotificationPreference, User
from app.schemas.auth import InternalTelegramRegisterRequest
from app.schemas.stage2 import TelegramGhostCreateRequest
from app.schemas.stage3 import (
    TelegramCheckInRequest,
    TelegramEdgeChatRequest,
    TelegramLockRequest,
)
from app.services.cold_start import upsert_daily_readiness
from app.services.gemini_ai import GeminiService
from app.services.risk_prop_guardian import (
    activate_hard_lock,
    disable_hard_lock,
    evaluate_account_risk_and_tilt,
)
from app.services.verified_cards import (
    build_balance_free_metrics,
    render_verified_card_png,
    render_verified_card_svg,
)

router = APIRouter(prefix="/internal", tags=["Internal"])


def _sanitize_username_base(raw: str | None, tg_id: int) -> str:
    if raw:
        cleaned = re.sub(r"[^a-zA-Z0-9_]", "", raw.lower())
        if len(cleaned) >= 3:
            return cleaned[:20]
    return f"trader_{str(tg_id)[-6:]}"


async def _generate_unique_username(
    db: AsyncSession,
    preferred: str | None,
    tg_id: int,
) -> str:
    base = _sanitize_username_base(preferred, tg_id)
    for attempt in range(10):
        candidate = base if attempt == 0 else f"{base}_{secrets.token_hex(2)}"
        existing = (
            await db.execute(select(User.id).where(User.username == candidate))
        ).scalar_one_or_none()
        if existing is None:
            return candidate
    return f"ep_{secrets.token_hex(5)}"


async def _create_magic_login_link(
    db: AsyncSession,
    user: User,
    settings: Settings,
) -> tuple[str, datetime]:
    raw_magic = secrets.token_urlsafe(36)
    magic_hash = hash_token(raw_magic, settings.JWT_SECRET_KEY)
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=settings.MAGIC_LOGIN_EXPIRE_MINUTES
    )
    db.add(
        AuthToken(
            user_id=user.id,
            token_type="magic_login",
            token_hash=magic_hash,
            expires_at=expires_at,
            device_info={"source": "telegram_bot"},
        )
    )
    domain = settings.APP_DOMAIN.rstrip("/")
    return f"{domain}/auth/magic?token={raw_magic}", expires_at


@router.post(
    "/telegram/register-contact",
    dependencies=[Depends(verify_bot_internal_access)],
)
async def register_telegram_contact(
    body: InternalTelegramRegisterRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    redis_mgr: RedisManager = Depends(get_redis),
):
    if body.contact_user_id != body.telegram_id:
        raise AppError(
            code="CONTACT_SPOOF_DETECTED",
            message="Shared contact user_id does not match sender telegram_id",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    try:
        e164_phone = normalize_e164_phone(body.phone_number)
    except ValueError as exc:
        raise AppError(
            code="INVALID_PHONE_NUMBER",
            message=str(exc),
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    existing_user = (
        await db.execute(select(User).where(User.telegram_id == body.telegram_id))
    ).scalar_one_or_none()

    if existing_user is not None:
        acct = (
            await db.execute(
                select(TradingAccount)
                .where(TradingAccount.user_id == existing_user.id)
                .order_by(TradingAccount.created_at.asc())
            )
        ).scalars().first()

        magic_url, magic_exp = await _create_magic_login_link(db, existing_user, settings)
        await db.commit()
        await redis_mgr.publish_user_event(str(existing_user.id), "auth.magic_link_created", {"source": "TELEGRAM"})
        domain = settings.APP_DOMAIN.rstrip("/")
        return api_success(
            data={
                "already_registered": True,
                "user_id": str(existing_user.id),
                "username": existing_user.username,
                "phone_number": existing_user.phone_number,
                "temporary_password": None,
                "account_id": str(acct.id) if acct else None,
                "ea_api_token": None,
                "ea_api_token_prefix": acct.ea_api_token_prefix if acct else None,
                "magic_login_url": magic_url,
                "magic_login_expires_at": magic_exp.isoformat(),
                "miniapp_url": f"{domain}/miniapp",
            }
        )

    phone_owner = (
        await db.execute(select(User).where(User.phone_number == e164_phone))
    ).scalar_one_or_none()
    if phone_owner is not None:
        raise AppError(
            code="PHONE_ALREADY_REGISTERED",
            message="This phone number is already linked to another Telegram account",
            status_code=status.HTTP_409_CONFLICT,
        )

    username = await _generate_unique_username(db, body.telegram_username, body.telegram_id)
    raw_password = generate_strong_password(12)
    raw_ea_token, ea_prefix = generate_ea_token()

    assigned_role = "trader"
    admin_tg_raw = str(settings.ADMIN_TELEGRAM_ID or "").strip()
    if admin_tg_raw:
        try:
            if int(admin_tg_raw) == body.telegram_id:
                assigned_role = "admin"
        except ValueError:
            pass

    user = User(
        telegram_id=body.telegram_id,
        phone_number=e164_phone,
        phone_verified_via_contact=True,
        username=username,
        password_hash=hash_password(raw_password),
        full_name=body.full_name,
        locale=body.locale,
        timezone="Asia/Tehran" if body.locale == "fa" else "UTC",
        role=assigned_role,
        is_active=True,
        last_active_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await db.flush()

    account = TradingAccount(
        user_id=user.id,
        broker_name="MetaTrader",
        account_number="PENDING",
        platform="MT5",
        currency="USD",
        account_type="personal",
        ea_api_token_hash=hash_ea_token(raw_ea_token, settings.EA_TOKEN_PEPPER),
        ea_api_token_prefix=ea_prefix,
        initial_balance=Decimal("0.00"),
        current_balance=Decimal("0.00"),
        current_equity=Decimal("0.00"),
    )
    db.add(account)
    await db.flush()

    db.add(
        RiskAndPropProfile(
            account_id=account.id,
            daily_loss_limit_pct=Decimal("5.00"),
            max_total_dd_pct=Decimal("10.00"),
            max_risk_per_trade_pct=Decimal("1.00"),
        )
    )
    db.add(
        NotificationPreference(
            user_id=user.id,
            risk_alerts_channels=["TELEGRAM", "WEB", "MT_PANEL"],
            trade_qna_channels=["TELEGRAM", "WEB"],
            debrief_channels=["TELEGRAM", "WEB"],
            scalper_throttle_enabled=True,
            throttle_window_mins=15,
            throttle_max_trades=3,
            fcm_device_tokens=[],
        )
    )
    db.add(
        GamificationProfile(
            user_id=user.id,
            total_xp=0,
            level_rank="Rookie",
            tilt_meter_score=0,
            daily_hp_remaining_pct=Decimal("100.00"),
            league_tier="Bronze",
        )
    )
    db.add(
        TraderDnaProfile(
            user_id=user.id,
            calibration_stage=0,
            total_tracked_trades=0,
            calibration_progress_pct=Decimal("0.00"),
            tone_preference="balanced",
        )
    )

    magic_url, magic_exp = await _create_magic_login_link(db, user, settings)
    await db.commit()
    await redis_mgr.publish_user_event(str(user.id), "account.created", {"account_id": str(account.id), "source": "TELEGRAM"})

    domain = settings.APP_DOMAIN.rstrip("/")
    return api_success(
        status_code=status.HTTP_201_CREATED,
        data={
            "already_registered": False,
            "user_id": str(user.id),
            "username": user.username,
            "phone_number": user.phone_number,
            "temporary_password": raw_password,
            "account_id": str(account.id),
            "ea_api_token": raw_ea_token,
            "ea_api_token_prefix": ea_prefix,
            "magic_login_url": magic_url,
            "magic_login_expires_at": magic_exp.isoformat(),
            "miniapp_url": f"{domain}/miniapp",
        },
    )


@router.get(
    "/telegram/user/{telegram_id}/status",
    dependencies=[Depends(verify_bot_internal_access)],
)
async def get_telegram_user_status(
    telegram_id: int,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    user = (
        await db.execute(select(User).where(User.telegram_id == telegram_id))
    ).scalar_one_or_none()
    if user is None:
        return api_success(data={"registered": False})

    accounts = (
        await db.execute(
            select(TradingAccount)
            .where(TradingAccount.user_id == user.id)
            .order_by(TradingAccount.created_at.asc())
        )
    ).scalars().all()
    open_trades_count = int(
        (
            await db.execute(
                select(func.count(Trade.id)).where(
                    Trade.user_id == user.id,
                    Trade.status == "OPEN",
                )
            )
        ).scalar()
        or 0
    )
    total_trades_count = int(
        (
            await db.execute(
                select(func.count(Trade.id)).where(Trade.user_id == user.id)
            )
        ).scalar()
        or 0
    )
    magic_url, magic_exp = await _create_magic_login_link(db, user, settings)
    await db.commit()
    domain = settings.APP_DOMAIN.rstrip("/")

    return api_success(
        data={
            "registered": True,
            "user_id": str(user.id),
            "username": user.username,
            "phone_number": user.phone_number,
            "magic_login_url": magic_url,
            "magic_login_expires_at": magic_exp.isoformat(),
            "miniapp_url": f"{domain}/miniapp",
            "open_trades_count": open_trades_count,
            "total_trades_count": total_trades_count,
            "accounts": [
                {
                    "id": str(a.id),
                    "broker_name": a.broker_name,
                    "account_number": a.account_number,
                    "platform": a.platform,
                    "ea_api_token_prefix": a.ea_api_token_prefix,
                    "current_balance": float(a.current_balance),
                    "current_equity": float(a.current_equity),
                    "last_heartbeat_at": a.last_heartbeat_at.isoformat() if a.last_heartbeat_at else None,
                    "is_hard_locked": a.is_hard_locked,
                }
                for a in accounts
            ],
        }
    )


@router.post(
    "/telegram/ghost-trades",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(verify_bot_internal_access)],
)
async def create_telegram_ghost_trade(
    body: TelegramGhostCreateRequest,
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    user = (
        await db.execute(select(User).where(User.telegram_id == body.telegram_id))
    ).scalar_one_or_none()
    if user is None:
        raise AppError(
            code="USER_NOT_REGISTERED",
            message="Telegram user is not registered yet",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    account = (
        await db.execute(
            select(TradingAccount)
            .where(TradingAccount.user_id == user.id)
            .order_by(TradingAccount.created_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if account is None:
        raise AppError(
            code="ACCOUNT_NOT_FOUND",
            message="No trading account linked to user",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    ghost = GhostTrade(
        user_id=user.id,
        account_id=account.id,
        symbol=body.symbol.strip().upper(),
        direction=body.direction,
        planned_entry=body.planned_entry,
        planned_sl=body.planned_sl,
        planned_tp=body.planned_tp,
        hesitation_reason=body.hesitation_reason,
        emotion_tag=body.emotion_tag,
        status="TRACKING",
    )
    db.add(ghost)
    await db.commit()
    await db.refresh(ghost)
    await redis_mgr.publish_user_event(str(user.id), "ghost.created", {"id": str(ghost.id), "account_id": str(account.id), "source": "TELEGRAM"})

    risk_dist = abs(float(ghost.planned_entry) - float(ghost.planned_sl))
    planned_rr = (
        round(abs(float(ghost.planned_tp) - float(ghost.planned_entry)) / risk_dist, 2)
        if risk_dist > 0
        else None
    )
    return api_success(
        status_code=status.HTTP_201_CREATED,
        data={
            "id": str(ghost.id),
            "symbol": ghost.symbol,
            "direction": ghost.direction,
            "planned_entry": float(ghost.planned_entry),
            "planned_sl": float(ghost.planned_sl),
            "planned_tp": float(ghost.planned_tp),
            "planned_rr": planned_rr,
            "emotion_tag": ghost.emotion_tag,
            "hesitation_reason": ghost.hesitation_reason,
            "status": ghost.status,
        },
    )


async def _get_registered_tg_user(db: AsyncSession, telegram_id: int) -> User:
    user = (
        await db.execute(select(User).where(User.telegram_id == telegram_id))
    ).scalar_one_or_none()
    if user is None:
        raise AppError(
            code="USER_NOT_REGISTERED",
            message="Telegram user is not registered yet",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return user


@router.post(
    "/telegram/voice-journal",
    dependencies=[Depends(verify_bot_internal_access)],
)
async def telegram_voice_journal(
    file: Annotated[UploadFile, File(...)],
    telegram_id: Annotated[int, Form(...)],
    trade_id: Annotated[UUID | None, Form()] = None,
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
    gemini: GeminiService = Depends(get_gemini_service),
):
    user = await _get_registered_tg_user(db, telegram_id)
    audio_bytes = await file.read()
    res = await gemini.parse_voice_to_journal(
        db=db,
        user=user,
        audio_bytes=audio_bytes,
        mime_type=file.content_type or "audio/ogg",
        trade_id=trade_id,
        channel="TELEGRAM",
        redis_mgr=redis_mgr,
    )
    return api_success(res)


@router.post(
    "/telegram/flight-check",
    dependencies=[Depends(verify_bot_internal_access)],
)
async def telegram_flight_check(
    telegram_id: Annotated[int, Form(...)],
    symbol: Annotated[str, Form(...)],
    direction: Annotated[str, Form(...)],
    idea_text: Annotated[str | None, Form()] = None,
    file: Annotated[UploadFile | None, File()] = None,
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
    redis_mgr: RedisManager = Depends(get_redis),
):
    user = await _get_registered_tg_user(db, telegram_id)
    img_bytes = await file.read() if file is not None else None
    side = "SELL" if direction.strip().upper() == "SELL" else "BUY"
    res = await gemini.run_pre_trade_flight_check(
        db=db,
        user=user,
        symbol=symbol,
        direction=side,
        idea_text=idea_text,
        chart_image_bytes=img_bytes,
        image_mime_type=file.content_type if file and file.content_type else "image/png",
        channel="TELEGRAM",
    )
    await redis_mgr.publish_user_event(str(user.id), "ai.flight_check_completed", {"source": "TELEGRAM"})
    return api_success(res)


@router.post(
    "/telegram/edge-chat",
    dependencies=[Depends(verify_bot_internal_access)],
)
async def telegram_edge_chat(
    body: TelegramEdgeChatRequest,
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
    redis_mgr: RedisManager = Depends(get_redis),
):
    user = await _get_registered_tg_user(db, body.telegram_id)
    res = await gemini.chat_with_your_edge(
        db=db,
        user=user,
        question=body.question,
        channel="TELEGRAM",
    )
    await redis_mgr.publish_user_event(str(user.id), "ai.chat_updated", {"source": "TELEGRAM"})
    return api_success(res)


@router.post(
    "/telegram/checkin",
    dependencies=[Depends(verify_bot_internal_access)],
)
async def telegram_daily_checkin(
    body: TelegramCheckInRequest,
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    user = await _get_registered_tg_user(db, body.telegram_id)
    data = await upsert_daily_readiness(
        db=db,
        user_id=user.id,
        sleep_score=body.sleep_score,
        stress_score=body.stress_score,
        focus_score=body.focus_score,
        notes=body.notes,
        checked_in_via="TELEGRAM",
    )
    await db.commit()
    await redis_mgr.publish_user_event(str(user.id), "readiness.updated", {**data, "source": "TELEGRAM"})
    return api_success(data)


@router.get(
    "/telegram/hud/{telegram_id}",
    dependencies=[Depends(verify_bot_internal_access)],
)
async def telegram_hud_snapshot(
    telegram_id: int,
    db: AsyncSession = Depends(get_db),
):
    user = await _get_registered_tg_user(db, telegram_id)
    gp = (
        await db.execute(select(GamificationProfile).where(GamificationProfile.user_id == user.id))
    ).scalar_one_or_none()
    acc = (
        await db.execute(
            select(TradingAccount)
            .where(TradingAccount.user_id == user.id)
            .order_by(TradingAccount.created_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    risk_snap = (
        await evaluate_account_risk_and_tilt(db, acc.id, emit_alerts=False)
        if acc is not None
        else {}
    )
    await db.commit()
    return api_success(
        {
            "username": user.username,
            "level_rank": gp.level_rank if gp else "Rookie",
            "league_tier": gp.league_tier if gp else "Bronze",
            "total_xp": gp.total_xp if gp else 0,
            "discipline_streak": gp.current_discipline_streak if gp else 0,
            "daily_hp_remaining_pct": risk_snap.get("daily_hp_remaining_pct", 100.0),
            "tilt_meter_score": risk_snap.get("tilt_meter_score", 0),
            "is_hard_locked": acc.is_hard_locked if acc else False,
            "account_id": str(acc.id) if acc else None,
        }
    )


@router.post(
    "/telegram/lock",
    dependencies=[Depends(verify_bot_internal_access)],
)
async def telegram_lock_control(
    body: TelegramLockRequest,
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    user = await _get_registered_tg_user(db, body.telegram_id)
    accounts = (
        await db.execute(select(TradingAccount).where(TradingAccount.user_id == user.id))
    ).scalars().all()
    if not accounts:
        raise AppError(
            code="ACCOUNT_NOT_FOUND",
            message="No trading accounts found for user",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    affected = []
    for acc in accounts:
        if body.action == "LOCK":
            await activate_hard_lock(
                db=db,
                account=acc,
                duration_minutes=body.duration_minutes,
                reason=body.reason,
                redis_mgr=redis_mgr,
            )
        else:
            await disable_hard_lock(db=db, account=acc, redis_mgr=redis_mgr)
        affected.append(str(acc.id))

    await db.commit()
    return api_success(
        {
            "action": body.action,
            "duration_minutes": body.duration_minutes if body.action == "LOCK" else 0,
            "accounts_updated": affected,
        }
    )


@router.get(
    "/telegram/verified-card/{telegram_id}",
    dependencies=[Depends(verify_bot_internal_access)],
)
async def telegram_verified_card(
    telegram_id: int,
    format: str = Query(default="png", pattern="^(svg|png|json)$"),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_registered_tg_user(db, telegram_id)
    metrics = await build_balance_free_metrics(db, user)
    safe_metrics = {k: v for k, v in metrics.items() if k != "recent_trades"}
    if format == "json":
        return api_success(safe_metrics)
    if format == "svg":
        return Response(content=render_verified_card_svg(safe_metrics), media_type="image/svg+xml")
    return Response(content=render_verified_card_png(safe_metrics), media_type="image/png")
