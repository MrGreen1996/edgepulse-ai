from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.responses import api_success
from app.models.ai_gamification import GamificationProfile, TraderDnaProfile
from app.models.trading import Trade, TradingAccount
from app.models.user import User
from app.services.quant_engine import compute_effective_trade_weight
from app.services.trade_ingest import ensure_utc
from app.services.connection_status import is_ea_connected

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/summary")
async def get_dashboard_summary(
    account_id: UUID | None = None,
    source_scope: Literal["WEIGHTED", "LIVE_ONLY", "HISTORY_ONLY", "ALL_UNWEIGHTED"] = Query(default="WEIGHTED"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    acct_stmt = select(TradingAccount).where(TradingAccount.user_id == current_user.id)
    if account_id is not None:
        acct_stmt = acct_stmt.where(TradingAccount.id == account_id)
    accounts = (await db.execute(acct_stmt)).scalars().all()

    now = datetime.now(timezone.utc)
    connected_accounts = sum(
        1
        for a in accounts
        if is_ea_connected(a.last_heartbeat_at, now)
    )
    any_hard_locked = any(a.is_hard_locked for a in accounts)
    hard_lock_until = max(
        (ensure_utc(a.hard_lock_until) for a in accounts if a.is_hard_locked and a.hard_lock_until),
        default=None,
    )
    total_balance = sum((float(a.current_balance) for a in accounts), 0.0)
    total_equity = sum((float(a.current_equity) for a in accounts), 0.0)

    trade_stmt = select(Trade).where(Trade.user_id == current_user.id)
    if account_id is not None:
        trade_stmt = trade_stmt.where(Trade.account_id == account_id)
    all_trades = (await db.execute(trade_stmt)).scalars().all()

    live_trades_count = sum(
        1
        for t in all_trades
        if not t.is_imported_history and str(t.data_source or "LIVE_EA").upper() == "LIVE_EA"
    )
    history_trades_count = len(all_trades) - live_trades_count

    scoped_trades = [t for t in all_trades if compute_effective_trade_weight(t, source_scope) > 0.0 or t.status in {"OPEN", "PENDING"}]
    open_trades = [t for t in all_trades if t.status == "OPEN"]
    pending_trades = [t for t in all_trades if t.status == "PENDING"]
    closed_pairs = [
        (t, compute_effective_trade_weight(t, source_scope))
        for t in scoped_trades
        if t.status == "CLOSED" and compute_effective_trade_weight(t, source_scope) > 0.0
    ]

    wins = [(t, w) for t, w in closed_pairs if (t.net_pnl or 0) > 0]
    losses = [(t, w) for t, w in closed_pairs if (t.net_pnl or 0) < 0]
    breakevens = [(t, w) for t, w in closed_pairs if (t.net_pnl or 0) == 0]

    total_closed = len(closed_pairs)
    w_total = sum(w for _, w in closed_pairs)
    w_wins = sum(w for _, w in wins)
    win_rate_pct = round((w_wins / w_total) * 100.0, 2) if w_total > 0 else 0.0
    total_net_pnl = round(sum((float(t.net_pnl or 0) for t, _ in closed_pairs), 0.0), 2)

    gross_wins = sum((float(t.net_pnl or 0) * w for t, w in wins), 0.0)
    gross_losses = abs(sum((float(t.net_pnl or 0) * w for t, w in losses), 0.0))
    profit_factor = round(gross_wins / gross_losses, 2) if gross_losses > 0 else None

    r_pairs = [(float(t.rr_realized), w) for t, w in closed_pairs if t.rr_realized is not None]
    r_den = sum(w for _, w in r_pairs)
    avg_rr_realized = round(sum(rv * w for rv, w in r_pairs) / r_den, 2) if r_den > 0 else None
    expectancy_r = avg_rr_realized

    disc_pairs = [(float(t.discipline_score), w) for t, w in closed_pairs if t.discipline_score is not None]
    disc_den = sum(w for _, w in disc_pairs)
    avg_discipline_score = (
        round(sum(dv * w for dv, w in disc_pairs) / disc_den, 1) if disc_den > 0 else None
    )

    gamif = (
        await db.execute(
            select(GamificationProfile).where(GamificationProfile.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    dna = (
        await db.execute(
            select(TraderDnaProfile).where(TraderDnaProfile.user_id == current_user.id)
        )
    ).scalar_one_or_none()

    return api_success(
        data={
            "source_scope": source_scope,
            "live_trades_count": live_trades_count,
            "history_trades_count": history_trades_count,
            "total_trades": len(all_trades) if source_scope in {"WEIGHTED", "ALL_UNWEIGHTED"} else (total_closed + len(open_trades) + len(pending_trades)),
            "open_trades": len(open_trades),
            "pending_trades": len(pending_trades),
            "closed_trades": total_closed,
            "win_count": len(wins),
            "loss_count": len(losses),
            "breakeven_count": len(breakevens),
            "win_rate_pct": win_rate_pct,
            "total_net_pnl": total_net_pnl,
            "profit_factor": profit_factor,
            "avg_rr_realized": avg_rr_realized,
            "expectancy_r": expectancy_r,
            "avg_discipline_score": avg_discipline_score,
            "accounts_count": len(accounts),
            "connected_accounts_count": connected_accounts,
            "is_ea_connected": connected_accounts > 0,
            "last_heartbeat_at": max((ensure_utc(a.last_heartbeat_at) for a in accounts if a.last_heartbeat_at), default=None),
            "total_balance": round(total_balance, 2),
            "total_equity": round(total_equity, 2),
            "hud": {
                "daily_hp_remaining_pct": float(gamif.daily_hp_remaining_pct) if gamif else 100.0,
                "tilt_meter_score": gamif.tilt_meter_score if gamif else 0,
                "total_xp": gamif.total_xp if gamif else 0,
                "level_rank": gamif.level_rank if gamif else "Rookie",
                "current_discipline_streak": gamif.current_discipline_streak if gamif else 0,
                "calibration_stage": dna.calibration_stage if dna else 0,
                "calibration_progress_pct": float(dna.calibration_progress_pct) if dna else 0.0,
                "is_hard_locked": any_hard_locked,
                "hard_lock_until": hard_lock_until.isoformat() if hard_lock_until else None,
            },
        }
    )
