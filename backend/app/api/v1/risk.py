from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_redis
from app.core.redis import RedisManager
from app.core.responses import AppError, api_success
from app.models.ai_gamification import RiskAndPropProfile
from app.models.trading import TradingAccount
from app.models.user import User
from app.schemas.stage3 import CooldownLockRequest, RiskPropProfilePutRequest
from app.services.quant_engine import to_float
from app.services.connection_status import is_ea_connected
from app.services.risk_prop_guardian import (
    activate_hard_lock,
    disable_hard_lock,
    evaluate_account_risk_and_tilt,
)

router = APIRouter(prefix="/risk", tags=["Risk Guardian & Prop Guard"])


async def _get_owned_account(db: AsyncSession, account_id: UUID, user_id: UUID) -> TradingAccount:
    acc = await db.get(TradingAccount, account_id)
    if acc is None or acc.user_id != user_id:
        raise AppError(
            code="ACCOUNT_NOT_FOUND",
            message="Trading account not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return acc


def _serialize_risk_profile(rp: RiskAndPropProfile) -> dict[str, Any]:
    return {
        "id": str(rp.id),
        "account_id": str(rp.account_id),
        "daily_loss_limit_pct": float(rp.daily_loss_limit_pct),
        "daily_profit_target_pct": to_float(rp.daily_profit_target_pct),
        "weekly_loss_limit_pct": to_float(rp.weekly_loss_limit_pct),
        "monthly_loss_limit_pct": to_float(rp.monthly_loss_limit_pct),
        "max_total_dd_pct": float(rp.max_total_dd_pct),
        "max_risk_per_trade_pct": float(rp.max_risk_per_trade_pct),
        "prop_firm_name": rp.prop_firm_name,
        "dd_calculation_basis": rp.dd_calculation_basis,
        "reset_timezone": rp.reset_timezone,
        "phase_target_pct": to_float(rp.phase_target_pct),
        "consistency_rule_pct": to_float(rp.consistency_rule_pct),
        "news_restriction_mins": rp.news_restriction_mins,
        "enforcement_mode": rp.enforcement_mode,
        "cooldown_minutes_default": rp.cooldown_minutes_default,
        "allowed_trading_hours": rp.allowed_trading_hours,
    }


@router.get("/profiles/{account_id}")
async def get_risk_profile(
    account_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await _get_owned_account(db, account_id, current_user.id)
    rp = (
        await db.execute(
            select(RiskAndPropProfile).where(RiskAndPropProfile.account_id == account_id)
        )
    ).scalar_one_or_none()
    if rp is None:
        rp = RiskAndPropProfile(account_id=account_id)
        db.add(rp)
        await db.commit()
        await db.refresh(rp)
    return api_success(_serialize_risk_profile(rp))


@router.put("/profiles/{account_id}")
async def put_risk_profile(
    account_id: UUID,
    body: RiskPropProfilePutRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    await _get_owned_account(db, account_id, current_user.id)
    rp = (
        await db.execute(
            select(RiskAndPropProfile).where(RiskAndPropProfile.account_id == account_id)
        )
    ).scalar_one_or_none()
    if rp is None:
        rp = RiskAndPropProfile(account_id=account_id)
        db.add(rp)
        await db.flush()

    rp.daily_loss_limit_pct = Decimal(str(body.daily_loss_limit_pct))
    rp.daily_profit_target_pct = (
        Decimal(str(body.daily_profit_target_pct)) if body.daily_profit_target_pct is not None else None
    )
    rp.weekly_loss_limit_pct = (
        Decimal(str(body.weekly_loss_limit_pct)) if body.weekly_loss_limit_pct is not None else None
    )
    rp.monthly_loss_limit_pct = (
        Decimal(str(body.monthly_loss_limit_pct)) if body.monthly_loss_limit_pct is not None else None
    )
    rp.max_total_dd_pct = Decimal(str(body.max_total_dd_pct))
    rp.max_risk_per_trade_pct = Decimal(str(body.max_risk_per_trade_pct))
    rp.prop_firm_name = body.prop_firm_name
    rp.dd_calculation_basis = body.dd_calculation_basis
    rp.reset_timezone = body.reset_timezone
    rp.phase_target_pct = Decimal(str(body.phase_target_pct)) if body.phase_target_pct is not None else None
    rp.consistency_rule_pct = (
        Decimal(str(body.consistency_rule_pct)) if body.consistency_rule_pct is not None else None
    )
    rp.news_restriction_mins = body.news_restriction_mins
    rp.enforcement_mode = body.enforcement_mode
    rp.cooldown_minutes_default = body.cooldown_minutes_default
    rp.allowed_trading_hours = body.allowed_trading_hours

    await evaluate_account_risk_and_tilt(db, account_id, emit_alerts=False)
    await db.commit()
    await db.refresh(rp)
    await redis_mgr.publish_user_event(str(current_user.id), "risk.profile_updated", {"account_id": str(account_id)})
    return api_success(_serialize_risk_profile(rp))


@router.get("/accounts/{account_id}/status")
async def get_account_risk_status(
    account_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    account = await _get_owned_account(db, account_id, current_user.id)
    snapshot = await evaluate_account_risk_and_tilt(db, account_id, emit_alerts=False)
    snapshot.update({"last_heartbeat_at": account.last_heartbeat_at, "is_ea_connected": is_ea_connected(account.last_heartbeat_at)})
    await db.commit()
    return api_success(snapshot)


@router.post("/accounts/{account_id}/cooldown")
async def post_activate_cooldown(
    account_id: UUID,
    body: CooldownLockRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    acc = await _get_owned_account(db, account_id, current_user.id)
    cmd = await activate_hard_lock(
        db=db,
        account=acc,
        duration_minutes=body.duration_minutes,
        reason=body.reason,
        redis_mgr=redis_mgr,
    )
    await db.commit()
    return api_success(
        {
            "account_id": str(acc.id),
            "is_hard_locked": acc.is_hard_locked,
            "hard_lock_until": acc.hard_lock_until.isoformat() if acc.hard_lock_until else None,
            "hard_lock_reason": acc.hard_lock_reason,
            "command_id": str(cmd.id),
            "command_type": cmd.command_type,
        }
    )


@router.post("/accounts/{account_id}/unlock")
async def post_unlock_account(
    account_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    acc = await _get_owned_account(db, account_id, current_user.id)
    cmd = await disable_hard_lock(db=db, account=acc, redis_mgr=redis_mgr)
    await db.commit()
    return api_success(
        {
            "account_id": str(acc.id),
            "is_hard_locked": acc.is_hard_locked,
            "command_id": str(cmd.id),
            "command_type": cmd.command_type,
        }
    )
