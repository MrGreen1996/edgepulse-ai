import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import AsyncSessionLocal
from app.core.redis import build_arq_redis_settings, redis_manager
from app.models import (
    NotificationPreference,
    Trade,
    TradeMedia,
    TraderDnaProfile,
)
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
    functions = [process_trade_opened, process_trade_closed, index_trade_media]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = build_arq_redis_settings(get_settings().REDIS_URL)
    max_jobs = 20
    job_timeout = 120
