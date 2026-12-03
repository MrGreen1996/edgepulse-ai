from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db
from app.core.responses import api_success
from app.models.trading import PendingNearMiss, PostExitAnalysis, Trade, TradeJournalEntry, TradingAccount
from app.models.user import User
from app.schemas.stage2 import WhatIfSimulateRequest
from app.services.economic_calendar import compute_news_vs_normal_stats
from app.services.quant_engine import (
    clean_float,
    compute_backtest_stats,
    compute_mfe_mae_analytics,
    compute_regime_breakdown,
    ensure_utc,
    to_float,
)
from app.services.what_if_engine import simulate_what_if

router = APIRouter(prefix="/quant", tags=["Quant Engine & What-If"])


async def _load_filtered_trades(
    db: AsyncSession,
    user_id: UUID,
    account_id: UUID | None = None,
    symbol: str | None = None,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    setup_id: UUID | None = None,
    session_name: str | None = None,
    regime: str | None = None,
    is_news_trade: bool | None = None,
    include_candles: bool = False,
) -> tuple[list[Trade], float]:
    options = [selectinload(Trade.journal_entry)]
    if include_candles:
        options.append(selectinload(Trade.candles))

    stmt = select(Trade).options(*options).where(Trade.user_id == user_id)
    if account_id is not None:
        stmt = stmt.where(Trade.account_id == account_id)
    if symbol and symbol.strip() and symbol.upper() != "ALL":
        stmt = stmt.where(Trade.symbol == symbol.strip().upper())
    if session_name and session_name.strip() and session_name.upper() != "ALL":
        stmt = stmt.where(Trade.session == session_name.strip().upper())

    from_utc = ensure_utc(from_date)
    to_utc = ensure_utc(to_date)
    if from_utc is not None:
        stmt = stmt.where(Trade.close_time >= from_utc)
    if to_utc is not None:
        stmt = stmt.where(Trade.close_time <= to_utc)

    rows = list((await db.execute(stmt)).scalars().all())

    filtered: list[Trade] = []
    for t in rows:
        if setup_id is not None:
            if not t.journal_entry or t.journal_entry.setup_id != setup_id:
                continue
        if regime and regime.strip() and regime.upper() != "ALL":
            mr = t.market_regime if isinstance(t.market_regime, dict) else {}
            if str(mr.get("regime", "UNKNOWN")).upper() != regime.strip().upper():
                continue
        if is_news_trade is not None:
            prox = t.news_proximity if isinstance(t.news_proximity, dict) else {}
            if bool(prox.get("is_news_trade")) != is_news_trade:
                continue
        filtered.append(t)

    acc_stmt = select(TradingAccount).where(TradingAccount.user_id == user_id)
    if account_id is not None:
        acc_stmt = acc_stmt.where(TradingAccount.id == account_id)
    accounts = (await db.execute(acc_stmt)).scalars().all()
    starting_balance = sum(
        (to_float(a.initial_balance) or to_float(a.current_balance) or 0.0)
        for a in accounts
    )
    if starting_balance <= 0:
        starting_balance = 10000.0

    return filtered, starting_balance


@router.get("/overview")
async def get_quant_overview(
    account_id: UUID | None = Query(default=None),
    symbol: str | None = Query(default=None),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    setup_id: UUID | None = Query(default=None),
    session: str | None = Query(default=None),
    regime: str | None = Query(default=None),
    is_news_trade: bool | None = Query(default=None),
    source_scope: Literal["WEIGHTED", "LIVE_ONLY", "HISTORY_ONLY", "ALL_UNWEIGHTED"] = Query(default="WEIGHTED"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    trades, starting_balance = await _load_filtered_trades(
        db=db,
        user_id=current_user.id,
        account_id=account_id,
        symbol=symbol,
        from_date=from_date,
        to_date=to_date,
        setup_id=setup_id,
        session_name=session,
        regime=regime,
        is_news_trade=is_news_trade,
    )
    backtest = compute_backtest_stats(
        trades,
        starting_balance=starting_balance,
        source_scope=source_scope,
    )
    regime_breakdown = compute_regime_breakdown(trades, source_scope=source_scope)
    news_vs_normal = compute_news_vs_normal_stats(trades, source_scope=source_scope)
    symbols_available = sorted({t.symbol for t in trades if t.symbol})

    return api_success(
        {
            "source_scope": source_scope,
            "starting_balance": clean_float(starting_balance, 2),
            "symbols_available": symbols_available,
            "backtest": backtest,
            "regime_breakdown": regime_breakdown,
            "news_vs_normal": news_vs_normal,
        }
    )


@router.get("/mfe-mae")
async def get_mfe_mae_lab(
    account_id: UUID | None = Query(default=None),
    symbol: str | None = Query(default=None),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    setup_id: UUID | None = Query(default=None),
    session: str | None = Query(default=None),
    regime: str | None = Query(default=None),
    is_news_trade: bool | None = Query(default=None),
    source_scope: Literal["WEIGHTED", "LIVE_ONLY", "HISTORY_ONLY", "ALL_UNWEIGHTED"] = Query(default="WEIGHTED"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    trades, _ = await _load_filtered_trades(
        db=db,
        user_id=current_user.id,
        account_id=account_id,
        symbol=symbol,
        from_date=from_date,
        to_date=to_date,
        setup_id=setup_id,
        session_name=session,
        regime=regime,
        is_news_trade=is_news_trade,
    )
    return api_success(compute_mfe_mae_analytics(trades, source_scope=source_scope))


@router.get("/post-exit-and-near-miss")
async def get_post_exit_and_near_miss(
    account_id: UUID | None = Query(default=None),
    symbol: str | None = Query(default=None),
    source_scope: Literal["WEIGHTED", "LIVE_ONLY", "HISTORY_ONLY", "ALL_UNWEIGHTED"] = Query(default="WEIGHTED"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pe_stmt = (
        select(PostExitAnalysis, Trade)
        .join(Trade, PostExitAnalysis.trade_id == Trade.id)
        .where(Trade.user_id == current_user.id)
        .order_by(PostExitAnalysis.evaluated_at.desc())
    )
    if account_id is not None:
        pe_stmt = pe_stmt.where(Trade.account_id == account_id)
    if symbol and symbol.strip() and symbol.upper() != "ALL":
        pe_stmt = pe_stmt.where(Trade.symbol == symbol.strip().upper())
    if source_scope == "LIVE_ONLY":
        pe_stmt = pe_stmt.where(Trade.is_imported_history.is_(False))
    elif source_scope == "HISTORY_ONLY":
        pe_stmt = pe_stmt.where(Trade.is_imported_history.is_(True))
    pe_rows = (await db.execute(pe_stmt)).all()

    nm_stmt = (
        select(PendingNearMiss, Trade)
        .join(Trade, PendingNearMiss.trade_id == Trade.id)
        .where(Trade.user_id == current_user.id)
        .order_by(PendingNearMiss.evaluated_at.desc())
    )
    if account_id is not None:
        nm_stmt = nm_stmt.where(Trade.account_id == account_id)
    if symbol and symbol.strip() and symbol.upper() != "ALL":
        nm_stmt = nm_stmt.where(Trade.symbol == symbol.strip().upper())
    nm_rows = (await db.execute(nm_stmt)).all()

    pe_items: list[dict[str, Any]] = []
    stop_hunts = 0
    left_values: list[float] = []
    for pe, tr in pe_rows:
        if pe.hit_tp_after_sl:
            stop_hunts += 1
        lot = to_float(pe.left_on_table_r)
        if lot is not None:
            left_values.append(lot)
        pe_items.append(
            {
                "id": str(pe.id),
                "trade_id": str(tr.id),
                "broker_ticket": tr.broker_ticket,
                "symbol": tr.symbol,
                "direction": tr.direction,
                "window_type": pe.window_type,
                "bars_evaluated": pe.bars_evaluated,
                "hit_tp_after_sl": pe.hit_tp_after_sl,
                "max_favorable_after_exit_r": to_float(pe.max_favorable_after_exit_r),
                "left_on_table_r": lot,
                "stop_hunt_distance_atr": to_float(pe.stop_hunt_distance_atr),
                "ai_micro_report": pe.ai_micro_report,
                "evaluated_at": ensure_utc(pe.evaluated_at).isoformat() if pe.evaluated_at else None,
            }
        )

    nm_items: list[dict[str, Any]] = []
    would_have_won = 0
    for nm, tr in nm_rows:
        if nm.would_have_hit_tp:
            would_have_won += 1
        nm_items.append(
            {
                "id": str(nm.id),
                "trade_id": str(tr.id),
                "broker_ticket": tr.broker_ticket,
                "symbol": nm.symbol,
                "direction": nm.direction,
                "requested_entry": float(nm.requested_entry),
                "closest_market_price": to_float(nm.closest_market_price),
                "distance_points": to_float(nm.distance_points),
                "distance_to_atr_ratio": to_float(nm.distance_to_atr_ratio),
                "spread_at_closest": to_float(nm.spread_at_closest),
                "would_have_hit_tp": nm.would_have_hit_tp,
                "hypothetical_rr": to_float(nm.hypothetical_rr),
                "tag": nm.tag,
                "evaluated_at": ensure_utc(nm.evaluated_at).isoformat() if nm.evaluated_at else None,
            }
        )

    total_pe = len(pe_items)
    return api_success(
        {
            "stop_hunt_summary": {
                "total_analyzed": total_pe,
                "stop_hunts_detected": stop_hunts,
                "stop_hunt_rate_pct": clean_float((stop_hunts / total_pe * 100.0) if total_pe > 0 else 0.0, 2),
                "avg_left_on_table_r": clean_float(sum(left_values) / len(left_values), 4) if left_values else 0.0,
                "total_left_on_table_r": clean_float(sum(left_values), 4) if left_values else 0.0,
                "items": pe_items,
            },
            "near_miss_summary": {
                "total_near_misses": len(nm_items),
                "would_have_won_count": would_have_won,
                "items": nm_items,
            },
        }
    )


@router.post("/what-if")
async def run_what_if_simulation(
    body: WhatIfSimulateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    trades, default_balance = await _load_filtered_trades(
        db=db,
        user_id=current_user.id,
        account_id=body.account_id,
        symbol=body.symbol,
        from_date=body.from_date,
        to_date=body.to_date,
        include_candles=True,
    )
    balance = body.starting_balance or default_balance
    result = simulate_what_if(
        trades_data=trades,
        config=body.model_dump(),
        starting_balance=balance,
    )
    return api_success(result)
