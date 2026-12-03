from __future__ import annotations

import gc
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from arq import cron
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import AsyncSessionLocal
from app.core.redis import build_arq_redis_settings, redis_manager
from app.models import (
    EaCommandQueue,
    EconomicEvent,
    NotificationPreference,
    Trade,
    TradeCandle,
    TradeMedia,
    User,
)
from app.services.cold_start import refresh_dna_calibration_stage
from app.services.economic_calendar import (
    evaluate_trade_news_proximity,
    extract_symbol_currencies,
    sync_economic_calendar,
)
from app.services.gamification import evaluate_and_apply_trade_gamification
from app.services.gemini_ai import GeminiService
from app.services.notification_hub import NotificationDispatcher
from app.services.quant_engine import analyze_pre_entry_candles, ensure_utc
from app.services.storage import storage_client

logger = logging.getLogger(__name__)


async def startup(ctx: dict[str, Any]) -> None:
    await redis_manager.connect()
    ctx["redis_manager"] = redis_manager
    logger.info("ARQ Worker started (Low-RAM VPS Profile)")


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
                    from decimal import Decimal

                    trade.atr_entry = Decimal(str(pre_quant["atr_entry"]))
                if pre_quant["atr_avg"] is not None:
                    from decimal import Decimal

                    trade.atr_avg = Decimal(str(pre_quant["atr_avg"]))
                if pre_quant["volatility_percentile"] is not None:
                    from decimal import Decimal

                    trade.volatility_percentile = Decimal(str(pre_quant["volatility_percentile"]))
                if trade.stop_to_atr_ratio is None and pre_quant["stop_to_atr_ratio"] is not None:
                    from decimal import Decimal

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
    """Recalculate DNA stage and Process Discipline Score on closed trade."""
    trade_id = UUID(trade_id_str)
    async with AsyncSessionLocal() as db:
        trade = await db.get(Trade, trade_id)
        if not trade:
            return {"status": "not_found", "trade_id": trade_id_str}

        await evaluate_and_apply_trade_gamification(db, trade.id)
        dna_snap = await refresh_dna_calibration_stage(db, trade.user_id)
        closed_count = int(dna_snap.get("total_tracked_trades") or 0)
        await db.commit()

    await redis_manager.publish_user_event(
        str(trade.user_id),
        "trade.closed_processed",
        {
            "trade_id": str(trade.id),
            "closed_count": closed_count,
            "rr_realized": float(trade.rr_realized) if trade.rr_realized is not None else None,
            "discipline_score": trade.discipline_score,
        },
    )
    gc.collect()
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
    gc.collect()
    return result


async def run_daily_debrief_cron(ctx: dict[str, Any]) -> dict[str, Any]:
    """Generate automated end-of-day AI debriefs when GEMINI_API_KEY is configured."""
    cfg = get_settings()
    if not cfg.GEMINI_API_KEY:
        return {"skipped": "gemini_unconfigured"}

    gemini = GeminiService(settings=cfg)
    generated = 0
    dispatcher = NotificationDispatcher(redis_manager)
    async with AsyncSessionLocal() as db:
        users = (await db.execute(select(User).where(User.is_active.is_(True)))).scalars().all()
        for user in users:
            try:
                res = await gemini.generate_debrief(db, user, period_days=1, channel="WORKER")
                generated += 1
                await dispatcher.dispatch_risk_event(
                    db=db,
                    user_id=user.id,
                    event_type="debrief.ready",
                    payload={
                        "period_type": "DAILY",
                        "biggest_leak_title": res.get("biggest_leak_title"),
                    },
                )
            except Exception as exc:
                logger.warning("Daily debrief failed for user %s: %s", user.id, exc)
    gc.collect()
    return {"period": "DAILY", "generated": generated}


async def run_weekly_debrief_cron(ctx: dict[str, Any]) -> dict[str, Any]:
    """Generate automated weekly AI debriefs & boss-fight quests."""
    cfg = get_settings()
    if not cfg.GEMINI_API_KEY:
        return {"skipped": "gemini_unconfigured"}

    gemini = GeminiService(settings=cfg)
    generated = 0
    dispatcher = NotificationDispatcher(redis_manager)
    async with AsyncSessionLocal() as db:
        users = (await db.execute(select(User).where(User.is_active.is_(True)))).scalars().all()
        for user in users:
            try:
                res = await gemini.generate_debrief(db, user, period_days=7, channel="WORKER")
                generated += 1
                await dispatcher.dispatch_risk_event(
                    db=db,
                    user_id=user.id,
                    event_type="debrief.ready",
                    payload={
                        "period_type": "WEEKLY",
                        "biggest_leak_title": res.get("biggest_leak_title"),
                    },
                )
            except Exception as exc:
                logger.warning("Weekly debrief failed for user %s: %s", user.id, exc)
    gc.collect()
    return {"period": "WEEKLY", "generated": generated}


async def dispatch_pre_news_alerts_job(ctx: dict[str, Any]) -> dict[str, Any]:
    """Send proactive 5-35 min pre-news alerts via Inbox, WebSocket, Telegram & FCM with Redis 24h dedup."""
    rm = ctx.get("redis_manager") or redis_manager
    now = datetime.now(timezone.utc)
    window_start = now + timedelta(minutes=5)
    window_end = now + timedelta(minutes=35)

    sent_count = 0
    events_matched = 0
    dispatcher = NotificationDispatcher(rm)

    async with AsyncSessionLocal() as db:
        events = (
            await db.execute(
                select(EconomicEvent)
                .where(
                    EconomicEvent.impact.in_(["HIGH", "MEDIUM"]),
                    EconomicEvent.event_time >= window_start,
                    EconomicEvent.event_time <= window_end,
                )
                .order_by(EconomicEvent.event_time.asc())
            )
        ).scalars().all()
        events_matched = len(events)
        if not events:
            return {"events_matched": 0, "alerts_sent": 0}

        users = (
            await db.execute(select(User).where(User.is_active.is_(True)))
        ).scalars().all()

        for user in users:
            recent_symbols = (
                await db.execute(
                    select(Trade.symbol)
                    .where(Trade.user_id == user.id)
                    .order_by(Trade.created_at.desc())
                    .limit(30)
                )
            ).scalars().all()
            user_currencies: set[str] = {"USD", "EUR"}
            for sym in recent_symbols:
                user_currencies.update(extract_symbol_currencies(sym))

            for ev in events:
                ccy = (ev.currency or "").strip().upper()
                if ccy not in user_currencies:
                    continue

                dedup_key = f"news_alert_sent:{user.id}:{ev.id}"
                try:
                    already = await rm.client.get(dedup_key)
                except Exception:
                    already = None
                if already:
                    continue

                try:
                    await rm.client.set(dedup_key, "1", ex=86400)
                except Exception:
                    pass

                ev_dt = ensure_utc(ev.event_time) or now
                mins_away = max(1, round((ev_dt - now).total_seconds() / 60.0))
                await dispatcher.dispatch_risk_event(
                    db=db,
                    user_id=user.id,
                    event_type="news.upcoming",
                    payload={
                        "event_id": str(ev.id),
                        "currency": ccy,
                        "impact": ev.impact,
                        "title": ev.title,
                        "forecast": ev.forecast,
                        "previous": ev.previous,
                        "event_time": ev_dt.isoformat(),
                        "minutes_away": mins_away,
                    },
                )
                sent_count += 1

    gc.collect()
    return {"events_matched": events_matched, "alerts_sent": sent_count}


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

    gc.collect()
    return {"status": "ok", "media_id": media_id_str, "signed": bool(signed_url)}


class WorkerSettings:
    functions = [
        process_trade_opened,
        process_trade_closed,
        request_post_exit_bars,
        sync_economic_calendar_job,
        dispatch_pre_news_alerts_job,
        run_daily_debrief_cron,
        run_weekly_debrief_cron,
        index_trade_media,
    ]
    cron_jobs = [
        cron(sync_economic_calendar_job, hour={0, 6, 12, 18}, minute=5),
        cron(
            dispatch_pre_news_alerts_job,
            minute={0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55},
        ),
        cron(run_daily_debrief_cron, hour={21}, minute=15),
        cron(run_weekly_debrief_cron, weekday={6}, hour={19}, minute=0),
    ]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = build_arq_redis_settings(get_settings().REDIS_URL)
    max_jobs = 5
    keep_result = 60
    poll_delay = 1.0
    job_timeout = 120
