from __future__ import annotations

import uuid
import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_ea_account, get_db, get_redis
from app.core.redis import RedisManager
from app.core.responses import AppError, api_success
from app.models.ai_gamification import GamificationProfile, TraderDnaProfile
from app.models.analytics import Playbook
from app.models.ea import EaCommandQueue
from app.models.trading import (
    PendingNearMiss,
    PostExitAnalysis,
    Trade,
    TradeIntervention,
    TradeJournalEntry,
    TradeMedia,
    TradingAccount,
)
from app.schemas.ea import (
    EaCommandAckRequest,
    EaHeartbeatRequest,
    EaHistoryImportRequest,
    EaPendingEventRequest,
    EaPostExitBarsRequest,
    EaTradeClosedRequest,
    EaTradeModifiedRequest,
    EaTradeOpenedRequest,
)
from app.services.cold_start import refresh_dna_calibration_stage, should_suppress_repetitive_prompts
from app.services.economic_calendar import evaluate_trade_news_proximity
from app.services.gamification import evaluate_and_apply_trade_gamification
from app.services.notification_hub import NotificationDispatcher
from app.services.quant_engine import (
    analyze_pre_entry_candles,
    evaluate_pending_near_miss,
    evaluate_post_exit_bars,
)
from app.services.risk_prop_guardian import evaluate_account_risk_and_tilt
from app.services.storage import SupabaseStorageClient, storage_client
from app.services.trade_ingest import (
    bulk_insert_candles,
    classify_intervention,
    compute_close_metrics,
    compute_r_at_price,
    detect_session,
    ensure_utc,
    get_pip_size,
)

TIMEFRAME_SECONDS_MAP: dict[str, int] = {
    "M1": 60,
    "M5": 300,
    "M15": 900,
    "M30": 1800,
    "H1": 3600,
    "H4": 14400,
    "D1": 86400,
    "W1": 604800,
}


def _tf_to_seconds(tf: str | None) -> int:
    if not tf:
        return 900
    return TIMEFRAME_SECONDS_MAP.get(tf.strip().upper(), 900)

router = APIRouter(prefix="/ea", tags=["MetaTrader EA"])
logger = logging.getLogger(__name__)


def get_storage() -> SupabaseStorageClient:
    return storage_client


@router.post("/heartbeat")
async def ea_heartbeat(
    body: EaHeartbeatRequest,
    account: TradingAccount = Depends(get_current_ea_account),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    now = datetime.now(timezone.utc)
    account.current_balance = body.balance
    account.current_equity = body.equity
    account.last_heartbeat_at = now
    if account.initial_balance == 0 and body.balance > 0:
        account.initial_balance = body.balance
    if body.broker_name:
        account.broker_name = body.broker_name
    if body.server_name:
        account.server_name = body.server_name
    if body.account_number and (account.account_number == "PENDING" or body.account_number != account.account_number):
        account.account_number = body.account_number
    if body.platform:
        account.platform = body.platform
    if body.currency:
        account.currency = body.currency.upper()

    await db.flush()
    await evaluate_account_risk_and_tilt(
        db=db,
        account_id=account.id,
        floating_pnl=float(body.floating_pnl) if body.floating_pnl is not None else None,
        redis_mgr=redis_mgr,
        emit_alerts=True,
    )

    cmd_stmt = (
        select(EaCommandQueue)
        .where(
            EaCommandQueue.account_id == account.id,
            EaCommandQueue.status == "PENDING",
        )
        .order_by(EaCommandQueue.created_at.asc())
    )
    commands = (await db.execute(cmd_stmt)).scalars().all()
    cmd_payloads = []
    for cmd in commands:
        cmd.status = "DELIVERED"
        cmd_payloads.append(
            {
                "id": str(cmd.id),
                "command_type": cmd.command_type,
                "payload": cmd.payload or {},
                "created_at": cmd.created_at.isoformat(),
            }
        )

    gamif = (
        await db.execute(
            select(GamificationProfile).where(GamificationProfile.user_id == account.user_id)
        )
    ).scalar_one_or_none()
    playbooks = (
        await db.execute(
            select(Playbook.id, Playbook.name).where(
                Playbook.user_id == account.user_id,
                Playbook.is_active.is_(True),
            )
        )
    ).all()

    await db.commit()

    heartbeat_payload = {
        "account_id": str(account.id),
        "last_heartbeat_at": now.isoformat(),
        "is_ea_connected": True,
        "current_balance": str(account.current_balance),
        "current_equity": str(account.current_equity),
        "is_hard_locked": account.is_hard_locked,
    }
    # A TTL bounds quiet-account traffic; meaningful transitions publish immediately.
    heartbeat_key = f"ea:heartbeat:{account.id}"
    signature = json.dumps([str(account.current_balance), account.is_hard_locked])
    try:
        previous = await redis_mgr.client.get(heartbeat_key)
        last_publish = await redis_mgr.client.get(f"{heartbeat_key}:published")
        if previous != signature or last_publish is None:
            await redis_mgr.publish_user_event(str(account.user_id), "ea.heartbeat", heartbeat_payload)
            await redis_mgr.client.set(heartbeat_key, signature, ex=60)
            await redis_mgr.client.set(f"{heartbeat_key}:published", "1", ex=15)
    except Exception as exc:
        logger.warning("Heartbeat stream temporarily unavailable for %s: %s", account.id, exc)

    return api_success(
        data={
            "account_id": str(account.id),
            "commands": cmd_payloads,
            "daily_hp_remaining_pct": float(gamif.daily_hp_remaining_pct) if gamif else 100.0,
            "tilt_meter_score": gamif.tilt_meter_score if gamif else 0,
            "is_hard_locked": account.is_hard_locked,
            "hard_lock_until": account.hard_lock_until.isoformat() if account.hard_lock_until else None,
            "active_setups": [{"id": str(pb.id), "name": pb.name} for pb in playbooks],
        }
    )


@router.post("/events/pending", status_code=status.HTTP_202_ACCEPTED)
async def ea_event_pending(
    body: EaPendingEventRequest,
    account: TradingAccount = Depends(get_current_ea_account),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    status_map = {
        "PENDING_PLACED": "PENDING",
        "PENDING_MODIFIED": "PENDING",
        "PENDING_CANCELLED": "CANCELLED",
        "PENDING_EXPIRED": "EXPIRED",
    }
    target_status = status_map[body.event_action]
    evt_time = ensure_utc(body.event_time)

    stmt = select(Trade).where(
        Trade.account_id == account.id,
        Trade.broker_ticket == body.broker_ticket,
    )
    trade = (await db.execute(stmt)).scalar_one_or_none()

    if trade is None:
        trade = Trade(
            user_id=account.user_id,
            account_id=account.id,
            broker_ticket=body.broker_ticket,
            symbol=body.symbol.upper(),
            direction=body.direction,
            order_type=body.order_type,
            status=target_status,
            entry_tf=body.entry_tf,
            session=detect_session(evt_time),
            volume_lots=body.volume_lots,
            planned_entry_price=body.entry_price,
            initial_sl=body.sl,
            final_sl=body.sl,
            initial_tp=body.tp,
            final_tp=body.tp,
            spread_at_entry=body.spread_at_event,
            atr_entry=body.atr_entry,
        )
        db.add(trade)
        await db.flush()
    else:
        trade.status = target_status
        trade.planned_entry_price = body.entry_price
        trade.final_sl = body.sl
        trade.final_tp = body.tp
        trade.volume_lots = body.volume_lots
        if body.atr_entry is not None:
            trade.atr_entry = body.atr_entry

    if target_status in ("CANCELLED", "EXPIRED") and body.closest_market_price is not None:
        pip_size = get_pip_size(trade.symbol)
        nm = evaluate_pending_near_miss(
            direction=trade.direction,
            requested_entry=body.entry_price,
            planned_sl=trade.initial_sl,
            planned_tp=trade.initial_tp,
            closest_market_price=body.closest_market_price,
            spread_at_closest=body.spread_at_event,
            atr_at_event=body.atr_entry,
            pip_size=pip_size,
        )
        dist_pts = (
            Decimal(str(nm["distance_points"])) if nm["distance_points"] is not None else None
        )
        dist_atr = (
            Decimal(str(nm["distance_to_atr_ratio"]))
            if nm["distance_to_atr_ratio"] is not None
            else None
        )
        hyp_rr = (
            Decimal(str(nm["hypothetical_rr"])) if nm["hypothetical_rr"] is not None else None
        )
        near_miss = (
            await db.execute(
                select(PendingNearMiss).where(PendingNearMiss.trade_id == trade.id)
            )
        ).scalar_one_or_none()
        if near_miss is None:
            near_miss = PendingNearMiss(
                trade_id=trade.id,
                symbol=trade.symbol,
                direction=trade.direction,
                requested_entry=body.entry_price,
                closest_market_price=body.closest_market_price,
                distance_points=dist_pts,
                distance_to_atr_ratio=dist_atr,
                spread_at_closest=body.spread_at_event,
                would_have_hit_tp=nm["would_have_hit_tp"],
                hypothetical_rr=hyp_rr,
                tag=nm["tag"],
                evaluated_at=evt_time,
            )
            db.add(near_miss)
        else:
            near_miss.closest_market_price = body.closest_market_price
            near_miss.distance_points = dist_pts
            near_miss.distance_to_atr_ratio = dist_atr
            near_miss.spread_at_closest = body.spread_at_event
            near_miss.would_have_hit_tp = nm["would_have_hit_tp"]
            near_miss.hypothetical_rr = hyp_rr
            near_miss.tag = nm["tag"]
            near_miss.evaluated_at = evt_time

    await db.commit()
    await redis_mgr.publish_user_event(
        str(account.user_id),
        "pending.updated",
        {
            "trade_id": str(trade.id),
            "broker_ticket": trade.broker_ticket,
            "symbol": trade.symbol,
            "action": body.event_action,
            "status": trade.status,
        },
    )
    return api_success(
        data={"trade_id": str(trade.id), "status": trade.status},
        status_code=status.HTTP_202_ACCEPTED,
    )


@router.post("/events/trade-opened", status_code=status.HTTP_202_ACCEPTED)
async def ea_event_trade_opened(
    body: EaTradeOpenedRequest,
    account: TradingAccount = Depends(get_current_ea_account),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    open_dt = ensure_utc(body.open_time)
    rr_planned: Decimal | None = None
    stop_to_atr: Decimal | None = None
    if body.initial_sl and body.initial_sl != 0 and body.actual_entry_price != body.initial_sl:
        risk_dist = abs(body.actual_entry_price - body.initial_sl)
        if body.initial_tp and body.initial_tp != 0:
            rr_planned = (abs(body.initial_tp - body.actual_entry_price) / risk_dist).quantize(
                Decimal("0.0001")
            )
        if body.atr_entry and body.atr_entry > 0:
            stop_to_atr = (risk_dist / body.atr_entry).quantize(Decimal("0.0001"))

    prev_stmt = (
        select(Trade.net_pnl)
        .where(
            Trade.account_id == account.id,
            Trade.status == "CLOSED",
            Trade.broker_ticket != body.broker_ticket,
        )
        .order_by(Trade.close_time.desc().nulls_last(), Trade.created_at.desc())
        .limit(1)
    )
    prev_pnl = (await db.execute(prev_stmt)).scalar_one_or_none()
    prev_trade_outcome: str | None = None
    if prev_pnl is not None:
        if prev_pnl > 0:
            prev_trade_outcome = "WIN"
        elif prev_pnl < 0:
            prev_trade_outcome = "LOSS"
        else:
            prev_trade_outcome = "BE"

    stmt = select(Trade).where(
        Trade.account_id == account.id,
        Trade.broker_ticket == body.broker_ticket,
    )
    trade = (await db.execute(stmt)).scalar_one_or_none()
    if trade is None:
        trade = Trade(
            user_id=account.user_id,
            account_id=account.id,
            broker_ticket=body.broker_ticket,
            symbol=body.symbol.upper(),
            direction=body.direction,
            order_type=body.order_type,
            status="OPEN",
            entry_tf=body.entry_tf,
            analysis_tf=body.analysis_tf,
            open_time=open_dt,
            session=detect_session(open_dt),
            volume_lots=body.volume_lots,
            planned_entry_price=body.planned_entry_price or body.actual_entry_price,
            actual_entry_price=body.actual_entry_price,
            initial_sl=body.initial_sl,
            final_sl=body.initial_sl,
            initial_tp=body.initial_tp,
            final_tp=body.initial_tp,
            slippage_points=body.slippage_points,
            spread_at_entry=body.spread_at_entry,
            atr_entry=body.atr_entry,
            risk_amount_usd=body.risk_amount_usd,
            risk_percent=body.risk_percent,
            rr_planned=rr_planned,
            stop_to_atr_ratio=stop_to_atr,
            prev_trade_outcome=prev_trade_outcome,
        )
        db.add(trade)
        await db.flush()
    else:
        trade.status = "OPEN"
        trade.order_type = body.order_type
        trade.entry_tf = body.entry_tf or trade.entry_tf
        trade.analysis_tf = body.analysis_tf or trade.analysis_tf
        trade.open_time = open_dt
        trade.session = detect_session(open_dt)
        trade.volume_lots = body.volume_lots
        trade.planned_entry_price = body.planned_entry_price or trade.planned_entry_price or body.actual_entry_price
        trade.actual_entry_price = body.actual_entry_price
        trade.initial_sl = body.initial_sl if body.initial_sl is not None else trade.initial_sl
        trade.final_sl = body.initial_sl if body.initial_sl is not None else trade.final_sl
        trade.initial_tp = body.initial_tp if body.initial_tp is not None else trade.initial_tp
        trade.final_tp = body.initial_tp if body.initial_tp is not None else trade.final_tp
        trade.slippage_points = body.slippage_points
        trade.spread_at_entry = body.spread_at_entry
        trade.atr_entry = body.atr_entry
        trade.risk_amount_usd = body.risk_amount_usd
        trade.risk_percent = body.risk_percent
        trade.rr_planned = rr_planned or trade.rr_planned
        trade.stop_to_atr_ratio = stop_to_atr
        trade.prev_trade_outcome = prev_trade_outcome

    journal = (
        await db.execute(select(TradeJournalEntry).where(TradeJournalEntry.trade_id == trade.id))
    ).scalar_one_or_none()
    if journal is None:
        db.add(TradeJournalEntry(trade_id=trade.id))

    candles_inserted = await bulk_insert_candles(
        db=db,
        trade_id=trade.id,
        bar_phase="PRE_ENTRY",
        bars=body.pre_entry_candles,
    )

    if body.pre_entry_candles:
        pre_quant = analyze_pre_entry_candles(
            candles=body.pre_entry_candles,
            entry_price=body.actual_entry_price,
            initial_sl=trade.initial_sl,
            open_time=open_dt,
        )
        if trade.atr_entry is None and pre_quant["atr_entry"] is not None:
            trade.atr_entry = Decimal(str(pre_quant["atr_entry"]))
        if pre_quant["atr_avg"] is not None:
            trade.atr_avg = Decimal(str(pre_quant["atr_avg"]))
        if pre_quant["volatility_percentile"] is not None:
            trade.volatility_percentile = Decimal(str(pre_quant["volatility_percentile"]))
        if trade.stop_to_atr_ratio is None and pre_quant["stop_to_atr_ratio"] is not None:
            trade.stop_to_atr_ratio = Decimal(str(pre_quant["stop_to_atr_ratio"]))
        trade.market_regime = pre_quant["market_regime"]

    trade.news_proximity = await evaluate_trade_news_proximity(
        db=db,
        symbol=trade.symbol,
        open_time=open_dt,
    )

    risk_state = await evaluate_account_risk_and_tilt(
        db=db,
        account_id=account.id,
        redis_mgr=redis_mgr,
        emit_alerts=True,
    )
    dna_row = (
        await db.execute(select(TraderDnaProfile).where(TraderDnaProfile.user_id == account.user_id))
    ).scalar_one_or_none()
    suppress_qna = should_suppress_repetitive_prompts(
        dna=dna_row,
        discipline_score=None,
        tilt_score=int(risk_state.get("tilt_meter_score") or 0),
        has_bad_intervention=False,
    )

    await db.commit()

    await redis_mgr.enqueue_job("process_trade_opened", str(trade.id))
    dispatcher = NotificationDispatcher(redis_mgr)
    await dispatcher.dispatch_trade_event(
        db=db,
        user_id=account.user_id,
        event_type="trade.opened",
        payload={
            "trade_id": str(trade.id),
            "account_id": str(account.id),
            "broker_ticket": trade.broker_ticket,
            "symbol": trade.symbol,
            "direction": trade.direction,
            "volume_lots": float(trade.volume_lots),
            "actual_entry_price": float(trade.actual_entry_price) if trade.actual_entry_price else None,
            "initial_sl": float(trade.initial_sl) if trade.initial_sl else None,
            "initial_tp": float(trade.initial_tp) if trade.initial_tp else None,
            "rr_planned": float(trade.rr_planned) if trade.rr_planned else None,
            "session": trade.session,
            "suppress_repetitive_qna": suppress_qna,
        },
    )

    return api_success(
        data={
            "trade_id": str(trade.id),
            "status": trade.status,
            "candles_received": candles_inserted,
        },
        status_code=status.HTTP_202_ACCEPTED,
    )


@router.post("/events/trade-modified", status_code=status.HTTP_202_ACCEPTED)
async def ea_event_trade_modified(
    body: EaTradeModifiedRequest,
    account: TradingAccount = Depends(get_current_ea_account),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    stmt = select(Trade).where(
        Trade.account_id == account.id,
        Trade.broker_ticket == body.broker_ticket,
    )
    trade = (await db.execute(stmt)).scalar_one_or_none()
    if trade is None:
        raise AppError(
            code="TRADE_NOT_FOUND",
            message=f"Trade ticket {body.broker_ticket} not found for this account",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    old_sl = body.old_sl if "old_sl" in body.model_fields_set else (trade.final_sl if trade.final_sl is not None else trade.initial_sl)
    old_tp = body.old_tp if "old_tp" in body.model_fields_set else (trade.final_tp if trade.final_tp is not None else trade.initial_tp)
    new_sl = body.new_sl if "new_sl" in body.model_fields_set else old_sl
    new_tp = body.new_tp if "new_tp" in body.model_fields_set else old_tp

    intervention_type = classify_intervention(
        direction=trade.direction,
        actual_entry=trade.actual_entry_price,
        old_sl=old_sl,
        new_sl=new_sl,
        old_tp=old_tp,
        new_tp=new_tp,
        closed_volume=body.closed_volume,
        hint=body.intervention_hint,
    )
    r_at_event = compute_r_at_price(
        direction=trade.direction,
        entry_price=trade.actual_entry_price,
        initial_sl=trade.initial_sl,
        current_price=body.price_at_event,
    )

    intervention = TradeIntervention(
        trade_id=trade.id,
        event_time=ensure_utc(body.event_time),
        intervention_type=intervention_type,
        old_sl=old_sl,
        new_sl=new_sl,
        old_tp=old_tp,
        new_tp=new_tp,
        closed_volume=body.closed_volume,
        price_at_event=body.price_at_event,
        r_at_event=r_at_event,
        ai_alert_sent=False,
    )
    db.add(intervention)
    trade.final_sl = new_sl
    trade.final_tp = new_tp
    trade.updated_at = datetime.now(timezone.utc)
    await db.flush()
    await evaluate_account_risk_and_tilt(
        db=db,
        account_id=account.id,
        redis_mgr=redis_mgr,
        emit_alerts=True,
    )
    await db.commit()

    dispatcher = NotificationDispatcher(redis_mgr)
    await dispatcher.dispatch_trade_event(
        db=db,
        user_id=account.user_id,
        event_type="trade.modified",
        payload={
            "trade_id": str(trade.id),
            "intervention_id": str(intervention.id),
            "intervention_type": intervention_type,
            "symbol": trade.symbol,
            "direction": trade.direction,
            "old_sl": float(old_sl) if old_sl is not None else None,
            "new_sl": float(new_sl) if new_sl is not None else None,
            "old_tp": float(old_tp) if old_tp is not None else None,
            "new_tp": float(new_tp) if new_tp is not None else None,
            "closed_volume": float(body.closed_volume) if body.closed_volume is not None else None,
            "r_at_event": float(r_at_event) if r_at_event is not None else None,
        },
    )

    return api_success(
        data={
            "trade_id": str(trade.id),
            "intervention_id": str(intervention.id),
            "intervention_type": intervention_type,
        },
        status_code=status.HTTP_202_ACCEPTED,
    )


@router.post("/events/trade-closed", status_code=status.HTTP_202_ACCEPTED)
async def ea_event_trade_closed(
    body: EaTradeClosedRequest,
    account: TradingAccount = Depends(get_current_ea_account),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    close_dt = ensure_utc(body.close_time)
    stmt = select(Trade).where(
        Trade.account_id == account.id,
        Trade.broker_ticket == body.broker_ticket,
    )
    trade = (await db.execute(stmt)).scalar_one_or_none()
    if trade is None:
        raise AppError(
            code="TRADE_NOT_FOUND",
            message=f"Trade ticket {body.broker_ticket} not found for this account",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    trade.status = "CLOSED"
    trade.close_time = close_dt
    trade.exit_price = body.exit_price
    trade.gross_pnl = body.gross_pnl
    trade.net_pnl = body.net_pnl
    trade.commission = body.commission
    trade.swap = body.swap
    trade.atr_exit = body.atr_exit
    if body.final_sl is not None:
        trade.final_sl = body.final_sl
    if body.final_tp is not None:
        trade.final_tp = body.final_tp

    if trade.open_time is not None:
        trade.holding_seconds = max(0, int((close_dt - ensure_utc(trade.open_time)).total_seconds()))

    metrics = compute_close_metrics(
        trade=trade,
        exit_price=body.exit_price,
        net_pnl=body.net_pnl,
        mfe_pips=body.mfe_pips,
        mae_pips=body.mae_pips,
        mfe_price_distance=body.mfe_price_distance,
        mae_price_distance=body.mae_price_distance,
        account_balance=account.current_balance,
    )
    for field_name, val in metrics.items():
        if val is not None:
            setattr(trade, field_name, val)

    trade.updated_at = datetime.now(timezone.utc)
    if body.close_reason:
        regime_meta = dict(trade.market_regime or {})
        regime_meta["close_reason"] = body.close_reason
        trade.market_regime = regime_meta

    trade.news_proximity = await evaluate_trade_news_proximity(
        db=db,
        symbol=trade.symbol,
        open_time=ensure_utc(trade.open_time) if trade.open_time else None,
        close_time=close_dt,
    )

    candles_inserted = await bulk_insert_candles(
        db=db,
        trade_id=trade.id,
        bar_phase="IN_TRADE",
        bars=body.in_trade_candles,
    )
    await db.flush()
    await evaluate_and_apply_trade_gamification(db, trade.id)
    await refresh_dna_calibration_stage(db, account.user_id)
    await evaluate_account_risk_and_tilt(
        db=db,
        account_id=account.id,
        redis_mgr=redis_mgr,
        emit_alerts=True,
    )
    await db.commit()

    await redis_mgr.enqueue_job("process_trade_closed", str(trade.id))
    adaptive_delay_sec = min(25 * _tf_to_seconds(trade.entry_tf), 72 * 3600)
    await redis_mgr.enqueue_job(
        "request_post_exit_bars",
        str(trade.id),
        "FIXED_30M",
        _defer_by=timedelta(seconds=1800),
    )
    await redis_mgr.enqueue_job(
        "request_post_exit_bars",
        str(trade.id),
        "ADAPTIVE_BARS",
        _defer_by=timedelta(seconds=adaptive_delay_sec),
    )
    dispatcher = NotificationDispatcher(redis_mgr)
    await dispatcher.dispatch_trade_event(
        db=db,
        user_id=account.user_id,
        event_type="trade.closed",
        payload={
            "trade_id": str(trade.id),
            "broker_ticket": trade.broker_ticket,
            "symbol": trade.symbol,
            "direction": trade.direction,
            "net_pnl": float(trade.net_pnl) if trade.net_pnl is not None else 0.0,
            "rr_realized": float(trade.rr_realized) if trade.rr_realized is not None else None,
            "rr_planned": float(trade.rr_planned) if trade.rr_planned is not None else None,
            "rr_max_potential": float(trade.rr_max_potential) if trade.rr_max_potential is not None else None,
            "mfe_pips": float(trade.mfe_pips) if trade.mfe_pips is not None else None,
            "mae_pips": float(trade.mae_pips) if trade.mae_pips is not None else None,
        },
    )

    return api_success(
        data={
            "trade_id": str(trade.id),
            "status": trade.status,
            "rr_realized": float(trade.rr_realized) if trade.rr_realized is not None else None,
            "rr_max_potential": float(trade.rr_max_potential) if trade.rr_max_potential is not None else None,
            "candles_received": candles_inserted,
        },
        status_code=status.HTTP_202_ACCEPTED,
    )


@router.post("/media/upload", status_code=status.HTTP_202_ACCEPTED)
async def ea_media_upload(
    file: Annotated[UploadFile, File(...)],
    broker_ticket: Annotated[int, Form(...)],
    media_type: Annotated[str, Form(...)],
    timeframe: Annotated[str | None, Form()] = None,
    captured_at: Annotated[str | None, Form()] = None,
    account: TradingAccount = Depends(get_current_ea_account),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
    storage: SupabaseStorageClient = Depends(get_storage),
):
    stmt = select(Trade).where(
        Trade.account_id == account.id,
        Trade.broker_ticket == broker_ticket,
    )
    trade = (await db.execute(stmt)).scalar_one_or_none()
    if trade is None:
        raise AppError(
            code="TRADE_NOT_FOUND",
            message=f"Trade ticket {broker_ticket} not found for media upload",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    ts = datetime.now(timezone.utc)
    if captured_at:
        try:
            ts = ensure_utc(datetime.fromisoformat(captured_at.replace("Z", "+00:00")))
        except ValueError:
            pass

    content = await file.read()
    if not content:
        raise AppError(
            code="EMPTY_MEDIA",
            message="Uploaded media file is empty",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    safe_media_type = media_type.strip().upper()[:32]
    storage_path = f"{account.user_id}/{trade.id}/{safe_media_type}_{int(ts.timestamp())}.png"
    await storage.upload_bytes(
        object_path=storage_path,
        data=content,
        content_type=file.content_type or "image/png",
    )

    media = TradeMedia(
        trade_id=trade.id,
        media_type=safe_media_type,
        timeframe=timeframe,
        storage_path=storage_path,
        captured_at=ts,
    )
    db.add(media)
    await db.commit()
    await db.refresh(media)

    await redis_mgr.enqueue_job("index_trade_media", str(media.id))
    await redis_mgr.publish_user_event(
        str(account.user_id),
        "trade.media_added",
        {
            "trade_id": str(trade.id),
            "media_id": str(media.id),
            "media_type": media.media_type,
            "timeframe": media.timeframe,
        },
    )

    return api_success(
        data={
            "media_id": str(media.id),
            "trade_id": str(trade.id),
            "storage_path": media.storage_path,
        },
        status_code=status.HTTP_202_ACCEPTED,
    )


async def _upsert_post_exit_analysis(
    db: AsyncSession,
    trade: Trade,
    window_type: str,
    bars_to_save: list[Any],
    close_dt: datetime | None,
) -> dict[str, Any]:
    close_reason_hint = (
        str((trade.market_regime or {}).get("close_reason", ""))
        if isinstance(trade.market_regime, dict)
        else ""
    )
    evaluation = evaluate_post_exit_bars(
        direction=trade.direction,
        status=trade.status,
        actual_entry_price=trade.actual_entry_price,
        initial_sl=trade.initial_sl,
        initial_tp=trade.initial_tp,
        exit_price=trade.exit_price,
        atr_entry=trade.atr_entry,
        post_exit_bars=bars_to_save,
        stop_to_atr_ratio=trade.stop_to_atr_ratio,
        final_sl=trade.final_sl,
        net_pnl=trade.net_pnl,
        pip_size=get_pip_size(trade.symbol),
        close_reason=close_reason_hint or None,
        close_time=close_dt,
    )

    now = datetime.now(timezone.utc)
    row_values = {
        "id": uuid.uuid4(),
        "trade_id": trade.id,
        "window_type": window_type,
        "evaluated_at": now,
        "bars_evaluated": evaluation["bars_evaluated"],
        "hit_tp_after_sl": evaluation["hit_tp_after_sl"],
        "max_favorable_after_exit_r": (
            Decimal(str(evaluation["max_favorable_after_exit_r"]))
            if evaluation["max_favorable_after_exit_r"] is not None
            else None
        ),
        "left_on_table_r": (
            Decimal(str(evaluation["left_on_table_r"]))
            if evaluation["left_on_table_r"] is not None
            else None
        ),
        "stop_hunt_distance_atr": (
            Decimal(str(evaluation["stop_hunt_distance_atr"]))
            if evaluation["stop_hunt_distance_atr"] is not None
            else None
        ),
        "ai_micro_report": evaluation["ai_micro_report"],
    }
    update_fields = {k: v for k, v in row_values.items() if k not in {"id", "trade_id", "window_type"}}

    bind = db.get_bind()
    dialect_name = bind.dialect.name if bind is not None else "postgresql"
    if dialect_name == "postgresql":
        upsert_stmt = (
            pg_insert(PostExitAnalysis)
            .values(row_values)
            .on_conflict_do_update(
                index_elements=["trade_id", "window_type"],
                set_=update_fields,
            )
        )
    else:
        upsert_stmt = (
            sqlite_insert(PostExitAnalysis)
            .values(row_values)
            .on_conflict_do_update(
                index_elements=["trade_id", "window_type"],
                set_=update_fields,
            )
        )
    await db.execute(upsert_stmt)
    return evaluation


@router.post("/history-import", status_code=status.HTTP_202_ACCEPTED)
async def ea_history_import(
    body: EaHistoryImportRequest,
    account: TradingAccount = Depends(get_current_ea_account),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    # Serialize imports per account so overlapping concurrent batches cannot race
    # the unique (account_id, broker_ticket) constraint. No journal row is replaced.
    await db.execute(select(TradingAccount.id).where(TradingAccount.id == account.id).with_for_update())
    tickets = [t.broker_ticket for t in body.trades]
    existing_rows = (
        await db.execute(
            select(Trade).where(
                Trade.account_id == account.id,
                Trade.broker_ticket.in_(tickets),
            )
        )
    ).scalars().all()
    existing_by_ticket = {row.broker_ticket: row for row in existing_rows}

    imported_count = 0
    updated_count = 0
    enriched_count = 0
    post_exit_evaluated_count = 0
    fallback_balance = account.current_balance or account.initial_balance

    for item in body.trades:
        open_dt = ensure_utc(item.open_time)
        close_dt = ensure_utc(item.close_time)
        holding_secs = max(0, int((close_dt - open_dt).total_seconds()))

        has_excursions = any(
            v is not None
            for v in (
                item.mfe_price_distance,
                item.mae_price_distance,
                item.mfe_pips,
                item.mae_pips,
            )
        )
        has_ohlc_enrichment = bool(
            has_excursions
            or item.pre_entry_bars
            or item.in_trade_bars
            or item.post_exit_bars
            or item.atr_entry
        )
        resolved_entry_tf = (
            item.entry_tf
            or (item.in_trade_bars[0].timeframe if item.in_trade_bars else None)
            or (item.pre_entry_bars[0].timeframe if item.pre_entry_bars else None)
            or (item.post_exit_bars[0].timeframe if item.post_exit_bars else None)
            or "M15"
        ).strip().upper()[:10]

        existing = existing_by_ticket.get(item.broker_ticket)
        if existing is not None:
            preserve_live = (existing.data_source or "LIVE_EA") == "LIVE_EA" and not existing.is_imported_history
            existing.status = "CLOSED"
            existing.exit_price = item.exit_price
            existing.gross_pnl = item.gross_pnl
            existing.net_pnl = item.net_pnl
            existing.commission = item.commission
            existing.swap = item.swap
            existing.close_time = close_dt
            existing.holding_seconds = holding_secs
            if existing.entry_tf is None or not preserve_live:
                existing.entry_tf = resolved_entry_tf
            if existing.initial_sl is None and item.initial_sl is not None:
                existing.initial_sl = item.initial_sl
                existing.final_sl = existing.final_sl or item.initial_sl
            if existing.initial_tp is None and item.initial_tp is not None:
                existing.initial_tp = item.initial_tp
                existing.final_tp = existing.final_tp or item.initial_tp

            if not preserve_live:
                existing.is_imported_history = True
                existing.data_source = item.data_source or (
                    "MT_HISTORY_ENRICHED" if has_ohlc_enrichment else "MT_HISTORY_BASIC"
                )
                existing.mfe_precision = item.mfe_precision or ("BAR_OHLC" if has_excursions else "NONE")
                existing.analytics_weight = Decimal("0.3500")
            trade = existing
            updated_count += 1
        else:
            data_src = item.data_source or ("MT_HISTORY_ENRICHED" if has_ohlc_enrichment else "MT_HISTORY_BASIC")
            mfe_prec = item.mfe_precision or ("BAR_OHLC" if has_excursions else "NONE")
            trade = Trade(
                user_id=account.user_id,
                account_id=account.id,
                broker_ticket=item.broker_ticket,
                symbol=item.symbol.upper(),
                direction=item.direction,
                order_type=item.order_type,
                status="CLOSED",
                entry_tf=resolved_entry_tf,
                open_time=open_dt,
                close_time=close_dt,
                session=detect_session(open_dt),
                volume_lots=item.volume_lots,
                planned_entry_price=item.actual_entry_price,
                actual_entry_price=item.actual_entry_price,
                exit_price=item.exit_price,
                initial_sl=item.initial_sl,
                final_sl=item.initial_sl,
                initial_tp=item.initial_tp,
                final_tp=item.initial_tp,
                commission=item.commission,
                swap=item.swap,
                gross_pnl=item.gross_pnl,
                net_pnl=item.net_pnl,
                holding_seconds=holding_secs,
                is_imported_history=True,
                data_source=data_src,
                mfe_precision=mfe_prec,
                analytics_weight=Decimal("0.3500"),
            )
            db.add(trade)
            await db.flush()
            db.add(TradeJournalEntry(trade_id=trade.id))
            existing_by_ticket[item.broker_ticket] = trade
            imported_count += 1

        if trade.data_source == "MT_HISTORY_ENRICHED":
            enriched_count += 1

        if item.atr_entry is not None and item.atr_entry > 0:
            trade.atr_entry = item.atr_entry
            if trade.initial_sl and trade.initial_sl > 0 and trade.actual_entry_price:
                sl_dist = abs(trade.actual_entry_price - trade.initial_sl)
                if sl_dist > 0:
                    trade.stop_to_atr_ratio = (sl_dist / item.atr_entry).quantize(Decimal("0.0001"))

        if item.pre_entry_bars:
            pre_quant = analyze_pre_entry_candles(
                candles=item.pre_entry_bars,
                entry_price=trade.actual_entry_price,
                initial_sl=trade.initial_sl,
                open_time=open_dt,
            )
            if trade.atr_entry is None and pre_quant["atr_entry"] is not None:
                trade.atr_entry = Decimal(str(pre_quant["atr_entry"]))
            if pre_quant["atr_avg"] is not None:
                trade.atr_avg = Decimal(str(pre_quant["atr_avg"]))
            if pre_quant["volatility_percentile"] is not None:
                trade.volatility_percentile = Decimal(str(pre_quant["volatility_percentile"]))
            if trade.stop_to_atr_ratio is None and pre_quant["stop_to_atr_ratio"] is not None:
                trade.stop_to_atr_ratio = Decimal(str(pre_quant["stop_to_atr_ratio"]))
            trade.market_regime = pre_quant["market_regime"]

        metrics = compute_close_metrics(
            trade=trade,
            exit_price=item.exit_price,
            net_pnl=item.net_pnl,
            mfe_pips=item.mfe_pips,
            mae_pips=item.mae_pips,
            mfe_price_distance=item.mfe_price_distance,
            mae_price_distance=item.mae_price_distance,
            account_balance=fallback_balance,
        )
        for field_name, val in metrics.items():
            if val is not None and (getattr(trade, field_name) is None or not (trade.data_source == "LIVE_EA" and not trade.is_imported_history)):
                setattr(trade, field_name, val)

        trade.news_proximity = await evaluate_trade_news_proximity(
            db=db,
            symbol=trade.symbol,
            open_time=open_dt,
            close_time=close_dt,
        )

        for phase_name, phase_bars in (
            ("PRE_ENTRY", item.pre_entry_bars),
            ("IN_TRADE", item.in_trade_bars),
            ("POST_EXIT", item.post_exit_bars),
        ):
            if phase_bars:
                await bulk_insert_candles(
                    db=db,
                    trade_id=trade.id,
                    bar_phase=phase_name,
                    bars=phase_bars,
                )

        if item.post_exit_bars:
            await _upsert_post_exit_analysis(
                db=db,
                trade=trade,
                window_type="HISTORY_OHLC",
                bars_to_save=item.post_exit_bars,
                close_dt=close_dt,
            )
            post_exit_evaluated_count += 1

    await refresh_dna_calibration_stage(db, account.user_id)
    await db.commit()
    await redis_mgr.publish_user_event(
        str(account.user_id),
        "history.imported",
        {
            "account_id": str(account.id),
            "imported_count": imported_count,
            "updated_count": updated_count,
            "enriched_count": enriched_count,
            "post_exit_evaluated_count": post_exit_evaluated_count,
        },
    )
    return api_success(
        data={
            "imported_count": imported_count,
            "updated_count": updated_count,
            "enriched_count": enriched_count,
            "post_exit_evaluated_count": post_exit_evaluated_count,
            "total_processed": len(body.trades),
        },
        status_code=status.HTTP_202_ACCEPTED,
    )


@router.post("/commands/{command_id}/ack")
async def ea_ack_command(
    command_id: UUID,
    body: EaCommandAckRequest,
    account: TradingAccount = Depends(get_current_ea_account),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    cmd = await db.get(EaCommandQueue, command_id)
    if cmd is None or cmd.account_id != account.id:
        raise AppError(
            code="COMMAND_NOT_FOUND",
            message="Command not found for this account",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    cmd.status = body.status
    cmd.acked_at = datetime.now(timezone.utc)
    if body.result is not None:
        merged = dict(cmd.payload or {})
        merged["ack_result"] = body.result
        cmd.payload = merged
    await db.commit()
    await redis_mgr.publish_user_event(str(account.user_id), "ea.command_updated", {"account_id": str(account.id), "command_id": str(cmd.id), "status": cmd.status})
    return api_success(data={"command_id": str(cmd.id), "status": cmd.status})


@router.post("/events/post-exit-bars", status_code=status.HTTP_202_ACCEPTED)
async def ea_event_post_exit_bars(
    body: EaPostExitBarsRequest,
    account: TradingAccount = Depends(get_current_ea_account),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    stmt = select(Trade).where(
        Trade.account_id == account.id,
        Trade.broker_ticket == body.broker_ticket,
    )
    trade = (await db.execute(stmt)).scalar_one_or_none()
    if trade is None:
        raise AppError(
            code="TRADE_NOT_FOUND",
            message=f"Trade ticket {body.broker_ticket} not found for post-exit analysis",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    close_dt = ensure_utc(trade.close_time) if trade.close_time is not None else None
    bars_to_save = [
        b
        for b in body.bars
        if close_dt is None or ensure_utc(b.bar_time) >= close_dt
    ]

    bar_phase = f"POST_EXIT_{body.window_type}"[:24]
    bars_inserted = await bulk_insert_candles(
        db=db,
        trade_id=trade.id,
        bar_phase=bar_phase,
        bars=bars_to_save,
    )

    evaluation = await _upsert_post_exit_analysis(
        db=db,
        trade=trade,
        window_type=body.window_type,
        bars_to_save=bars_to_save,
        close_dt=close_dt,
    )
    now = datetime.now(timezone.utc)

    if body.command_id is not None:
        cmd = await db.get(EaCommandQueue, body.command_id)
        if cmd is not None and cmd.account_id == account.id:
            cmd.status = "ACKED"
            cmd.acked_at = now

    await db.commit()

    await redis_mgr.publish_user_event(
        str(account.user_id),
        "trade.post_exit_analyzed",
        {
            "trade_id": str(trade.id),
            "broker_ticket": trade.broker_ticket,
            "symbol": trade.symbol,
            "window_type": body.window_type,
            "bars_evaluated": evaluation["bars_evaluated"],
            "hit_tp_after_sl": evaluation["hit_tp_after_sl"],
            "left_on_table_r": evaluation["left_on_table_r"],
            "max_favorable_after_exit_r": evaluation["max_favorable_after_exit_r"],
            "ai_micro_report": evaluation["ai_micro_report"],
        },
    )
    if evaluation.get("hit_tp_after_sl"):
        dispatcher = NotificationDispatcher(redis_mgr)
        await dispatcher.dispatch_risk_event(
            db=db,
            user_id=account.user_id,
            event_type="trade.stop_hunt",
            payload={
                "trade_id": str(trade.id),
                "symbol": trade.symbol,
                "bars_evaluated": evaluation["bars_evaluated"],
                "left_on_table_r": evaluation["left_on_table_r"],
                "stop_hunt_distance_atr": evaluation.get("stop_hunt_distance_atr"),
            },
        )
    return api_success(
        data={
            "trade_id": str(trade.id),
            "window_type": body.window_type,
            "candles_received": bars_inserted,
            **evaluation,
        },
        status_code=status.HTTP_202_ACCEPTED,
    )
