import base64
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db, get_journal_actor, get_redis
from app.core.redis import RedisManager
from app.core.responses import AppError, api_success
from app.models.trading import Trade, TradeCandle, TradeJournalEntry
from app.models.user import User
from app.schemas.trades import (
    TradeDetailOut,
    TradeInterventionOut,
    TradeJournalOut,
    TradeJournalPatchRequest,
    TradeMediaOut,
    TradeSummaryOut,
)
from app.services.storage import SupabaseStorageClient, storage_client
from app.services.trade_ingest import ensure_utc

router = APIRouter(prefix="/trades", tags=["Trades & Journal"])


def get_storage() -> SupabaseStorageClient:
    return storage_client


def _encode_cursor(sort_dt: datetime, row_id: UUID) -> str:
    raw = f"{ensure_utc(sort_dt).isoformat()}|{row_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        dt_part, id_part = decoded.split("|", 1)
        return ensure_utc(datetime.fromisoformat(dt_part)), UUID(id_part)
    except Exception as exc:
        raise AppError(
            code="INVALID_CURSOR",
            message="Pagination cursor is invalid",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc


def _serialize_trade_summary(t: Trade) -> dict:
    return TradeSummaryOut(
        id=t.id,
        account_id=t.account_id,
        broker_ticket=t.broker_ticket,
        symbol=t.symbol,
        direction=t.direction,
        order_type=t.order_type,
        status=t.status,
        entry_tf=t.entry_tf,
        analysis_tf=t.analysis_tf,
        session=t.session,
        open_time=t.open_time,
        close_time=t.close_time,
        volume_lots=t.volume_lots,
        actual_entry_price=t.actual_entry_price,
        exit_price=t.exit_price,
        initial_sl=t.initial_sl,
        final_sl=t.final_sl,
        initial_tp=t.initial_tp,
        final_tp=t.final_tp,
        net_pnl=t.net_pnl,
        rr_planned=t.rr_planned,
        rr_realized=t.rr_realized,
        rr_max_potential=t.rr_max_potential,
        mfe_pips=t.mfe_pips,
        mae_pips=t.mae_pips,
        mfe_r=t.mfe_r,
        mae_r=t.mae_r,
        discipline_score=t.discipline_score,
        is_imported_history=t.is_imported_history,
        journal_completed=bool(t.journal_entry.is_completed) if t.journal_entry else False,
        updated_at=t.updated_at,
    ).model_dump(mode="json")


@router.get("")
async def list_trades(
    account_id: UUID | None = None,
    symbol: str | None = None,
    trade_status: str | None = Query(default=None, alias="status"),
    direction: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    updated_since: datetime | None = None,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conditions = [Trade.user_id == current_user.id]
    if account_id is not None:
        conditions.append(Trade.account_id == account_id)
    if symbol:
        conditions.append(Trade.symbol == symbol.strip().upper())
    if trade_status:
        conditions.append(Trade.status == trade_status.strip().upper())
    if direction:
        conditions.append(Trade.direction == direction.strip().upper())
    if date_from is not None:
        conditions.append(func.coalesce(Trade.open_time, Trade.created_at) >= ensure_utc(date_from))
    if date_to is not None:
        conditions.append(func.coalesce(Trade.open_time, Trade.created_at) <= ensure_utc(date_to))
    if updated_since is not None:
        conditions.append(Trade.updated_at >= ensure_utc(updated_since))

    sort_col = Trade.updated_at if updated_since is not None else Trade.created_at
    if cursor:
        cursor_dt, cursor_id = _decode_cursor(cursor)
        conditions.append(
            or_(
                sort_col < cursor_dt,
                and_(sort_col == cursor_dt, Trade.id < cursor_id),
            )
        )

    stmt = (
        select(Trade)
        .options(selectinload(Trade.journal_entry))
        .where(*conditions)
        .order_by(sort_col.desc(), Trade.id.desc())
        .limit(limit + 1)
    )
    rows = (await db.execute(stmt)).scalars().all()
    has_more = len(rows) > limit
    items = rows[:limit]
    next_cursor = None
    if has_more and items:
        last = items[-1]
        last_dt = last.updated_at if updated_since is not None else last.created_at
        next_cursor = _encode_cursor(last_dt, last.id)

    return api_success(
        data=[_serialize_trade_summary(t) for t in items],
        meta={
            "limit": limit,
            "has_more": has_more,
            "next_cursor": next_cursor,
            "delta_sync": updated_since is not None,
        },
    )


@router.get("/{trade_id}")
async def get_trade_detail(
    trade_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: SupabaseStorageClient = Depends(get_storage),
):
    stmt = (
        select(Trade)
        .options(
            selectinload(Trade.journal_entry),
            selectinload(Trade.interventions),
            selectinload(Trade.media),
        )
        .where(Trade.id == trade_id, Trade.user_id == current_user.id)
    )
    trade = (await db.execute(stmt)).scalar_one_or_none()
    if trade is None:
        raise AppError(
            code="TRADE_NOT_FOUND",
            message="Trade not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    candle_stmt = (
        select(TradeCandle.bar_phase, func.count(TradeCandle.id))
        .where(TradeCandle.trade_id == trade.id)
        .group_by(TradeCandle.bar_phase)
    )
    candle_counts = {phase: int(cnt) for phase, cnt in (await db.execute(candle_stmt)).all()}

    media_out = []
    for m in sorted(trade.media, key=lambda x: x.captured_at):
        signed_url = await storage.create_signed_url(m.storage_path)
        media_out.append(
            TradeMediaOut(
                id=m.id,
                media_type=m.media_type,
                timeframe=m.timeframe,
                storage_path=m.storage_path,
                signed_url=signed_url,
                captured_at=m.captured_at,
            )
        )

    interventions_out = [
        TradeInterventionOut(
            id=iv.id,
            event_time=iv.event_time,
            intervention_type=iv.intervention_type,
            old_sl=iv.old_sl,
            new_sl=iv.new_sl,
            old_tp=iv.old_tp,
            new_tp=iv.new_tp,
            closed_volume=iv.closed_volume,
            price_at_event=iv.price_at_event,
            r_at_event=iv.r_at_event,
            user_justification=iv.user_justification,
        )
        for iv in sorted(trade.interventions, key=lambda x: x.event_time)
    ]

    je = trade.journal_entry
    journal_out = (
        TradeJournalOut(
            id=je.id,
            trade_id=je.trade_id,
            setup_id=je.setup_id,
            setup_grade=je.setup_grade,
            htf_bias=je.htf_bias,
            htf_aligned=je.htf_aligned,
            sl_reason=je.sl_reason,
            tp_reason=je.tp_reason,
            confidence_pct=je.confidence_pct,
            emotion_before=je.emotion_before,
            emotion_during=je.emotion_during,
            emotion_after=je.emotion_after,
            error_category=je.error_category,
            error_tags=je.error_tags,
            notes_text=je.notes_text,
            is_completed=je.is_completed,
            completed_via=je.completed_via,
            updated_at=je.updated_at,
        )
        if je
        else None
    )

    detail = TradeDetailOut(
        id=trade.id,
        account_id=trade.account_id,
        broker_ticket=trade.broker_ticket,
        symbol=trade.symbol,
        direction=trade.direction,
        order_type=trade.order_type,
        status=trade.status,
        entry_tf=trade.entry_tf,
        analysis_tf=trade.analysis_tf,
        session=trade.session,
        open_time=trade.open_time,
        close_time=trade.close_time,
        volume_lots=trade.volume_lots,
        actual_entry_price=trade.actual_entry_price,
        exit_price=trade.exit_price,
        initial_sl=trade.initial_sl,
        final_sl=trade.final_sl,
        initial_tp=trade.initial_tp,
        final_tp=trade.final_tp,
        net_pnl=trade.net_pnl,
        rr_planned=trade.rr_planned,
        rr_realized=trade.rr_realized,
        rr_max_potential=trade.rr_max_potential,
        mfe_pips=trade.mfe_pips,
        mae_pips=trade.mae_pips,
        mfe_r=trade.mfe_r,
        mae_r=trade.mae_r,
        discipline_score=trade.discipline_score,
        is_imported_history=trade.is_imported_history,
        journal_completed=bool(je.is_completed) if je else False,
        updated_at=trade.updated_at,
        planned_entry_price=trade.planned_entry_price,
        slippage_points=trade.slippage_points,
        spread_at_entry=trade.spread_at_entry,
        commission=trade.commission,
        swap=trade.swap,
        gross_pnl=trade.gross_pnl,
        risk_amount_usd=trade.risk_amount_usd,
        risk_percent=trade.risk_percent,
        entry_efficiency_pct=trade.entry_efficiency_pct,
        exit_efficiency_pct=trade.exit_efficiency_pct,
        holding_seconds=trade.holding_seconds,
        atr_entry=trade.atr_entry,
        atr_exit=trade.atr_exit,
        stop_to_atr_ratio=trade.stop_to_atr_ratio,
        journal_entry=journal_out,
        interventions=interventions_out,
        media=media_out,
        candle_counts=candle_counts,
    ).model_dump(mode="json")

    return api_success(data=detail)


@router.patch("/{trade_id}/journal")
async def patch_trade_journal(
    trade_id: UUID,
    body: TradeJournalPatchRequest,
    actor: User = Depends(get_journal_actor),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    stmt = (
        select(Trade)
        .options(selectinload(Trade.journal_entry))
        .where(Trade.id == trade_id, Trade.user_id == actor.id)
    )
    trade = (await db.execute(stmt)).scalar_one_or_none()
    if trade is None:
        raise AppError(
            code="TRADE_NOT_FOUND",
            message="Trade not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    journal = trade.journal_entry
    if journal is None:
        journal = TradeJournalEntry(trade_id=trade.id)
        db.add(journal)
        await db.flush()

    fields_set = body.model_fields_set
    for field in (
        "setup_id",
        "setup_grade",
        "htf_bias",
        "sl_reason",
        "tp_reason",
        "confidence_pct",
        "emotion_before",
        "emotion_during",
        "emotion_after",
        "error_category",
        "error_tags",
        "notes_text",
    ):
        if field in fields_set:
            setattr(journal, field, getattr(body, field))

    if journal.htf_bias is not None:
        if journal.htf_bias == "BULLISH":
            journal.htf_aligned = trade.direction == "BUY"
        elif journal.htf_bias == "BEARISH":
            journal.htf_aligned = trade.direction == "SELL"
        else:
            journal.htf_aligned = False

    journal.completed_via = body.completed_via
    journal.is_completed = any(
        [
            journal.setup_id is not None,
            journal.htf_bias is not None,
            journal.confidence_pct is not None,
            bool(journal.emotion_before),
            bool(journal.emotion_during),
            bool(journal.emotion_after),
            bool(journal.notes_text),
            bool(journal.sl_reason),
            bool(journal.tp_reason),
        ]
    )
    now = datetime.now(timezone.utc)
    journal.updated_at = now
    trade.updated_at = now

    await db.commit()
    await db.refresh(journal)

    event_payload = {
        "trade_id": str(trade.id),
        "user_id": str(actor.id),
        "telegram_id": actor.telegram_id,
        "symbol": trade.symbol,
        "direction": trade.direction,
        "htf_bias": journal.htf_bias,
        "htf_aligned": journal.htf_aligned,
        "confidence_pct": journal.confidence_pct,
        "emotion_before": journal.emotion_before,
        "emotion_during": journal.emotion_during,
        "emotion_after": journal.emotion_after,
        "notes_text": journal.notes_text,
        "is_completed": journal.is_completed,
        "completed_via": journal.completed_via,
    }
    await redis_mgr.publish_user_event(str(actor.id), "journal.updated", event_payload)
    await redis_mgr.publish_telegram_outbound("journal.updated", event_payload)

    return api_success(
        data=TradeJournalOut(
            id=journal.id,
            trade_id=journal.trade_id,
            setup_id=journal.setup_id,
            setup_grade=journal.setup_grade,
            htf_bias=journal.htf_bias,
            htf_aligned=journal.htf_aligned,
            sl_reason=journal.sl_reason,
            tp_reason=journal.tp_reason,
            confidence_pct=journal.confidence_pct,
            emotion_before=journal.emotion_before,
            emotion_during=journal.emotion_during,
            emotion_after=journal.emotion_after,
            error_category=journal.error_category,
            error_tags=journal.error_tags,
            notes_text=journal.notes_text,
            is_completed=journal.is_completed,
            completed_via=journal.completed_via,
            updated_at=journal.updated_at,
        ).model_dump(mode="json")
    )
