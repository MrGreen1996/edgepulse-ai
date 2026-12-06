from __future__ import annotations

import base64
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db, get_journal_actor, get_redis
from app.core.redis import RedisManager
from app.core.responses import AppError, api_success
from app.models.analytics import Playbook
from app.models.ea import EaCommandQueue
from app.models.trading import PostExitAnalysis, Trade, TradeCandle, TradeJournalEntry, TradingAccount
from app.models.user import MentorShareAndComment, User
from app.schemas.trades import (
    TradeDetailOut,
    TradeInterventionOut,
    TradeJournalOut,
    TradeJournalPatchRequest,
    TradeMediaOut,
    TradeSummaryOut,
)
from app.services.gamification import evaluate_and_apply_trade_gamification
from app.services.quant_engine import compute_r_gap_diagnostics, to_float
from app.services.storage import SupabaseStorageClient, storage_client
from app.services.trade_ingest import ensure_utc


def _compute_setup_grade(
    checklist_snapshot: dict[str, Any] | None,
    playbook_items: list[Any] | None,
) -> str | None:
    if not checklist_snapshot:
        return None

    checked_ids_raw = checklist_snapshot.get("checked_ids")
    checked_id_set = (
        {str(x) for x in checked_ids_raw}
        if isinstance(checked_ids_raw, list)
        else set()
    )

    if playbook_items:
        total_weight = 0.0
        checked_weight = 0.0
        for idx, item in enumerate(playbook_items, start=1):
            if isinstance(item, dict):
                key = str(item.get("id") or item.get("key") or f"item_{idx}")
                label = str(item.get("label") or key)
                weight = float(to_float(item.get("weight")) or 1.0)
            else:
                key = f"item_{idx}"
                label = str(item)
                weight = 1.0
            total_weight += weight
            is_checked = bool(
                checklist_snapshot.get(key)
                or checklist_snapshot.get(label)
                or (key in checked_id_set)
                or (label in checked_id_set)
            )
            if is_checked:
                checked_weight += weight
        if total_weight <= 0:
            return None
        pct = (checked_weight / total_weight) * 100.0
    else:
        bool_vals = [
            v
            for k, v in checklist_snapshot.items()
            if k != "checked_ids" and isinstance(v, (bool, int, float))
        ]
        if not bool_vals:
            return None
        pct = (sum(1 for v in bool_vals if bool(v)) / len(bool_vals)) * 100.0

    if pct >= 90.0:
        return "A+"
    if pct >= 75.0:
        return "A"
    if pct >= 50.0:
        return "B"
    return "C"

router = APIRouter(prefix="/trades", tags=["Trades & Journal"])


def get_storage() -> SupabaseStorageClient:
    return storage_client


def _resolve_post_exit_bilingual(pe: PostExitAnalysis) -> tuple[str, str]:
    en = pe.ai_micro_report or "No post-exit bars received yet."
    bars = int(pe.bars_evaluated or 0)
    lot = float(to_float(pe.left_on_table_r) or 0.0)
    mfe = to_float(pe.max_favorable_after_exit_r)
    if pe.hit_tp_after_sl:
        fa = f"شکار حد ضرر تشخیص داده شد: پس از خروج با استاپ، قیمت در {bars} کندل به هدف اولیه رسید"
        if mfe is not None:
            fa += f" (حداکثر حرکت پس از خروج: {mfe:.2f}R)."
        return fa, en
    if lot >= 0.5:
        return (
            f"سود جاگذاشته پس از خروج: قیمت طی {bars} کندل به اندازه {lot:.2f}R در جهت سود ادامه یافت.",
            en,
        )
    if bars > 0:
        return (
            f"تایید کیفیت خروج: حرکت پس از خروج طی {bars} کندل در محدوده {lot:.2f}R باقی ماند.",
            en,
        )
    return "هنوز کندل‌های پس از خروج دریافت نشده‌اند.", en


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

    pe_rows = (
        await db.execute(
            select(PostExitAnalysis)
            .where(PostExitAnalysis.trade_id == trade.id)
            .order_by(PostExitAnalysis.evaluated_at.desc())
        )
    ).scalars().all()
    post_exit_out = [
        {
            "id": str(pe.id),
            "window_type": pe.window_type,
            "bars_evaluated": pe.bars_evaluated,
            "hit_tp_after_sl": pe.hit_tp_after_sl,
            "max_favorable_after_exit_r": to_float(pe.max_favorable_after_exit_r),
            "left_on_table_r": to_float(pe.left_on_table_r),
            "stop_hunt_distance_atr": to_float(pe.stop_hunt_distance_atr),
            "ai_micro_report": pe.ai_micro_report,
            "ai_micro_report_fa": _resolve_post_exit_bilingual(pe)[0],
            "ai_micro_report_en": _resolve_post_exit_bilingual(pe)[1],
            "evaluated_at": ensure_utc(pe.evaluated_at).isoformat() if pe.evaluated_at else None,
        }
        for pe in pe_rows
    ]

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
            exit_reason=je.exit_reason,
            exit_reason_custom=je.exit_reason_custom,
            confidence_pct=je.confidence_pct,
            emotion_before=je.emotion_before,
            emotion_during=je.emotion_during,
            emotion_after=je.emotion_after,
            error_category=je.error_category,
            error_tags=je.error_tags,
            notes_text=je.notes_text,
            voice_transcript=je.voice_transcript,
            voice_storage_path=je.voice_storage_path,
            ai_vision_audit=je.ai_vision_audit,
            checklist_snapshot=je.checklist_snapshot,
            is_completed=je.is_completed,
            completed_via=je.completed_via,
            updated_at=je.updated_at,
        )
        if je
        else None
    )

    mentor_rows = (
        await db.execute(
            select(MentorShareAndComment)
            .where(
                MentorShareAndComment.trade_id == trade.id,
                MentorShareAndComment.comment_text.is_not(None),
            )
            .order_by(MentorShareAndComment.created_at.desc())
        )
    ).scalars().all()
    mentor_comments_out = [
        {
            "id": str(m.id),
            "mentor_name": m.mentor_name,
            "comment_text": m.comment_text,
            "created_at": ensure_utc(m.created_at).isoformat() if m.created_at else None,
        }
        for m in mentor_rows
    ]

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
        market_regime=trade.market_regime,
        news_proximity=trade.news_proximity,
        potential_gap=compute_r_gap_diagnostics(trade),
        post_exit_analyses=post_exit_out,
        mentor_comments=mentor_comments_out,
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
    effective_reason = body.exit_reason if "exit_reason" in fields_set else journal.exit_reason
    effective_custom = body.exit_reason_custom if "exit_reason_custom" in fields_set else journal.exit_reason_custom
    if effective_reason == "CUSTOM" and not effective_custom:
        raise AppError(code="CUSTOM_EXIT_REASON_REQUIRED", message="A non-empty custom exit reason is required", status_code=422)
    for field in (
        "setup_id",
        "setup_grade",
        "htf_bias",
        "sl_reason",
        "tp_reason",
        "exit_reason",
        "exit_reason_custom",
        "confidence_pct",
        "emotion_before",
        "emotion_during",
        "emotion_after",
        "error_category",
        "error_tags",
        "notes_text",
        "checklist_snapshot",
    ):
        if field in fields_set:
            setattr(journal, field, getattr(body, field))

    if "exit_reason" in fields_set and body.exit_reason != "CUSTOM":
        journal.exit_reason_custom = None
    elif journal.exit_reason != "CUSTOM":
        journal.exit_reason_custom = None

    if "checklist_snapshot" in fields_set and body.checklist_snapshot is not None:
        pb: Playbook | None = None
        if journal.setup_id is not None:
            pb = await db.get(Playbook, journal.setup_id)
        auto_grade = _compute_setup_grade(
            body.checklist_snapshot,
            pb.checklist_items if pb else None,
        )
        if auto_grade is not None and body.setup_grade is None:
            journal.setup_grade = auto_grade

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
            bool(journal.exit_reason),
            bool(journal.checklist_snapshot),
        ]
    )
    now = datetime.now(timezone.utc)
    journal.updated_at = now
    trade.updated_at = now

    await db.flush()
    await evaluate_and_apply_trade_gamification(db, trade.id)
    await db.commit()
    await db.refresh(journal)

    event_payload = {
        "trade_id": str(trade.id),
        "user_id": str(actor.id),
        "telegram_id": actor.telegram_id,
        "symbol": trade.symbol,
        "direction": trade.direction,
        "setup_id": str(journal.setup_id) if journal.setup_id else None,
        "setup_grade": journal.setup_grade,
        "checklist_snapshot": journal.checklist_snapshot,
        "htf_bias": journal.htf_bias,
        "htf_aligned": journal.htf_aligned,
        "confidence_pct": journal.confidence_pct,
        "emotion_before": journal.emotion_before,
        "emotion_during": journal.emotion_during,
        "emotion_after": journal.emotion_after,
        "notes_text": journal.notes_text,
        "exit_reason": journal.exit_reason,
        "exit_reason_custom": journal.exit_reason_custom,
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
            exit_reason=journal.exit_reason,
            exit_reason_custom=journal.exit_reason_custom,
            confidence_pct=journal.confidence_pct,
            emotion_before=journal.emotion_before,
            emotion_during=journal.emotion_during,
            emotion_after=journal.emotion_after,
            error_category=journal.error_category,
            error_tags=journal.error_tags,
            notes_text=journal.notes_text,
            voice_transcript=journal.voice_transcript,
            voice_storage_path=journal.voice_storage_path,
            ai_vision_audit=journal.ai_vision_audit,
            checklist_snapshot=journal.checklist_snapshot,
            is_completed=journal.is_completed,
            completed_via=journal.completed_via,
            updated_at=journal.updated_at,
        ).model_dump(mode="json")
    )


@router.get("/{trade_id}/replay")
async def get_trade_replay(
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
            selectinload(Trade.candles),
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

    pe_rows = (
        await db.execute(
            select(PostExitAnalysis)
            .where(PostExitAnalysis.trade_id == trade.id)
            .order_by(PostExitAnalysis.evaluated_at.desc())
        )
    ).scalars().all()

    target_tf = trade.entry_tf or (trade.candles[0].timeframe if trade.candles else "M15")
    matching_tf = [c for c in trade.candles if c.timeframe == target_tf]
    chosen_candles = matching_tf if matching_tf else list(trade.candles)

    phase_priority = {
        "PRE_ENTRY": 1,
        "IN_TRADE": 2,
        "POST_EXIT": 3,
        "POST_EXIT_FIXED_30M": 4,
        "POST_EXIT_ADAPTIVE_BARS": 5,
    }
    dedup_by_ts: dict[int, TradeCandle] = {}
    for bar in sorted(
        chosen_candles,
        key=lambda c: (ensure_utc(c.bar_time), phase_priority.get(c.bar_phase, 0)),
    ):
        ts_sec = int(ensure_utc(bar.bar_time).timestamp())
        dedup_by_ts[ts_sec] = bar

    candles_out = [
        {
            "bar_time": ensure_utc(c.bar_time).isoformat(),
            "time_unix": ts_sec,
            "open": float(c.open),
            "high": float(c.high),
            "low": float(c.low),
            "close": float(c.close),
            "tick_volume": int(c.tick_volume),
            "bar_phase": c.bar_phase,
            "timeframe": c.timeframe,
        }
        for ts_sec, c in sorted(dedup_by_ts.items(), key=lambda kv: kv[0])
    ]

    markers: list[dict[str, Any]] = []
    if trade.open_time is not None:
        markers.append(
            {
                "type": "ENTRY",
                "time_unix": int(ensure_utc(trade.open_time).timestamp()),
                "time_iso": ensure_utc(trade.open_time).isoformat(),
                "price": to_float(trade.actual_entry_price),
                "label": f"{trade.direction} ENTRY",
                "direction": trade.direction,
            }
        )
    for iv in sorted(trade.interventions, key=lambda x: ensure_utc(x.event_time)):
        markers.append(
            {
                "type": iv.intervention_type,
                "time_unix": int(ensure_utc(iv.event_time).timestamp()),
                "time_iso": ensure_utc(iv.event_time).isoformat(),
                "price": to_float(iv.price_at_event) or to_float(iv.new_sl) or to_float(iv.new_tp),
                "label": iv.intervention_type,
                "old_sl": to_float(iv.old_sl),
                "new_sl": to_float(iv.new_sl),
                "r_at_event": to_float(iv.r_at_event),
            }
        )
    if trade.close_time is not None:
        markers.append(
            {
                "type": "EXIT",
                "time_unix": int(ensure_utc(trade.close_time).timestamp()),
                "time_iso": ensure_utc(trade.close_time).isoformat(),
                "price": to_float(trade.exit_price),
                "label": f"EXIT ({to_float(trade.rr_realized) or 0:+.2f}R)",
                "rr_realized": to_float(trade.rr_realized),
                "net_pnl": to_float(trade.net_pnl),
            }
        )
    if isinstance(trade.news_proximity, dict) and trade.news_proximity.get("is_news_trade"):
        ev_iso = trade.news_proximity.get("nearest_event_time")
        if ev_iso:
            try:
                ev_dt = ensure_utc(datetime.fromisoformat(str(ev_iso).replace("Z", "+00:00")))
                markers.append(
                    {
                        "type": "NEWS",
                        "time_unix": int(ev_dt.timestamp()),
                        "time_iso": ev_dt.isoformat(),
                        "price": to_float(trade.actual_entry_price),
                        "label": f"{trade.news_proximity.get('nearest_event_currency', '')} NEWS: {trade.news_proximity.get('nearest_event_title', '')}",
                    }
                )
            except ValueError:
                pass

    media_out = []
    for m in sorted(trade.media, key=lambda x: ensure_utc(x.captured_at)):
        signed_url = await storage.create_signed_url(m.storage_path)
        media_out.append(
            {
                "id": str(m.id),
                "media_type": m.media_type,
                "timeframe": m.timeframe,
                "signed_url": signed_url,
                "captured_at": ensure_utc(m.captured_at).isoformat(),
            }
        )

    je = trade.journal_entry
    return api_success(
        {
            "trade": {
                "id": str(trade.id),
                "broker_ticket": trade.broker_ticket,
                "symbol": trade.symbol,
                "direction": trade.direction,
                "status": trade.status,
                "entry_tf": target_tf,
                "analysis_tf": trade.analysis_tf,
                "session": trade.session,
                "open_time": ensure_utc(trade.open_time).isoformat() if trade.open_time else None,
                "close_time": ensure_utc(trade.close_time).isoformat() if trade.close_time else None,
                "actual_entry_price": to_float(trade.actual_entry_price),
                "exit_price": to_float(trade.exit_price),
                "initial_sl": to_float(trade.initial_sl),
                "final_sl": to_float(trade.final_sl),
                "initial_tp": to_float(trade.initial_tp),
                "final_tp": to_float(trade.final_tp),
                "net_pnl": to_float(trade.net_pnl),
                "rr_planned": to_float(trade.rr_planned),
                "rr_realized": to_float(trade.rr_realized),
                "rr_max_potential": to_float(trade.rr_max_potential),
                "mfe_r": to_float(trade.mfe_r),
                "mae_r": to_float(trade.mae_r),
                "atr_entry": to_float(trade.atr_entry),
                "stop_to_atr_ratio": to_float(trade.stop_to_atr_ratio),
                "market_regime": trade.market_regime,
                "news_proximity": trade.news_proximity,
                "potential_gap": compute_r_gap_diagnostics(trade),
            },
            "candles": candles_out,
            "markers": sorted(markers, key=lambda m: m["time_unix"]),
            "interventions": [
                {
                    "id": str(iv.id),
                    "event_time": ensure_utc(iv.event_time).isoformat(),
                    "intervention_type": iv.intervention_type,
                    "old_sl": to_float(iv.old_sl),
                    "new_sl": to_float(iv.new_sl),
                    "old_tp": to_float(iv.old_tp),
                    "new_tp": to_float(iv.new_tp),
                    "closed_volume": to_float(iv.closed_volume),
                    "price_at_event": to_float(iv.price_at_event),
                    "r_at_event": to_float(iv.r_at_event),
                }
                for iv in sorted(trade.interventions, key=lambda x: ensure_utc(x.event_time))
            ],
            "post_exit_analyses": [
                {
                    "id": str(pe.id),
                    "window_type": pe.window_type,
                    "bars_evaluated": pe.bars_evaluated,
                    "hit_tp_after_sl": pe.hit_tp_after_sl,
                    "max_favorable_after_exit_r": to_float(pe.max_favorable_after_exit_r),
                    "left_on_table_r": to_float(pe.left_on_table_r),
                    "stop_hunt_distance_atr": to_float(pe.stop_hunt_distance_atr),
                    "ai_micro_report": pe.ai_micro_report,
                    "ai_micro_report_fa": _resolve_post_exit_bilingual(pe)[0],
                    "ai_micro_report_en": _resolve_post_exit_bilingual(pe)[1],
                }
                for pe in pe_rows
            ],
            "media": media_out,
            "journal": {
                "setup_id": str(je.setup_id) if je and je.setup_id else None,
                "setup_grade": je.setup_grade if je else None,
                "htf_bias": je.htf_bias if je else None,
                "htf_aligned": je.htf_aligned if je else None,
                "notes_text": je.notes_text if je else None,
                "ai_vision_audit": je.ai_vision_audit if je else None,
                "checklist_snapshot": je.checklist_snapshot if je else None,
            },
        }
    )


@router.post("/{trade_id}/request-screenshot", status_code=status.HTTP_202_ACCEPTED)
async def request_trade_screenshot(
    trade_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    trade = (
        await db.execute(
            select(Trade).where(Trade.id == trade_id, Trade.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if trade is None:
        raise AppError(
            code="TRADE_NOT_FOUND",
            message="Trade not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    account = await db.get(TradingAccount, trade.account_id)
    bal = to_float(account.current_balance if account else None) or to_float(account.initial_balance if account else None) or 10000.0
    net_pnl = to_float(trade.net_pnl) or 0.0
    pnl_pct = round((net_pnl / max(1.0, bal)) * 100.0, 2)
    sl_val = to_float(trade.final_sl) or to_float(trade.initial_sl) or 0.0
    tp_val = to_float(trade.final_tp) or to_float(trade.initial_tp) or 0.0

    cmd = EaCommandQueue(
        account_id=trade.account_id,
        command_type="CAPTURE_TRADE_SCREENSHOT",
        payload={
            "trade_id": str(trade.id),
            "broker_ticket": trade.broker_ticket,
            "symbol": trade.symbol,
            "direction": trade.direction,
            "entry_tf": trade.entry_tf or "M15",
            "open_time_unix": int(ensure_utc(trade.open_time).timestamp()) if trade.open_time else 0,
            "close_time_unix": int(ensure_utc(trade.close_time).timestamp()) if trade.close_time else 0,
            "entry_price": to_float(trade.actual_entry_price) or 0.0,
            "exit_price": to_float(trade.exit_price) or 0.0,
            "sl": sl_val,
            "tp": tp_val,
            "volume": to_float(trade.volume_lots) or 0.01,
            "net_pnl": net_pnl,
            "pnl_pct": pnl_pct,
            "rr_realized": to_float(trade.rr_realized) or 0.0,
        },
        status="PENDING",
    )
    db.add(cmd)
    await db.commit()
    await db.refresh(cmd)

    await redis_mgr.publish_user_event(
        str(current_user.id),
        "command.queued",
        {
            "command_id": str(cmd.id),
            "command_type": "CAPTURE_TRADE_SCREENSHOT",
            "trade_id": str(trade.id),
        },
    )
    return api_success(
        {
            "command_id": str(cmd.id),
            "command_type": "CAPTURE_TRADE_SCREENSHOT",
            "trade_id": str(trade.id),
            "status": cmd.status,
        },
        status_code=status.HTTP_202_ACCEPTED,
    )
