from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.responses import api_success
from app.models.analytics import EconomicEvent
from app.models.user import User
from app.services.economic_calendar import sync_economic_calendar
from app.services.quant_engine import ensure_utc

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("/events")
async def list_economic_events(
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    impact: str | None = Query(default=None),
    currency: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _ = current_user
    now = datetime.now(timezone.utc)
    start_utc = ensure_utc(start_date) or (now - timedelta(days=1))
    end_utc = ensure_utc(end_date) or (now + timedelta(days=7))

    stmt = select(EconomicEvent).where(
        EconomicEvent.event_time >= start_utc,
        EconomicEvent.event_time <= end_utc,
    )
    if impact and impact.upper() in {"HIGH", "MEDIUM"}:
        stmt = stmt.where(EconomicEvent.impact == impact.upper())
    if currency and currency.strip() and currency.upper() != "ALL":
        stmt = stmt.where(EconomicEvent.currency == currency.strip().upper())

    stmt = stmt.order_by(EconomicEvent.event_time.asc()).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()

    items = [
        {
            "id": str(ev.id),
            "event_time": ensure_utc(ev.event_time).isoformat() if ev.event_time else None,
            "currency": ev.currency,
            "impact": ev.impact,
            "title": ev.title,
            "forecast": ev.forecast,
            "previous": ev.previous,
            "actual": ev.actual,
            "source": ev.source,
        }
        for ev in rows
    ]
    return api_success({"items": items, "total": len(items)})


@router.post("/sync")
async def trigger_calendar_sync(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _ = current_user
    result = await sync_economic_calendar(db)
    await db.commit()
    return api_success(result)
