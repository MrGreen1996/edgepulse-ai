from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_redis
from app.core.redis import RedisManager
from app.core.responses import AppError, api_success
from app.models.analytics import Playbook
from app.models.trading import GhostTrade, TradingAccount
from app.models.user import User
from app.schemas.stage2 import (
    GhostTradeCreateRequest,
    GhostTradeResolveRequest,
    GhostTradeUpdateRequest,
)
from app.services.quant_engine import clean_float, ensure_utc, to_float

router = APIRouter(prefix="/ghost-trades", tags=["Ghost Trades"])


def _serialize_ghost(g: GhostTrade) -> dict[str, Any]:
    planned_rr = None
    risk_dist = abs(float(g.planned_entry) - float(g.planned_sl))
    if risk_dist > 0:
        planned_rr = clean_float(abs(float(g.planned_tp) - float(g.planned_entry)) / risk_dist, 4)

    return {
        "id": str(g.id),
        "user_id": str(g.user_id),
        "account_id": str(g.account_id),
        "symbol": g.symbol,
        "direction": g.direction,
        "setup_id": str(g.setup_id) if g.setup_id else None,
        "planned_entry": float(g.planned_entry),
        "planned_sl": float(g.planned_sl),
        "planned_tp": float(g.planned_tp),
        "planned_rr": planned_rr,
        "hesitation_reason": g.hesitation_reason,
        "emotion_tag": g.emotion_tag,
        "status": g.status,
        "hypothetical_r": to_float(g.hypothetical_r),
        "cost_of_hesitation_usd": to_float(g.cost_of_hesitation_usd),
        "created_at": ensure_utc(g.created_at).isoformat() if g.created_at else None,
        "resolved_at": ensure_utc(g.resolved_at).isoformat() if g.resolved_at else None,
    }


def _compute_hesitation_summary(items: list[GhostTrade]) -> dict[str, Any]:
    tracking = sum(1 for g in items if g.status == "TRACKING")
    won = sum(1 for g in items if g.status == "WON")
    lost = sum(1 for g in items if g.status == "LOST")
    total_cost = sum(max(0.0, to_float(g.cost_of_hesitation_usd) or 0.0) for g in items)
    total_hyp_r = sum(to_float(g.hypothetical_r) or 0.0 for g in items if g.hypothetical_r is not None)
    resolved_binary = won + lost
    return {
        "total_count": len(items),
        "tracking_count": tracking,
        "won_count": won,
        "lost_count": lost,
        "missed_win_rate_pct": clean_float((won / resolved_binary * 100.0) if resolved_binary > 0 else 0.0, 2),
        "total_cost_of_hesitation_usd": clean_float(total_cost, 2),
        "total_hypothetical_r": clean_float(total_hyp_r, 4),
    }


async def _resolve_user_account(db: AsyncSession, user_id: UUID, account_id: UUID | None) -> TradingAccount:
    if account_id is not None:
        acc = await db.get(TradingAccount, account_id)
        if acc is None or acc.user_id != user_id:
            raise AppError(
                code="ACCOUNT_NOT_FOUND",
                message="Trading account not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return acc

    acc = (
        await db.execute(
            select(TradingAccount)
            .where(TradingAccount.user_id == user_id)
            .order_by(TradingAccount.created_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if acc is None:
        raise AppError(
            code="ACCOUNT_NOT_FOUND",
            message="No trading account registered for this user",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return acc


@router.get("")
async def list_ghost_trades(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    base_stmt = select(GhostTrade).where(GhostTrade.user_id == current_user.id).order_by(GhostTrade.created_at.desc())
    all_rows = list((await db.execute(base_stmt)).scalars().all())
    filtered = all_rows
    if status_filter and status_filter.strip() and status_filter.upper() != "ALL":
        target = status_filter.strip().upper()
        filtered = [g for g in all_rows if g.status.upper() == target]

    return api_success(
        {
            "items": [_serialize_ghost(g) for g in filtered],
            "summary": _compute_hesitation_summary(all_rows),
        }
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_ghost_trade(
    body: GhostTradeCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    acc = await _resolve_user_account(db, current_user.id, body.account_id)
    if body.setup_id is not None:
        pb = await db.get(Playbook, body.setup_id)
        if pb is None or pb.user_id != current_user.id:
            raise AppError(
                code="PLAYBOOK_NOT_FOUND",
                message="Playbook not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

    ghost = GhostTrade(
        user_id=current_user.id,
        account_id=acc.id,
        setup_id=body.setup_id,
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
    await redis_mgr.publish_user_event(str(current_user.id), "ghost.created", _serialize_ghost(ghost))
    return api_success(data=_serialize_ghost(ghost), status_code=status.HTTP_201_CREATED)


def _apply_resolution_math(
    ghost: GhostTrade,
    target_status: str,
    hypothetical_r: Decimal | None,
    exit_price: Decimal | None,
    account_balance: Decimal | None,
    risk_usd_override: Decimal | None = None,
) -> None:
    entry = float(ghost.planned_entry)
    sl = float(ghost.planned_sl)
    tp = float(ghost.planned_tp)
    risk_dist = abs(entry - sl)

    calc_r: float | None = to_float(hypothetical_r)
    if calc_r is None:
        if exit_price is not None and risk_dist > 0:
            ex = float(exit_price)
            move = (ex - entry) if ghost.direction == "BUY" else (entry - ex)
            calc_r = move / risk_dist
        elif target_status == "WON" and risk_dist > 0:
            calc_r = abs(tp - entry) / risk_dist
        elif target_status == "LOST":
            calc_r = -1.0
        elif target_status == "EXPIRED":
            calc_r = 0.0

    ghost.status = target_status
    if calc_r is not None:
        ghost.hypothetical_r = Decimal(str(round(calc_r, 4)))
        risk_usd = to_float(risk_usd_override)
        if risk_usd is None:
            bal = to_float(account_balance)
            risk_usd = (bal * 0.01) if (bal is not None and bal > 0) else 100.0
        cost = calc_r * risk_usd
        ghost.cost_of_hesitation_usd = Decimal(str(round(cost, 4)))
    if target_status in {"WON", "LOST", "EXPIRED", "CANCELLED"}:
        ghost.resolved_at = datetime.now(timezone.utc)
    else:
        ghost.resolved_at = None


@router.patch("/{ghost_id}")
async def update_ghost_trade(
    ghost_id: UUID,
    body: GhostTradeUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    ghost = await db.get(GhostTrade, ghost_id)
    if ghost is None or ghost.user_id != current_user.id:
        raise AppError(
            code="GHOST_TRADE_NOT_FOUND",
            message="Ghost trade not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    fields_set = body.model_fields_set
    for field in ("direction", "setup_id", "planned_entry", "planned_sl", "planned_tp", "hesitation_reason", "emotion_tag"):
        if field in fields_set:
            setattr(ghost, field, getattr(body, field))
    if "symbol" in fields_set and body.symbol:
        ghost.symbol = body.symbol.strip().upper()

    if "status" in fields_set and body.status is not None:
        acc = await db.get(TradingAccount, ghost.account_id)
        _apply_resolution_math(
            ghost=ghost,
            target_status=body.status,
            hypothetical_r=body.hypothetical_r if "hypothetical_r" in fields_set else ghost.hypothetical_r,
            exit_price=None,
            account_balance=acc.current_balance if acc else None,
        )
    if "hypothetical_r" in fields_set and body.hypothetical_r is not None:
        ghost.hypothetical_r = body.hypothetical_r
    if "cost_of_hesitation_usd" in fields_set and body.cost_of_hesitation_usd is not None:
        ghost.cost_of_hesitation_usd = body.cost_of_hesitation_usd

    await db.commit()
    await db.refresh(ghost)
    await redis_mgr.publish_user_event(str(current_user.id), "ghost.updated", _serialize_ghost(ghost))
    return api_success(_serialize_ghost(ghost))


@router.post("/{ghost_id}/resolve")
async def resolve_ghost_trade(
    ghost_id: UUID,
    body: GhostTradeResolveRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    ghost = await db.get(GhostTrade, ghost_id)
    if ghost is None or ghost.user_id != current_user.id:
        raise AppError(
            code="GHOST_TRADE_NOT_FOUND",
            message="Ghost trade not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    acc = await db.get(TradingAccount, ghost.account_id)
    _apply_resolution_math(
        ghost=ghost,
        target_status=body.status,
        hypothetical_r=body.hypothetical_r,
        exit_price=body.exit_price,
        account_balance=acc.current_balance if acc else None,
        risk_usd_override=body.risk_usd_override,
    )
    await db.commit()
    await db.refresh(ghost)
    await redis_mgr.publish_user_event(str(current_user.id), "ghost.resolved", _serialize_ghost(ghost))
    return api_success(_serialize_ghost(ghost))


@router.delete("/{ghost_id}")
async def delete_ghost_trade(
    ghost_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    ghost = await db.get(GhostTrade, ghost_id)
    if ghost is None or ghost.user_id != current_user.id:
        raise AppError(
            code="GHOST_TRADE_NOT_FOUND",
            message="Ghost trade not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    await db.delete(ghost)
    await db.commit()
    await redis_mgr.publish_user_event(str(current_user.id), "ghost.deleted", {"id": str(ghost_id)})
    return api_success({"id": str(ghost_id), "deleted": True})
