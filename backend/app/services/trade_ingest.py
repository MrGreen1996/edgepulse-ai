from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.trading import Trade, TradeCandle
from app.schemas.ea import CandleBarIn


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def detect_session(dt: datetime | None) -> str:
    if dt is None:
        return "LONDON"
    hour = ensure_utc(dt).hour
    if 7 <= hour < 12:
        return "LONDON"
    if 12 <= hour < 16:
        return "OVERLAP"
    if 16 <= hour < 21:
        return "NY"
    return "ASIA"


def get_pip_size(symbol: str) -> Decimal:
    upper = symbol.upper()
    if "JPY" in upper:
        return Decimal("0.01")
    if "XAU" in upper or "GOLD" in upper:
        return Decimal("0.1")
    if "XAG" in upper or "SILVER" in upper:
        return Decimal("0.01")
    for idx in ("US30", "NAS100", "USTEC", "US500", "SPX", "DAX", "GER", "BTC", "ETH"):
        if idx in upper:
            return Decimal("1.0")
    return Decimal("0.0001")


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def classify_intervention(
    direction: str,
    actual_entry: Decimal | None,
    old_sl: Decimal | None,
    new_sl: Decimal | None,
    old_tp: Decimal | None,
    new_tp: Decimal | None,
    closed_volume: Decimal | None,
    hint: str | None = None,
) -> str:
    if closed_volume is not None and closed_volume > 0:
        return "PARTIAL_CLOSE"

    norm_old_sl = None if old_sl is None or old_sl == 0 else old_sl
    norm_new_sl = None if new_sl is None or new_sl == 0 else new_sl

    if norm_old_sl != norm_new_sl:
        if norm_new_sl is None and norm_old_sl is not None:
            return "SL_WIDENED"
        if norm_old_sl is None and norm_new_sl is not None:
            return "SL_TIGHTENED"
        if norm_old_sl is not None and norm_new_sl is not None:
            if direction == "BUY":
                if norm_new_sl < norm_old_sl:
                    return "SL_WIDENED"
                if actual_entry is not None and norm_old_sl < actual_entry <= norm_new_sl:
                    return "EARLY_BE"
                return "SL_TIGHTENED"
            else:
                if norm_new_sl > norm_old_sl:
                    return "SL_WIDENED"
                if actual_entry is not None and norm_old_sl > actual_entry >= norm_new_sl:
                    return "EARLY_BE"
                return "SL_TIGHTENED"

    norm_old_tp = None if old_tp is None or old_tp == 0 else old_tp
    norm_new_tp = None if new_tp is None or new_tp == 0 else new_tp
    if norm_old_tp != norm_new_tp:
        return "TP_MODIFIED"

    if hint in {
        "SL_WIDENED",
        "SL_TIGHTENED",
        "EARLY_BE",
        "TP_MODIFIED",
        "PARTIAL_CLOSE",
        "MANUAL_EARLY_EXIT",
    }:
        return hint
    return "MANUAL_EARLY_EXIT"


def compute_r_at_price(
    direction: str,
    entry_price: Decimal | None,
    initial_sl: Decimal | None,
    current_price: Decimal | None,
) -> Decimal | None:
    if (
        entry_price is None
        or initial_sl is None
        or initial_sl == 0
        or current_price is None
    ):
        return None
    risk = abs(entry_price - initial_sl)
    if risk <= 0:
        return None
    move = (current_price - entry_price) if direction == "BUY" else (entry_price - current_price)
    return _q4(move / risk)


def compute_close_metrics(
    trade: Trade,
    exit_price: Decimal,
    net_pnl: Decimal,
    mfe_pips: Decimal | None,
    mae_pips: Decimal | None,
    mfe_price_distance: Decimal | None,
    mae_price_distance: Decimal | None,
    account_balance: Decimal | None,
) -> dict[str, Any]:
    pip_size = get_pip_size(trade.symbol)
    entry = trade.actual_entry_price
    init_sl = trade.initial_sl if trade.initial_sl and trade.initial_sl != 0 else None
    init_tp = trade.initial_tp if trade.initial_tp and trade.initial_tp != 0 else None

    risk_price = abs(entry - init_sl) if (entry is not None and init_sl is not None) else None
    if risk_price is not None and risk_price <= 0:
        risk_price = None

    rr_planned = trade.rr_planned
    if rr_planned is None and entry is not None and init_tp is not None and risk_price:
        rr_planned = _q4(abs(init_tp - entry) / risk_price)

    rr_realized: Decimal | None = None
    if trade.risk_amount_usd is not None and trade.risk_amount_usd > 0:
        rr_realized = _q4(net_pnl / trade.risk_amount_usd)
    elif entry is not None and risk_price:
        signed_move = (exit_price - entry) if trade.direction == "BUY" else (entry - exit_price)
        rr_realized = _q4(signed_move / risk_price)
    elif account_balance is not None and account_balance > 0:
        fallback_risk_usd = account_balance * Decimal("0.01")
        rr_realized = _q4(net_pnl / fallback_risk_usd)

    mfe_dist = mfe_price_distance
    if mfe_dist is None and mfe_pips is not None:
        mfe_dist = mfe_pips * pip_size

    mae_dist = mae_price_distance
    if mae_dist is None and mae_pips is not None:
        mae_dist = mae_pips * pip_size

    resolved_mfe_pips = mfe_pips
    if resolved_mfe_pips is None and mfe_dist is not None and pip_size > 0:
        resolved_mfe_pips = _q4(mfe_dist / pip_size)

    resolved_mae_pips = mae_pips
    if resolved_mae_pips is None and mae_dist is not None and pip_size > 0:
        resolved_mae_pips = _q4(mae_dist / pip_size)

    mfe_r: Decimal | None = None
    mae_r: Decimal | None = None
    rr_max_potential: Decimal | None = None
    if risk_price:
        if mfe_dist is not None:
            mfe_r = _q4(mfe_dist / risk_price)
            rr_max_potential = mfe_r
        if mae_dist is not None:
            mae_r = _q4(mae_dist / risk_price)

    entry_eff: Decimal | None = None
    exit_eff: Decimal | None = None
    if mfe_dist is not None and mae_dist is not None and (mfe_dist + mae_dist) > 0:
        raw_entry = (Decimal("1") - (mae_dist / (mfe_dist + mae_dist))) * Decimal("100")
        entry_eff = _q2(max(Decimal("0"), min(Decimal("100"), raw_entry)))

    if entry is not None and mfe_dist is not None and mfe_dist > 0 and net_pnl > 0:
        realized_dist = (exit_price - entry) if trade.direction == "BUY" else (entry - exit_price)
        if realized_dist > 0:
            raw_exit = (realized_dist / mfe_dist) * Decimal("100")
            exit_eff = _q2(max(Decimal("0"), min(Decimal("100"), raw_exit)))

    return {
        "rr_planned": rr_planned,
        "rr_realized": rr_realized,
        "rr_max_potential": rr_max_potential,
        "mfe_pips": resolved_mfe_pips,
        "mae_pips": resolved_mae_pips,
        "mfe_r": mfe_r,
        "mae_r": mae_r,
        "entry_efficiency_pct": entry_eff,
        "exit_efficiency_pct": exit_eff,
    }


async def bulk_insert_candles(
    db: AsyncSession,
    trade_id: UUID,
    bar_phase: str,
    bars: list[CandleBarIn],
) -> int:
    if not bars:
        return 0
    rows = [
        {
            "trade_id": trade_id,
            "timeframe": b.timeframe,
            "bar_phase": bar_phase,
            "bar_time": ensure_utc(b.bar_time),
            "open": b.open,
            "high": b.high,
            "low": b.low,
            "close": b.close,
            "tick_volume": b.tick_volume,
        }
        for b in bars
    ]
    bind = db.get_bind()
    dialect_name = bind.dialect.name if bind is not None else "postgresql"
    if dialect_name == "postgresql":
        stmt = (
            pg_insert(TradeCandle)
            .values(rows)
            .on_conflict_do_nothing(constraint="uq_trade_candles_unique_bar")
        )
    else:
        stmt = (
            sqlite_insert(TradeCandle)
            .values(rows)
            .on_conflict_do_nothing(
                index_elements=["trade_id", "timeframe", "bar_phase", "bar_time"]
            )
        )
    await db.execute(stmt)
    return len(rows)
