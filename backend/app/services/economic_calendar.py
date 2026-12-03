from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping, Sequence

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics import EconomicEvent
from app.services.quant_engine import compute_backtest_stats, ensure_utc, extract_field, is_closed_trade

logger = logging.getLogger(__name__)

FOREX_FACTORY_FEEDS: tuple[str, ...] = (
    "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
    "https://nfs.faireconomy.media/ff_calendar_nextweek.json",
)

KNOWN_CURRENCIES: frozenset[str] = frozenset({"USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "NZD", "CNY"})

SYMBOL_CURRENCY_MAP: dict[str, set[str]] = {
    "XAU": {"USD"},
    "GOLD": {"USD"},
    "XAG": {"USD"},
    "SILVER": {"USD"},
    "US30": {"USD"},
    "DJ30": {"USD"},
    "NAS100": {"USD"},
    "USTEC": {"USD"},
    "NDX": {"USD"},
    "US500": {"USD"},
    "SPX": {"USD"},
    "SP500": {"USD"},
    "USOIL": {"USD"},
    "WTI": {"USD"},
    "UKOIL": {"USD", "GBP"},
    "BRENT": {"USD"},
    "BTC": {"USD"},
    "ETH": {"USD"},
    "SOL": {"USD"},
    "DAX": {"EUR"},
    "GER40": {"EUR"},
    "GER30": {"EUR"},
    "DE40": {"EUR"},
    "EU50": {"EUR"},
    "UK100": {"GBP"},
    "FTSE": {"GBP"},
    "JP225": {"JPY"},
    "NIKKEI": {"JPY"},
    "AU200": {"AUD"},
    "HK50": {"CNY", "USD"},
}


def extract_symbol_currencies(symbol: str) -> set[str]:
    clean = re.sub(r"[^A-Z0-9]", "", (symbol or "").upper())
    if not clean:
        return {"USD"}

    matched: set[str] = set()
    for token, ccys in SYMBOL_CURRENCY_MAP.items():
        if token in clean:
            matched.update(ccys)

    if len(clean) >= 6:
        base = clean[:3]
        quote = clean[3:6]
        if base in KNOWN_CURRENCIES:
            matched.add(base)
        if quote in KNOWN_CURRENCIES:
            matched.add(quote)

    for ccy in KNOWN_CURRENCIES:
        if ccy in clean:
            matched.add(ccy)

    return matched or {"USD"}


def _parse_event_datetime(raw_date: Any) -> datetime | None:
    if not isinstance(raw_date, str) or not raw_date.strip():
        return None
    text = raw_date.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return ensure_utc(parsed)


def _normalize_impact(raw_impact: Any) -> str | None:
    text = str(raw_impact or "").strip().upper()
    if text == "HIGH":
        return "HIGH"
    if text == "MEDIUM":
        return "MEDIUM"
    return None


async def sync_economic_calendar(
    db: AsyncSession,
    feeds: Sequence[str] | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any]:
    target_feeds = tuple(feeds) if feeds is not None else FOREX_FACTORY_FEEDS
    rows_by_key: dict[tuple[datetime, str, str], dict[str, Any]] = {}
    skipped_low_impact = 0
    feed_errors: list[str] = []

    owns_client = client is None
    active_client = client or httpx.AsyncClient(timeout=15.0, trust_env=False)
    try:
        for url in target_feeds:
            try:
                resp = await active_client.get(url)
                resp.raise_for_status()
                payload = resp.json()
            except Exception as exc:
                logger.warning("Economic calendar fetch failed for %s: %s", url, exc)
                feed_errors.append(f"{url}: {exc}")
                continue

            if not isinstance(payload, list):
                continue

            for item in payload:
                if not isinstance(item, Mapping):
                    continue
                impact = _normalize_impact(item.get("impact"))
                if impact is None:
                    skipped_low_impact += 1
                    continue
                event_time = _parse_event_datetime(item.get("date"))
                currency = str(item.get("country") or item.get("currency") or "").strip().upper()[:8]
                title = str(item.get("title") or "").strip()[:240]
                if event_time is None or not currency or not title:
                    continue

                forecast = str(item.get("forecast") or "").strip()[:64] or None
                previous = str(item.get("previous") or "").strip()[:64] or None
                actual = str(item.get("actual") or "").strip()[:64] or None

                key = (event_time, currency, title)
                rows_by_key[key] = {
                    "event_time": event_time,
                    "currency": currency,
                    "impact": impact,
                    "title": title,
                    "forecast": forecast,
                    "previous": previous,
                    "actual": actual,
                    "source": "forexfactory",
                }
    finally:
        if owns_client:
            await active_client.aclose()

    rows = list(rows_by_key.values())
    if rows:
        bind = db.get_bind()
        dialect_name = bind.dialect.name if bind is not None else "postgresql"
        if dialect_name == "postgresql":
            stmt = pg_insert(EconomicEvent).values(rows)
            stmt = stmt.on_conflict_do_update(
                index_elements=["event_time", "currency", "title"],
                set_={
                    "impact": stmt.excluded.impact,
                    "forecast": stmt.excluded.forecast,
                    "previous": stmt.excluded.previous,
                    "actual": stmt.excluded.actual,
                    "source": stmt.excluded.source,
                },
            )
            await db.execute(stmt)
        else:
            stmt_sq = sqlite_insert(EconomicEvent).values(rows)
            stmt_sq = stmt_sq.on_conflict_do_update(
                index_elements=["event_time", "currency", "title"],
                set_={
                    "impact": stmt_sq.excluded.impact,
                    "forecast": stmt_sq.excluded.forecast,
                    "previous": stmt_sq.excluded.previous,
                    "actual": stmt_sq.excluded.actual,
                    "source": stmt_sq.excluded.source,
                },
            )
            await db.execute(stmt_sq)
        await db.flush()

    return {
        "synced_count": len(rows),
        "skipped_low_impact": skipped_low_impact,
        "feed_errors": feed_errors,
    }


async def evaluate_trade_news_proximity(
    db: AsyncSession,
    symbol: str,
    open_time: datetime | None,
    close_time: datetime | None = None,
    window_minutes: int = 30,
) -> dict[str, Any]:
    currencies = sorted(extract_symbol_currencies(symbol))
    open_utc = ensure_utc(open_time)
    close_utc = ensure_utc(close_time)
    ref_times = [dt for dt in (open_utc, close_utc) if dt is not None]
    if not ref_times:
        return {
            "is_news_trade": False,
            "currencies": currencies,
            "nearest_event_title": None,
            "nearest_event_currency": None,
            "nearest_event_impact": None,
            "nearest_event_time": None,
            "minutes_from_open": None,
            "abs_minutes_to_event": None,
            "open_within_window": False,
            "close_within_window": False,
            "events_in_window": [],
        }

    search_start = min(ref_times) - timedelta(hours=2)
    search_end = max(ref_times) + timedelta(hours=2)

    stmt = (
        select(EconomicEvent)
        .where(
            EconomicEvent.currency.in_(currencies),
            EconomicEvent.impact.in_(["HIGH", "MEDIUM"]),
            EconomicEvent.event_time >= search_start,
            EconomicEvent.event_time <= search_end,
        )
        .order_by(EconomicEvent.event_time.asc())
    )
    events = (await db.execute(stmt)).scalars().all()

    nearest_event: EconomicEvent | None = None
    nearest_abs_min: float | None = None
    nearest_minutes_from_open: float | None = None
    open_within_window = False
    close_within_window = False
    events_in_window: list[dict[str, Any]] = []

    for ev in events:
        ev_time = ensure_utc(ev.event_time)
        if ev_time is None:
            continue
        open_delta_min = (
            (ev_time - open_utc).total_seconds() / 60.0 if open_utc is not None else None
        )
        close_delta_min = (
            (ev_time - close_utc).total_seconds() / 60.0 if close_utc is not None else None
        )

        candidates = [abs(d) for d in (open_delta_min, close_delta_min) if d is not None]
        if not candidates:
            continue
        min_abs = min(candidates)

        if open_delta_min is not None and abs(open_delta_min) <= window_minutes:
            open_within_window = True
        if close_delta_min is not None and abs(close_delta_min) <= window_minutes:
            close_within_window = True

        if min_abs <= window_minutes:
            events_in_window.append(
                {
                    "id": str(ev.id),
                    "title": ev.title,
                    "currency": ev.currency,
                    "impact": ev.impact,
                    "event_time": ev_time.isoformat(),
                    "minutes_from_open": round(open_delta_min, 2) if open_delta_min is not None else None,
                    "abs_minutes_to_event": round(min_abs, 2),
                }
            )

        if nearest_abs_min is None or min_abs < nearest_abs_min:
            nearest_abs_min = min_abs
            nearest_event = ev
            nearest_minutes_from_open = open_delta_min

    return {
        "is_news_trade": open_within_window or close_within_window,
        "currencies": currencies,
        "nearest_event_title": nearest_event.title if nearest_event else None,
        "nearest_event_currency": nearest_event.currency if nearest_event else None,
        "nearest_event_impact": nearest_event.impact if nearest_event else None,
        "nearest_event_time": (
            ensure_utc(nearest_event.event_time).isoformat() if nearest_event else None
        ),
        "minutes_from_open": (
            round(nearest_minutes_from_open, 2) if nearest_minutes_from_open is not None else None
        ),
        "abs_minutes_to_event": round(nearest_abs_min, 2) if nearest_abs_min is not None else None,
        "open_within_window": open_within_window,
        "close_within_window": close_within_window,
        "events_in_window": events_in_window,
    }


def compute_news_vs_normal_stats(
    trades: Sequence[Any],
    source_scope: str = "WEIGHTED",
) -> dict[str, Any]:
    closed = [t for t in trades if is_closed_trade(t)]
    news_trades: list[Any] = []
    normal_trades: list[Any] = []

    for trade in closed:
        prox = extract_field(trade, "news_proximity")
        is_news = isinstance(prox, Mapping) and bool(prox.get("is_news_trade"))
        if is_news:
            news_trades.append(trade)
        else:
            normal_trades.append(trade)

    news_stats = compute_backtest_stats(news_trades, source_scope=source_scope)
    normal_stats = compute_backtest_stats(normal_trades, source_scope=source_scope)

    def _compact(stats: dict[str, Any]) -> dict[str, Any]:
        return {
            "total_trades": stats["total_trades"],
            "win_count": stats["win_count"],
            "loss_count": stats["loss_count"],
            "win_rate_pct": stats["win_rate_pct"],
            "expectancy_r": stats["expectancy_r"],
            "total_r": stats["total_r"],
            "profit_factor": stats["profit_factor"],
            "net_pnl_usd": stats["net_pnl_usd"],
        }

    news_wr = news_stats["win_rate_pct"] or 0.0
    norm_wr = normal_stats["win_rate_pct"] or 0.0
    news_exp = news_stats["expectancy_r"]
    norm_exp = normal_stats["expectancy_r"]

    return {
        "news_days": _compact(news_stats),
        "normal_days": _compact(normal_stats),
        "delta_win_rate_pct": round(news_wr - norm_wr, 2),
        "delta_expectancy_r": (
            round(news_exp - norm_exp, 4) if news_exp is not None and norm_exp is not None else None
        ),
    }
