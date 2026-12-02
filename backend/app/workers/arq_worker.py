from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from arq import cron
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import AsyncSessionLocal
from app.core.redis import build_arq_redis_settings, redis_manager
from app.models import (
    EaCommandQueue,
    NotificationPreference,
    Trade,
    TradeCandle,
    TradeMedia,
    TraderDnaProfile,
)
from app.services.economic_calendar import evaluate_trade_news_proximity, sync_economic_calendar
from app.services.quant_engine import analyze_pre_entry_candles, ensure_utc
from app.services.storage import storage_client

logger = logging.getLogger(__name__)


async def startup(ctx: dict[str, Any]) -> None:
    await redis_manager.connect()
    ctx["redis_manager"] = redis_manager
    logger.info("ARQ Worker started")


async def shutdown(ctx: dict[str, Any]) -> None:
    await redis_manager.close()
    logger.info("ARQ Worker stopped")


async def process_trade_opened(ctx: dict[str, Any], trade_id_str: str) -> dict[str, Any]:
    """Post-ingest enrichment for opened trades and omnichannel fanout."""
    trade_id = UUID(trade_id_str)
    async with AsyncSessionLocal() as db:
        trade = await db.get(Trade, trade_id)
        if not trade:
            return {"status": "not_found", "trade_id": trade_id_str}

        updated = False
        if trade.market_regime is None:
            candles = (
                await db.execute(
                    select(TradeCandle)
                    .where(
                        TradeCandle.trade_id == trade.id,
                        TradeCandle.bar_phase == "PRE_ENTRY",
                    )
                    .order_by(TradeCandle.bar_time.asc())
                )
            ).scalars().all()
            if candles:
                pre_quant = analyze_pre_entry_candles(
                    candles=candles,
                    entry_price=trade.actual_entry_price,
                    initial_sl=trade.initial_sl,
                    open_time=ensure_utc(trade.open_time),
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
                updated = True

        if trade.news_proximity is None:
            trade.news_proximity = await evaluate_trade_news_proximity(
                db=db,
                symbol=trade.symbol,
                open_time=ensure_utc(trade.open_time),
                close_time=ensure_utc(trade.close_time),
            )
            updated = True

        if updated:
            await db.commit()

        pref_stmt = select(NotificationPreference).where(
            NotificationPreference.user_id == trade.user_id
        )
        pref = (await db.execute(pref_stmt)).scalar_one_or_none()
        channels = pref.trade_qna_channels if pref else ["TELEGRAM", "WEB"]

    await redis_manager.publish_user_event(
        str(trade.user_id),
        "trade.enriched",
        {
            "trade_id": str(trade.id),
            "symbol": trade.symbol,
            "direction": trade.direction,
            "status": trade.status,
            "market_regime": trade.market_regime,
            "news_proximity": trade.news_proximity,
            "channels": channels,
        },
    )
    return {"status": "ok", "trade_id": trade_id_str}


async def process_trade_closed(ctx: dict[str, Any], trade_id_str: str) -> dict[str, Any]:
    """Update DNA tracked trade count and emit post-close summary sync."""
    trade_id = UUID(trade_id_str)
    async with AsyncSessionLocal() as db:
        trade = await db.get(Trade, trade_id)
        if not trade:
            return {"status": "not_found", "trade_id": trade_id_str}

        closed_count_stmt = select(func.count(Trade.id)).where(
            Trade.user_id == trade.user_id,
            Trade.status == "CLOSED",
        )
        closed_count = int((await db.execute(closed_count_stmt)).scalar() or 0)

        dna_stmt = select(TraderDnaProfile).where(TraderDnaProfile.user_id == trade.user_id)
        dna = (await db.execute(dna_stmt)).scalar_one_or_none()
        if dna is not None:
            dna.total_tracked_trades = closed_count
            if closed_count >= 100:
                dna.calibration_stage = 3
                dna.calibration_progress_pct = Decimal("100.00")
            elif closed_count >= 30:
                dna.calibration_stage = 2
                dna.calibration_progress_pct = Decimal(
                    str(round(min(100.0, 30.0 + ((closed_count - 30) / 70.0) * 70.0), 2))
                )
            elif closed_count >= 1:
                dna.calibration_stage = 1
                dna.calibration_progress_pct = Decimal(
                    str(round((closed_count / 30.0) * 30.0, 2))
                )
            dna.last_recalibrated_at = datetime.now(timezone.utc)
            await db.commit()

    await redis_manager.publish_user_event(
        str(trade.user_id),
        "trade.closed_processed",
        {
            "trade_id": str(trade.id),
            "closed_count": closed_count,
            "rr_realized": float(trade.rr_realized) if trade.rr_realized is not None else None,
        },
    )
    return {"status": "ok", "trade_id": trade_id_str, "closed_count": closed_count}


async def request_post_exit_bars(
    ctx: dict[str, Any],
    trade_id_str: str,
    window_type: str = "FIXED_30M",
) -> dict[str, Any]:
    """Queue a FETCH_POST_EXIT_BARS command into ea_command_queue for the EA Bridge."""
    trade_id = UUID(trade_id_str)
    normalized_window = window_type.strip().upper()[:24]
    async with AsyncSessionLocal() as db:
        trade = await db.get(Trade, trade_id)
        if not trade:
            return {"status": "not_found", "trade_id": trade_id_str}

        bars_count = 15 if normalized_window == "FIXED_30M" else 25
        timeframe = trade.entry_tf or "M15"
        close_dt = ensure_utc(trade.close_time) or datetime.now(timezone.utc)

        cmd = EaCommandQueue(
            account_id=trade.account_id,
            command_type="FETCH_POST_EXIT_BARS",
            payload={
                "trade_id": str(trade.id),
                "broker_ticket": trade.broker_ticket,
                "symbol": trade.symbol,
                "timeframe": timeframe,
                "window_type": normalized_window,
                "bars_count": bars_count,
                "close_time_iso": close_dt.isoformat(),
            },
            status="PENDING",
        )
        db.add(cmd)
        await db.commit()
        await db.refresh(cmd)

    await redis_manager.publish_user_event(
        str(trade.user_id),
        "command.queued",
        {
            "command_id": str(cmd.id),
            "command_type": "FETCH_POST_EXIT_BARS",
            "trade_id": str(trade.id),
            "window_type": normalized_window,
        },
    )
    return {"status": "queued", "command_id": str(cmd.id), "window_type": normalized_window}


async def sync_economic_calendar_job(ctx: dict[str, Any]) -> dict[str, Any]:
    """Scheduled 6-hour ForexFactory economic calendar sync."""
    async with AsyncSessionLocal() as db:
        result = await sync_economic_calendar(db)
        await db.commit()
    return result


async def index_trade_media(ctx: dict[str, Any], media_id_str: str) -> dict[str, Any]:
    """Generate fresh signed URL metadata for uploaded EA screenshot/voice media."""
    media_id = UUID(media_id_str)
    async with AsyncSessionLocal() as db:
        media = await db.get(TradeMedia, media_id)
        if not media:
            return {"status": "not_found", "media_id": media_id_str}

        signed_url = await storage_client.create_signed_url(media.storage_path)
        media.public_signed_meta = {
            "bucket": get_settings().SUPABASE_STORAGE_BUCKET,
            "indexed_at": datetime.now(timezone.utc).isoformat(),
            "has_signed_url": bool(signed_url),
        }
        await db.commit()

    return {"status": "ok", "media_id": media_id_str, "signed": bool(signed_url)}


class WorkerSettings:
    functions = [
        process_trade_opened,
        process_trade_closed,
        request_post_exit_bars,
        sync_economic_calendar_job,
        index_trade_media,
    ]
    cron_jobs = [cron(sync_economic_calendar_job, hour={0, 6, 12, 18}, minute=5)]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = build_arq_redis_settings(get_settings().REDIS_URL)
    max_jobs = 20
    job_timeout = 120