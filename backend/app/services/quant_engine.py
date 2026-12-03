from __future__ import annotations

import math
import statistics
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Mapping, Sequence


CLOSED_TRADE_STATUSES: frozenset[str] = frozenset(
    {"CLOSED", "CLOSED_BY_SL", "CLOSED_BY_TP", "MANUAL_CLOSE", "PARTIAL_CLOSE"}
)

SOURCE_SCOPES: frozenset[str] = frozenset(
    {"WEIGHTED", "LIVE_ONLY", "HISTORY_ONLY", "ALL_UNWEIGHTED"}
)

DAY_NAMES: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
SESSION_ORDER: tuple[str, ...] = ("ASIA", "LONDON", "OVERLAP", "NY")


def compute_effective_trade_weight(trade: Any, source_scope: str = "WEIGHTED") -> float:
    scope = str(source_scope or "WEIGHTED").strip().upper()
    data_source = str(extract_field(trade, "data_source", "LIVE_EA") or "LIVE_EA").upper()
    is_history = bool(extract_field(trade, "is_imported_history")) or data_source.startswith("MT_HISTORY")

    if scope == "LIVE_ONLY":
        return 0.0 if is_history else 1.0
    if scope == "HISTORY_ONLY":
        return 1.0 if is_history else 0.0
    if scope == "ALL_UNWEIGHTED":
        return 1.0

    raw_weight = to_float(extract_field(trade, "analytics_weight"))
    if raw_weight is None:
        return 0.35 if is_history else 1.0
    return max(0.0, min(1.0, raw_weight))


def _weighted_mean_pairs(pairs: Sequence[tuple[float, float]]) -> float | None:
    den = sum(w for _, w in pairs if w > 0)
    if den <= 0:
        return None
    return sum(v * w for v, w in pairs if w > 0) / den


def ensure_utc(dt: datetime | str | None) -> datetime | None:
    if dt is None:
        return None
    if isinstance(dt, str):
        text = dt.strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def detect_session_utc(dt: datetime | None) -> str:
    utc_dt = ensure_utc(dt)
    if utc_dt is None:
        return "LONDON"
    hour = utc_dt.hour
    if 7 <= hour < 12:
        return "LONDON"
    if 12 <= hour < 16:
        return "OVERLAP"
    if 16 <= hour < 21:
        return "NY"
    return "ASIA"


def to_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(out):
        return None
    return out


def clean_float(value: float | None, digits: int = 4) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    rounded = round(value, digits)
    return 0.0 if rounded == 0.0 else rounded


def extract_field(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    try:
        from sqlalchemy import inspect as sa_inspect
        from sqlalchemy.exc import NoInspectionAvailable

        try:
            insp = sa_inspect(obj)
            if name in insp.unloaded:
                return default
        except NoInspectionAvailable:
            pass
    except ImportError:
        pass
    return getattr(obj, name, default)


def percentile(values: Sequence[float], pct: float) -> float | None:
    finite = sorted(v for v in values if v is not None and math.isfinite(v))
    if not finite:
        return None
    if len(finite) == 1:
        return finite[0]
    clipped = max(0.0, min(100.0, pct))
    pos = (len(finite) - 1) * (clipped / 100.0)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return finite[lo]
    weight = pos - lo
    return finite[lo] * (1.0 - weight) + finite[hi] * weight


def percentile_rank(values: Sequence[float], target: float) -> float:
    finite = [v for v in values if v is not None and math.isfinite(v)]
    if not finite:
        return 50.0
    below_or_equal = sum(1 for v in finite if v <= target)
    return round((below_or_equal / len(finite)) * 100.0, 2)


def is_closed_trade(trade: Any) -> bool:
    status = str(extract_field(trade, "status", "") or "").upper()
    if status in {"OPEN", "PENDING", "CANCELLED", "EXPIRED"}:
        return False
    if status in CLOSED_TRADE_STATUSES:
        return True
    return to_float(extract_field(trade, "net_pnl")) is not None


def resolve_trade_r(trade: Any) -> float | None:
    rr = to_float(extract_field(trade, "rr_realized"))
    if rr is not None:
        return rr
    net_pnl = to_float(extract_field(trade, "net_pnl"))
    risk_usd = to_float(extract_field(trade, "risk_amount_usd"))
    if net_pnl is not None and risk_usd is not None and risk_usd > 0:
        return net_pnl / risk_usd
    entry = to_float(extract_field(trade, "actual_entry_price"))
    exit_price = to_float(extract_field(trade, "exit_price"))
    init_sl = to_float(extract_field(trade, "initial_sl"))
    direction = str(extract_field(trade, "direction", "BUY") or "BUY").upper()
    if entry is not None and exit_price is not None and init_sl is not None and init_sl != 0.0:
        risk_price = abs(entry - init_sl)
        if risk_price > 0:
            move = (exit_price - entry) if direction == "BUY" else (entry - exit_price)
            return move / risk_price
    return None


def compute_three_level_r(
    direction: str,
    actual_entry_price: float | Decimal | None,
    initial_sl: float | Decimal | None,
    initial_tp: float | Decimal | None,
    exit_price: float | Decimal | None = None,
    net_pnl: float | Decimal | None = None,
    initial_risk_usd: float | Decimal | None = None,
    mfe_price_distance: float | Decimal | None = None,
    mae_price_distance: float | Decimal | None = None,
    account_balance: float | Decimal | None = None,
    default_risk_pct: float | Decimal = 0.01,
) -> dict[str, Any]:
    entry = to_float(actual_entry_price)
    sl = to_float(initial_sl)
    if sl == 0.0:
        sl = None
    tp = to_float(initial_tp)
    if tp == 0.0:
        tp = None
    ex = to_float(exit_price)
    pnl = to_float(net_pnl)
    risk_usd = to_float(initial_risk_usd)
    mfe_dist = to_float(mfe_price_distance)
    mae_dist = to_float(mae_price_distance)
    balance = to_float(account_balance)
    def_pct = to_float(default_risk_pct) or 0.01
    side = direction.upper()

    risk_price = abs(entry - sl) if (entry is not None and sl is not None) else None
    if risk_price is not None and risk_price <= 0:
        risk_price = None

    rr_planned: float | None = None
    if entry is not None and tp is not None and risk_price:
        rr_planned = abs(tp - entry) / risk_price

    rr_realized: float | None = None
    if pnl is not None and risk_usd is not None and risk_usd > 0:
        rr_realized = pnl / risk_usd
    elif entry is not None and ex is not None and risk_price:
        signed_move = (ex - entry) if side == "BUY" else (entry - ex)
        rr_realized = signed_move / risk_price
    elif pnl is not None and balance is not None and balance > 0 and def_pct > 0:
        rr_realized = pnl / (balance * def_pct)

    mfe_r: float | None = (mfe_dist / risk_price) if (mfe_dist is not None and risk_price) else None
    mae_r: float | None = (mae_dist / risk_price) if (mae_dist is not None and risk_price) else None
    rr_max_potential = mfe_r

    gap_r: float | None = None
    if rr_max_potential is not None and rr_realized is not None:
        gap_r = rr_max_potential - rr_realized

    early_exit_fear = bool(
        rr_max_potential is not None
        and rr_realized is not None
        and rr_realized > 0
        and gap_r is not None
        and gap_r >= 0.5
        and rr_realized < rr_max_potential * 0.65
    )
    greed_flag = bool(rr_planned is not None and rr_realized is not None and rr_planned > 3.0 and rr_realized < 0.0)

    entry_eff: float | None = None
    if mfe_dist is not None and mae_dist is not None and (mfe_dist + mae_dist) > 0:
        entry_eff = max(0.0, min(100.0, (1.0 - (mae_dist / (mfe_dist + mae_dist))) * 100.0))

    exit_eff: float | None = None
    if entry is not None and ex is not None and mfe_dist is not None and mfe_dist > 0 and (pnl is None or pnl > 0):
        realized_dist = (ex - entry) if side == "BUY" else (entry - ex)
        if realized_dist > 0:
            exit_eff = max(0.0, min(100.0, (realized_dist / mfe_dist) * 100.0))

    return {
        "rr_planned": clean_float(rr_planned, 4),
        "rr_realized": clean_float(rr_realized, 4),
        "rr_max_potential": clean_float(rr_max_potential, 4),
        "mfe_r": clean_float(mfe_r, 4),
        "mae_r": clean_float(mae_r, 4),
        "potential_gap_r": clean_float(gap_r, 4),
        "early_exit_fear": early_exit_fear,
        "greed_flag": greed_flag,
        "entry_efficiency_pct": clean_float(entry_eff, 2),
        "exit_efficiency_pct": clean_float(exit_eff, 2),
    }


def compute_r_gap_diagnostics(trade: Any) -> dict[str, Any]:
    rr_planned = to_float(extract_field(trade, "rr_planned"))
    rr_realized = resolve_trade_r(trade)
    rr_max_potential = to_float(extract_field(trade, "rr_max_potential"))
    if rr_max_potential is None:
        rr_max_potential = to_float(extract_field(trade, "mfe_r"))

    gap_r: float | None = None
    if rr_max_potential is not None and rr_realized is not None:
        gap_r = rr_max_potential - rr_realized

    early_exit_fear = bool(
        rr_max_potential is not None
        and rr_realized is not None
        and rr_realized > 0
        and gap_r is not None
        and gap_r >= 0.5
        and rr_realized < rr_max_potential * 0.65
    )
    greed_flag = bool(rr_planned is not None and rr_realized is not None and rr_planned > 3.0 and rr_realized < 0.0)
    return {
        "rr_planned": clean_float(rr_planned, 4),
        "rr_realized": clean_float(rr_realized, 4),
        "rr_max_potential": clean_float(rr_max_potential, 4),
        "potential_gap_r": clean_float(gap_r, 4),
        "early_exit_fear": early_exit_fear,
        "greed_flag": greed_flag,
    }


def compute_mfe_mae_analytics(
    trades: Sequence[Any],
    source_scope: str = "WEIGHTED",
) -> dict[str, Any]:
    scope = str(source_scope or "WEIGHTED").strip().upper()
    if scope not in SOURCE_SCOPES:
        scope = "WEIGHTED"

    closed_with_weights: list[tuple[Any, float]] = []
    for t in trades:
        if not is_closed_trade(t):
            continue
        w = compute_effective_trade_weight(t, scope)
        if w > 0.0:
            closed_with_weights.append((t, w))

    scatter_points: list[dict[str, Any]] = []
    winner_mae: list[float] = []
    winner_mfe: list[float] = []
    trade_r_mae_mfe: list[tuple[float, float | None, float | None, float]] = []
    live_count = 0
    history_count = 0

    for t, w in closed_with_weights:
        rr = resolve_trade_r(t)
        pnl = to_float(extract_field(t, "net_pnl"))
        mae_r = to_float(extract_field(t, "mae_r"))
        mfe_r = to_float(extract_field(t, "mfe_r"))
        if mfe_r is None:
            mfe_r = to_float(extract_field(t, "rr_max_potential"))

        data_source = str(extract_field(t, "data_source", "LIVE_EA") or "LIVE_EA").upper()
        is_hist = bool(extract_field(t, "is_imported_history")) or data_source.startswith("MT_HISTORY")
        if is_hist:
            history_count += 1
        else:
            live_count += 1
        mfe_precision = str(extract_field(t, "mfe_precision", "NONE" if is_hist else "TICK_EXACT") or "NONE").upper()

        is_winner = (rr is not None and rr > 0) or (rr is None and pnl is not None and pnl > 0)
        if is_winner:
            if mae_r is not None:
                winner_mae.append(abs(mae_r))
            if mfe_r is not None:
                winner_mfe.append(max(0.0, mfe_r))

        if rr is not None:
            trade_r_mae_mfe.append((rr, abs(mae_r) if mae_r is not None else None, mfe_r, w))

        scatter_points.append(
            {
                "trade_id": str(extract_field(t, "id", "")),
                "symbol": str(extract_field(t, "symbol", "")),
                "direction": str(extract_field(t, "direction", "BUY")),
                "status": str(extract_field(t, "status", "CLOSED")),
                "outcome": "WIN" if is_winner else ("LOSS" if (rr or pnl or 0) < 0 else "BE"),
                "mae_r": clean_float(abs(mae_r) if mae_r is not None else None, 4),
                "mfe_r": clean_float(mfe_r, 4),
                "rr_realized": clean_float(rr, 4),
                "net_pnl": clean_float(pnl, 2),
                "entry_efficiency_pct": clean_float(to_float(extract_field(t, "entry_efficiency_pct")), 2),
                "exit_efficiency_pct": clean_float(to_float(extract_field(t, "exit_efficiency_pct")), 2),
                "data_source": data_source,
                "mfe_precision": mfe_precision,
                "analytics_weight": clean_float(w, 4),
            }
        )

    optimal_sl_80 = percentile(winner_mae, 80.0)
    optimal_sl_90 = percentile(winner_mae, 90.0)
    optimal_tp_50 = percentile(winner_mfe, 50.0)
    optimal_tp_75 = percentile(winner_mfe, 75.0)

    baseline_expectancy: float | None = None
    simulated_sl_expectancy: float | None = None
    sl_uplift_pct: float | None = None
    simulated_tp_expectancy: float | None = None
    tp_uplift_pct: float | None = None

    if trade_r_mae_mfe:
        baseline_expectancy = _weighted_mean_pairs([(rr, w) for rr, _mae, _mfe, w in trade_r_mae_mfe])

        if optimal_sl_80 is not None and optimal_sl_80 > 0 and baseline_expectancy is not None:
            sl_k = min(optimal_sl_80, 1.0)
            sim_sl_pairs: list[tuple[float, float]] = []
            for rr, mae_val, _mfe_val, w in trade_r_mae_mfe:
                if rr > 0:
                    if mae_val is not None and mae_val > sl_k:
                        sim_sl_pairs.append((-sl_k, w))
                    else:
                        sim_sl_pairs.append((rr, w))
                elif rr < 0:
                    sim_sl_pairs.append((max(rr, -sl_k), w))
                else:
                    sim_sl_pairs.append((0.0, w))
            simulated_sl_expectancy = _weighted_mean_pairs(sim_sl_pairs)
            if simulated_sl_expectancy is not None:
                denom = max(abs(baseline_expectancy), 0.05)
                sl_uplift_pct = ((simulated_sl_expectancy - baseline_expectancy) / denom) * 100.0

        if optimal_tp_75 is not None and optimal_tp_75 > 0 and baseline_expectancy is not None:
            sim_tp_pairs: list[tuple[float, float]] = []
            for rr, _mae_val, mfe_val, w in trade_r_mae_mfe:
                if mfe_val is not None and mfe_val >= optimal_tp_75:
                    sim_tp_pairs.append((optimal_tp_75, w))
                else:
                    sim_tp_pairs.append((rr, w))
            simulated_tp_expectancy = _weighted_mean_pairs(sim_tp_pairs)
            if simulated_tp_expectancy is not None:
                denom = max(abs(baseline_expectancy), 0.05)
                tp_uplift_pct = ((simulated_tp_expectancy - baseline_expectancy) / denom) * 100.0

    sl_pct_text = clean_float(sl_uplift_pct, 1)
    tp_pct_text = clean_float(tp_uplift_pct, 1)
    sl_val_text = clean_float(optimal_sl_80, 2)
    tp_val_text = clean_float(optimal_tp_75, 2)

    sl_rec_en = (
        f"80% of winning trades never exceeded {sl_val_text:.2f}R MAE; estimated expectancy impact: {sl_pct_text:+.1f}%."
        if sl_val_text is not None and sl_pct_text is not None
        else "Insufficient winning trades with MAE data for optimal stop-loss calibration."
    )
    sl_rec_fa = (
        f"۸۰٪ معاملات برنده بیش از {sl_val_text:.2f}R دراودان نداشته‌اند؛ تغییر امید ریاضی با بهینه‌سازی استاپ: {sl_pct_text:+.1f}٪."
        if sl_val_text is not None and sl_pct_text is not None
        else "برای کالیبراسیون بهینه استاپ‌لاس، دیتای MAE کافی موجود نیست."
    )
    tp_rec_en = (
        f"75th percentile winning MFE reaches {tp_val_text:.2f}R; estimated expectancy impact at {tp_val_text:.2f}R target: {tp_pct_text:+.1f}%."
        if tp_val_text is not None and tp_pct_text is not None
        else "Insufficient winning trades with MFE data for optimal take-profit calibration."
    )
    tp_rec_fa = (
        f"صدک ۷۵ بیشترین سود لحظه‌ای (MFE) در معاملات برنده {tp_val_text:.2f}R است؛ تاثیر بر امید ریاضی: {tp_pct_text:+.1f}٪."
        if tp_val_text is not None and tp_pct_text is not None
        else "برای کالیبراسیون بهینه حد سود، دیتای MFE کافی موجود نیست."
    )

    return {
        "source_scope": scope,
        "live_trades_count": live_count,
        "history_trades_count": history_count,
        "trade_count": len(scatter_points),
        "winner_count": len(winner_mae) if winner_mae else sum(1 for p in scatter_points if p["outcome"] == "WIN"),
        "scatter_points": scatter_points,
        "optimal_sl_80th_r": clean_float(optimal_sl_80, 4),
        "optimal_sl_90th_r": clean_float(optimal_sl_90, 4),
        "optimal_tp_median_r": clean_float(optimal_tp_50, 4),
        "optimal_tp_75th_r": clean_float(optimal_tp_75, 4),
        "baseline_expectancy_r": clean_float(baseline_expectancy, 4),
        "simulated_sl_expectancy_r": clean_float(simulated_sl_expectancy, 4),
        "sl_expectancy_uplift_pct": sl_pct_text,
        "simulated_tp_expectancy_r": clean_float(simulated_tp_expectancy, 4),
        "tp_expectancy_uplift_pct": tp_pct_text,
        "sl_recommendation_en": sl_rec_en,
        "sl_recommendation_fa": sl_rec_fa,
        "tp_recommendation_en": tp_rec_en,
        "tp_recommendation_fa": tp_rec_fa,
    }


def _rate_sqn(sqn: float | None) -> str:
    if sqn is None:
        return "INSUFFICIENT_DATA"
    if sqn >= 3.0:
        return "EXCELLENT"
    if sqn >= 2.5:
        return "GREAT"
    if sqn >= 2.0:
        return "GOOD"
    if sqn >= 1.6:
        return "AVERAGE"
    return "BELOW_AVERAGE"


def compute_backtest_stats(
    trades: Sequence[Any],
    starting_balance: float = 10000.0,
    source_scope: str = "WEIGHTED",
) -> dict[str, Any]:
    scope = str(source_scope or "WEIGHTED").strip().upper()
    if scope not in SOURCE_SCOPES:
        scope = "WEIGHTED"

    closed_with_weights: list[tuple[Any, float]] = []
    for t in trades:
        if not is_closed_trade(t):
            continue
        w = compute_effective_trade_weight(t, scope)
        if w > 0.0:
            closed_with_weights.append((t, w))

    def _sort_key(pair: tuple[Any, float]) -> datetime:
        item = pair[0]
        dt = (
            ensure_utc(extract_field(item, "close_time"))
            or ensure_utc(extract_field(item, "open_time"))
            or ensure_utc(extract_field(item, "created_at"))
            or datetime(1970, 1, 1, tzinfo=timezone.utc)
        )
        return dt

    ordered_pairs = sorted(closed_with_weights, key=_sort_key)

    r_values: list[float] = []
    r_pairs: list[tuple[float, float]] = []
    win_rs: list[float] = []
    win_r_pairs: list[tuple[float, float]] = []
    loss_rs: list[float] = []
    loss_r_pairs: list[tuple[float, float]] = []
    planned_r_pairs: list[tuple[float, float]] = []
    return_pairs: list[tuple[float, float]] = []
    gross_wins = 0.0
    gross_losses_abs = 0.0
    w_gross_wins = 0.0
    w_gross_losses_abs = 0.0
    total_net_pnl = 0.0

    win_count = 0
    loss_count = 0
    breakeven_count = 0
    w_total = 0.0
    w_win = 0.0
    w_loss = 0.0
    buy_total = 0
    buy_wins = 0
    w_buy_total = 0.0
    w_buy_win = 0.0
    sell_total = 0
    sell_wins = 0
    w_sell_total = 0.0
    w_sell_win = 0.0
    live_trades_count = 0
    history_trades_count = 0

    win_holds: list[float] = []
    loss_holds: list[float] = []
    entry_eff_pairs: list[tuple[float, float]] = []
    exit_eff_pairs: list[tuple[float, float]] = []
    early_exit_fear_count = 0
    greed_flag_count = 0
    choked_stop_count = 0

    max_win_streak = 0
    max_loss_streak = 0
    cur_win_streak = 0
    cur_loss_streak = 0
    current_streak = 0

    equity = float(starting_balance) if starting_balance and starting_balance > 0 else 10000.0
    peak_equity = equity
    cum_pnl = 0.0
    cum_r = 0.0
    peak_r = 0.0
    max_dd_usd = 0.0
    max_dd_pct = 0.0
    max_dd_r = 0.0
    equity_curve: list[dict[str, Any]] = []

    hour_buckets: dict[int, dict[str, Any]] = {
        h: {"hour": h, "trades": 0, "w_total": 0.0, "w_wins": 0.0, "total_r": 0.0, "net_pnl": 0.0}
        for h in range(24)
    }
    day_buckets: dict[int, dict[str, Any]] = {
        d: {"day_index": d, "day": DAY_NAMES[d], "trades": 0, "w_total": 0.0, "w_wins": 0.0, "total_r": 0.0, "net_pnl": 0.0}
        for d in range(7)
    }
    matrix_buckets: dict[tuple[int, int], dict[str, Any]] = {
        (d, h): {
            "day_index": d,
            "day": DAY_NAMES[d],
            "hour": h,
            "trades": 0,
            "w_total": 0.0,
            "w_wins": 0.0,
            "total_r": 0.0,
            "net_pnl": 0.0,
        }
        for d in range(7)
        for h in range(24)
    }
    session_buckets: dict[str, dict[str, Any]] = {
        s: {"session": s, "trades": 0, "wins": 0, "losses": 0, "w_total": 0.0, "w_wins": 0.0, "r_pairs": [], "net_pnl": 0.0}
        for s in SESSION_ORDER
    }

    for idx, (t, w) in enumerate(ordered_pairs):
        data_source = str(extract_field(t, "data_source", "LIVE_EA") or "LIVE_EA").upper()
        is_hist = bool(extract_field(t, "is_imported_history")) or data_source.startswith("MT_HISTORY")
        if is_hist:
            history_trades_count += 1
        else:
            live_trades_count += 1

        pnl = to_float(extract_field(t, "net_pnl")) or 0.0
        rr = resolve_trade_r(t)
        r_for_metrics = rr if rr is not None else 0.0
        direction = str(extract_field(t, "direction", "BUY") or "BUY").upper()
        close_dt = ensure_utc(extract_field(t, "close_time")) or ensure_utc(extract_field(t, "open_time"))
        open_dt = ensure_utc(extract_field(t, "open_time")) or close_dt

        planned_r = to_float(extract_field(t, "rr_planned"))
        if planned_r is not None:
            planned_r_pairs.append((planned_r, w))

        if rr is not None:
            r_values.append(rr)
            r_pairs.append((rr, w))

        is_win = (rr > 0) if rr is not None else (pnl > 0)
        is_loss = (rr < 0) if rr is not None else (pnl < 0)

        w_total += w
        if is_win:
            win_count += 1
            w_win += w
            if rr is not None:
                win_rs.append(rr)
                win_r_pairs.append((rr, w))
            cur_win_streak += 1
            cur_loss_streak = 0
            current_streak = cur_win_streak
            max_win_streak = max(max_win_streak, cur_win_streak)
        elif is_loss:
            loss_count += 1
            w_loss += w
            if rr is not None:
                loss_rs.append(abs(rr))
                loss_r_pairs.append((abs(rr), w))
            cur_loss_streak += 1
            cur_win_streak = 0
            current_streak = -cur_loss_streak
            max_loss_streak = max(max_loss_streak, cur_loss_streak)
        else:
            breakeven_count += 1
            cur_win_streak = 0
            cur_loss_streak = 0
            current_streak = 0

        if direction == "BUY":
            buy_total += 1
            w_buy_total += w
            if is_win:
                buy_wins += 1
                w_buy_win += w
        elif direction == "SELL":
            sell_total += 1
            w_sell_total += w
            if is_win:
                sell_wins += 1
                w_sell_win += w

        if pnl > 0:
            gross_wins += pnl
            w_gross_wins += pnl * w
        elif pnl < 0:
            gross_losses_abs += abs(pnl)
            w_gross_losses_abs += abs(pnl) * w
        total_net_pnl += pnl

        ret_denom = max(equity, 1.0)
        return_pairs.append((pnl / ret_denom, w))
        equity += pnl
        cum_pnl += pnl
        cum_r += r_for_metrics

        if equity > peak_equity:
            peak_equity = equity
        dd_usd = max(0.0, peak_equity - equity)
        dd_pct = (dd_usd / peak_equity * 100.0) if peak_equity > 0 else 0.0
        max_dd_usd = max(max_dd_usd, dd_usd)
        max_dd_pct = max(max_dd_pct, dd_pct)

        if cum_r > peak_r:
            peak_r = cum_r
        dd_r = max(0.0, peak_r - cum_r)
        max_dd_r = max(max_dd_r, dd_r)

        holding_sec = to_float(extract_field(t, "holding_seconds"))
        if holding_sec is None and open_dt is not None and close_dt is not None:
            holding_sec = max(0.0, (close_dt - open_dt).total_seconds())
        if holding_sec is not None:
            if is_win:
                win_holds.append(holding_sec)
            elif is_loss:
                loss_holds.append(holding_sec)

        ent_eff = to_float(extract_field(t, "entry_efficiency_pct"))
        if ent_eff is not None:
            entry_eff_pairs.append((ent_eff, w))
        ext_eff = to_float(extract_field(t, "exit_efficiency_pct"))
        if ext_eff is not None:
            exit_eff_pairs.append((ext_eff, w))

        diag = compute_r_gap_diagnostics(t)
        if diag["early_exit_fear"]:
            early_exit_fear_count += 1
        if diag["greed_flag"]:
            greed_flag_count += 1
        stop_atr = to_float(extract_field(t, "stop_to_atr_ratio"))
        if stop_atr is not None and stop_atr < 0.5:
            choked_stop_count += 1

        equity_curve.append(
            {
                "index": idx + 1,
                "trade_id": str(extract_field(t, "id", "")),
                "symbol": str(extract_field(t, "symbol", "")),
                "direction": direction,
                "close_time": close_dt.isoformat() if close_dt is not None else None,
                "net_pnl": clean_float(pnl, 2),
                "rr_realized": clean_float(rr, 4),
                "cumulative_pnl": clean_float(cum_pnl, 2),
                "cumulative_equity": clean_float(equity, 2),
                "cumulative_r": clean_float(cum_r, 4),
                "drawdown_usd": clean_float(dd_usd, 2),
                "drawdown_r": clean_float(dd_r, 4),
                "data_source": data_source,
                "analytics_weight": clean_float(w, 4),
            }
        )

        ref_dt = open_dt or close_dt
        if ref_dt is not None:
            h = ref_dt.hour
            d = ref_dt.weekday()
            hour_buckets[h]["trades"] += 1
            hour_buckets[h]["w_total"] += w
            hour_buckets[h]["w_wins"] += w if is_win else 0.0
            hour_buckets[h]["total_r"] += r_for_metrics
            hour_buckets[h]["net_pnl"] += pnl

            day_buckets[d]["trades"] += 1
            day_buckets[d]["w_total"] += w
            day_buckets[d]["w_wins"] += w if is_win else 0.0
            day_buckets[d]["total_r"] += r_for_metrics
            day_buckets[d]["net_pnl"] += pnl

            matrix_buckets[(d, h)]["trades"] += 1
            matrix_buckets[(d, h)]["w_total"] += w
            matrix_buckets[(d, h)]["w_wins"] += w if is_win else 0.0
            matrix_buckets[(d, h)]["total_r"] += r_for_metrics
            matrix_buckets[(d, h)]["net_pnl"] += pnl

        sess = str(extract_field(t, "session") or detect_session_utc(ref_dt)).upper()
        if sess not in session_buckets:
            session_buckets[sess] = {
                "session": sess,
                "trades": 0,
                "wins": 0,
                "losses": 0,
                "w_total": 0.0,
                "w_wins": 0.0,
                "r_pairs": [],
                "net_pnl": 0.0,
            }
        session_buckets[sess]["trades"] += 1
        session_buckets[sess]["wins"] += 1 if is_win else 0
        session_buckets[sess]["losses"] += 1 if is_loss else 0
        session_buckets[sess]["w_total"] += w
        session_buckets[sess]["w_wins"] += w if is_win else 0.0
        if rr is not None:
            session_buckets[sess]["r_pairs"].append((rr, w))
        session_buckets[sess]["net_pnl"] += pnl

    total_trades = len(ordered_pairs)
    win_rate_pct = (w_win / w_total * 100.0) if w_total > 0 else 0.0
    raw_win_rate_pct = (win_count / total_trades * 100.0) if total_trades > 0 else 0.0
    buy_win_rate_pct = (w_buy_win / w_buy_total * 100.0) if w_buy_total > 0 else None
    sell_win_rate_pct = (w_sell_win / w_sell_total * 100.0) if w_sell_total > 0 else None

    avg_win_r = _weighted_mean_pairs(win_r_pairs) or 0.0
    avg_loss_r = _weighted_mean_pairs(loss_r_pairs) or 0.0
    win_prob = (w_win / w_total) if w_total > 0 else 0.0
    loss_prob = (w_loss / w_total) if w_total > 0 else 0.0
    expectancy_r = (win_prob * avg_win_r) - (loss_prob * avg_loss_r) if r_pairs else None

    profit_factor: float | None
    profit_factor_infinite = False
    if w_gross_losses_abs > 0:
        profit_factor = w_gross_wins / w_gross_losses_abs
    elif w_gross_wins > 0:
        profit_factor = None
        profit_factor_infinite = True
    else:
        profit_factor = 0.0

    annualized_trades = 252.0
    if len(ordered_pairs) >= 2:
        first_dt = _sort_key(ordered_pairs[0])
        last_dt = _sort_key(ordered_pairs[-1])
        span_days = max((last_dt - first_dt).total_seconds() / 86400.0, 1.0)
        if span_days >= 7.0:
            annualized_trades = min(1000.0, max(12.0, (len(ordered_pairs) * 365.25) / span_days))

    sharpe_ratio: float | None = None
    sortino_ratio: float | None = None
    if len(return_pairs) >= 2:
        w_sum_ret = sum(pw for _, pw in return_pairs)
        mean_ret = (_weighted_mean_pairs(return_pairs) or 0.0)
        n_ret = len(return_pairs)
        var_ret = sum(pw * ((rv - mean_ret) ** 2) for rv, pw in return_pairs)
        denom_var = w_sum_ret * ((n_ret - 1) / n_ret) if w_sum_ret > 0 else 0.0
        std_ret = math.sqrt(var_ret / denom_var) if denom_var > 0 else 0.0
        if std_ret > 0:
            sharpe_ratio = (mean_ret / std_ret) * math.sqrt(annualized_trades)
        downside_num = sum(pw * (min(0.0, rv) ** 2) for rv, pw in return_pairs)
        downside_dev = math.sqrt(downside_num / w_sum_ret) if w_sum_ret > 0 else 0.0
        if downside_dev > 0:
            sortino_ratio = (mean_ret / downside_dev) * math.sqrt(annualized_trades)

    sqn: float | None = None
    if len(r_pairs) >= 2:
        w_sum_r = sum(pw for _, pw in r_pairs)
        mean_r_w = _weighted_mean_pairs(r_pairs) or 0.0
        n_r = len(r_pairs)
        var_r = sum(pw * ((rv - mean_r_w) ** 2) for rv, pw in r_pairs)
        denom_r = w_sum_r * ((n_r - 1) / n_r) if w_sum_r > 0 else 0.0
        r_std = math.sqrt(var_r / denom_r) if denom_r > 0 else 0.0
        if r_std > 0:
            sqn = math.sqrt(min(len(r_pairs), 100)) * (mean_r_w / r_std)

    avg_win_hold = statistics.mean(win_holds) if win_holds else None
    avg_loss_hold = statistics.mean(loss_holds) if loss_holds else None
    disposition_ratio: float | None = None
    if avg_win_hold is not None and avg_win_hold > 0 and avg_loss_hold is not None:
        disposition_ratio = avg_loss_hold / avg_win_hold

    hour_heatmap = [
        {
            "hour": b["hour"],
            "trades": b["trades"],
            "win_rate_pct": clean_float((b["w_wins"] / b["w_total"] * 100.0) if b["w_total"] > 0 else 0.0, 2),
            "total_r": clean_float(b["total_r"], 4),
            "net_pnl": clean_float(b["net_pnl"], 2),
        }
        for b in hour_buckets.values()
    ]
    day_of_week_heatmap = [
        {
            "day_index": b["day_index"],
            "day": b["day"],
            "trades": b["trades"],
            "win_rate_pct": clean_float((b["w_wins"] / b["w_total"] * 100.0) if b["w_total"] > 0 else 0.0, 2),
            "total_r": clean_float(b["total_r"], 4),
            "net_pnl": clean_float(b["net_pnl"], 2),
        }
        for b in day_buckets.values()
    ]
    hour_day_matrix = [
        {
            "day_index": b["day_index"],
            "day": b["day"],
            "hour": b["hour"],
            "trades": b["trades"],
            "win_rate_pct": clean_float((b["w_wins"] / b["w_total"] * 100.0) if b["w_total"] > 0 else 0.0, 2),
            "total_r": clean_float(b["total_r"], 4),
            "net_pnl": clean_float(b["net_pnl"], 2),
        }
        for b in matrix_buckets.values()
    ]
    session_breakdown = [
        {
            "session": s_data["session"],
            "trades": s_data["trades"],
            "win_rate_pct": clean_float(
                (s_data["w_wins"] / s_data["w_total"] * 100.0) if s_data["w_total"] > 0 else 0.0, 2
            ),
            "expectancy_r": clean_float(
                _weighted_mean_pairs(s_data["r_pairs"]), 4
            ),
            "total_r": clean_float(sum(rv for rv, _ in s_data["r_pairs"]), 4) if s_data["r_pairs"] else 0.0,
            "net_pnl": clean_float(s_data["net_pnl"], 2),
        }
        for s_data in session_buckets.values()
    ]

    return {
        "source_scope": scope,
        "live_trades_count": live_trades_count,
        "history_trades_count": history_trades_count,
        "effective_sample_weight": clean_float(w_total, 2),
        "total_trades": total_trades,
        "win_count": win_count,
        "loss_count": loss_count,
        "breakeven_count": breakeven_count,
        "win_rate_pct": clean_float(win_rate_pct, 2),
        "raw_win_rate_pct": clean_float(raw_win_rate_pct, 2),
        "buy_count": buy_total,
        "buy_win_rate_pct": clean_float(buy_win_rate_pct, 2),
        "sell_count": sell_total,
        "sell_win_rate_pct": clean_float(sell_win_rate_pct, 2),
        "expectancy_r": clean_float(expectancy_r, 4),
        "avg_win_r": clean_float(avg_win_r, 4) if win_r_pairs else None,
        "avg_loss_r": clean_float(avg_loss_r, 4) if loss_r_pairs else None,
        "avg_rr_planned": clean_float(_weighted_mean_pairs(planned_r_pairs), 4),
        "avg_rr_realized": clean_float(_weighted_mean_pairs(r_pairs), 4),
        "total_r": clean_float(sum(r_values), 4) if r_values else 0.0,
        "gross_wins_usd": clean_float(gross_wins, 2),
        "gross_losses_abs_usd": clean_float(gross_losses_abs, 2),
        "net_pnl_usd": clean_float(total_net_pnl, 2),
        "profit_factor": clean_float(profit_factor, 4),
        "profit_factor_infinite": profit_factor_infinite,
        "sharpe_ratio": clean_float(sharpe_ratio, 4),
        "sortino_ratio": clean_float(sortino_ratio, 4),
        "sqn": clean_float(sqn, 4),
        "sqn_rating": _rate_sqn(sqn),
        "max_win_streak": max_win_streak,
        "max_loss_streak": max_loss_streak,
        "current_streak": current_streak,
        "max_drawdown_usd": clean_float(max_dd_usd, 2),
        "max_drawdown_pct": clean_float(max_dd_pct, 2),
        "max_drawdown_r": clean_float(max_dd_r, 4),
        "avg_holding_win_seconds": clean_float(avg_win_hold, 1),
        "avg_holding_loss_seconds": clean_float(avg_loss_hold, 1),
        "disposition_ratio": clean_float(disposition_ratio, 4),
        "disposition_bias_flag": bool(disposition_ratio is not None and disposition_ratio > 1.5),
        "avg_entry_efficiency_pct": clean_float(_weighted_mean_pairs(entry_eff_pairs), 2),
        "avg_exit_efficiency_pct": clean_float(_weighted_mean_pairs(exit_eff_pairs), 2),
        "early_exit_fear_count": early_exit_fear_count,
        "greed_flag_count": greed_flag_count,
        "choked_stop_count": choked_stop_count,
        "equity_curve": equity_curve,
        "hour_heatmap": hour_heatmap,
        "day_of_week_heatmap": day_of_week_heatmap,
        "hour_day_matrix": hour_day_matrix,
        "session_breakdown": session_breakdown,
    }


def _compute_ema_series(closes: Sequence[float], period: int) -> list[float]:
    if not closes:
        return []
    alpha = 2.0 / (period + 1)
    init_len = min(len(closes), period)
    ema = sum(closes[:init_len]) / init_len
    series: list[float] = []
    for idx, price in enumerate(closes):
        if idx < init_len - 1:
            series.append(sum(closes[: idx + 1]) / (idx + 1))
        elif idx == init_len - 1:
            series.append(ema)
        else:
            ema = price * alpha + ema * (1.0 - alpha)
            series.append(ema)
    return series


def _wilder_atr_and_adx(
    highs: Sequence[float],
    lows: Sequence[float],
    closes: Sequence[float],
    period: int = 14,
) -> tuple[list[float], float | None, float | None, float | None]:
    n = len(closes)
    if n < 2:
        return ([abs(highs[0] - lows[0])] if n == 1 else []), None, None, None

    tr_list: list[float] = []
    plus_dm_list: list[float] = []
    minus_dm_list: list[float] = []

    for i in range(1, n):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
        up_move = highs[i] - highs[i - 1]
        down_move = lows[i - 1] - lows[i]
        plus_dm = up_move if (up_move > down_move and up_move > 0.0) else 0.0
        minus_dm = down_move if (down_move > up_move and down_move > 0.0) else 0.0
        tr_list.append(tr)
        plus_dm_list.append(plus_dm)
        minus_dm_list.append(minus_dm)

    atr_series: list[float] = []
    if len(tr_list) < period:
        running = 0.0
        for idx, t in enumerate(tr_list, start=1):
            running += t
            atr_series.append(running / idx)
    else:
        atr_val = sum(tr_list[:period]) / period
        for idx in range(period):
            atr_series.append(sum(tr_list[: idx + 1]) / (idx + 1))
        for t in tr_list[period:]:
            atr_val = (atr_val * (period - 1) + t) / period
            atr_series.append(atr_val)

    dx_series: list[float] = []
    plus_di_last: float | None = None
    minus_di_last: float | None = None

    if len(tr_list) >= period:
        sm_tr = sum(tr_list[:period])
        sm_plus = sum(plus_dm_list[:period])
        sm_minus = sum(minus_dm_list[:period])

        def _push_dx(s_tr: float, s_p: float, s_m: float) -> tuple[float, float, float]:
            if s_tr <= 0:
                return 0.0, 0.0, 0.0
            pdi = 100.0 * (s_p / s_tr)
            mdi = 100.0 * (s_m / s_tr)
            denom = pdi + mdi
            dx = (100.0 * abs(pdi - mdi) / denom) if denom > 0 else 0.0
            return pdi, mdi, dx

        plus_di_last, minus_di_last, dx0 = _push_dx(sm_tr, sm_plus, sm_minus)
        dx_series.append(dx0)
        for i in range(period, len(tr_list)):
            sm_tr = sm_tr - (sm_tr / period) + tr_list[i]
            sm_plus = sm_plus - (sm_plus / period) + plus_dm_list[i]
            sm_minus = sm_minus - (sm_minus / period) + minus_dm_list[i]
            plus_di_last, minus_di_last, dx_i = _push_dx(sm_tr, sm_plus, sm_minus)
            dx_series.append(dx_i)
    elif tr_list:
        s_tr = sum(tr_list)
        s_p = sum(plus_dm_list)
        s_m = sum(minus_dm_list)
        if s_tr > 0:
            plus_di_last = 100.0 * (s_p / s_tr)
            minus_di_last = 100.0 * (s_m / s_tr)
            denom = plus_di_last + minus_di_last
            dx_series.append((100.0 * abs(plus_di_last - minus_di_last) / denom) if denom > 0 else 0.0)

    adx_val: float | None = None
    if len(dx_series) >= period:
        adx_val = sum(dx_series[:period]) / period
        for dx_i in dx_series[period:]:
            adx_val = (adx_val * (period - 1) + dx_i) / period
    elif dx_series:
        adx_val = sum(dx_series) / len(dx_series)

    return atr_series, adx_val, plus_di_last, minus_di_last


def analyze_pre_entry_candles(
    candles: Sequence[Any],
    entry_price: float | Decimal | None,
    initial_sl: float | Decimal | None = None,
    open_time: datetime | None = None,
) -> dict[str, Any]:
    parsed: list[dict[str, Any]] = []
    for bar in candles:
        o = to_float(extract_field(bar, "open"))
        h = to_float(extract_field(bar, "high"))
        l = to_float(extract_field(bar, "low"))
        c = to_float(extract_field(bar, "close"))
        ts = ensure_utc(extract_field(bar, "bar_time") or extract_field(bar, "open_time"))
        if o is None or h is None or l is None or c is None:
            continue
        parsed.append({"open_time": ts, "open": o, "high": h, "low": l, "close": c})

    parsed.sort(key=lambda b: b["open_time"] or datetime(1970, 1, 1, tzinfo=timezone.utc))

    entry = to_float(entry_price)
    sl = to_float(initial_sl)
    if sl == 0.0:
        sl = None

    if len(parsed) < 2:
        return {
            "atr_entry": None,
            "atr_avg": None,
            "volatility_percentile": None,
            "stop_to_atr_ratio": None,
            "choked_stop": False,
            "market_regime": {
                "regime": "UNKNOWN",
                "adx_14": None,
                "ema_20": None,
                "ema_50": None,
                "plus_di": None,
                "minus_di": None,
                "key_levels": {},
                "bars_analyzed": len(parsed),
            },
        }

    highs = [b["high"] for b in parsed]
    lows = [b["low"] for b in parsed]
    closes = [b["close"] for b in parsed]

    atr_series, adx_14, plus_di, minus_di = _wilder_atr_and_adx(highs, lows, closes, period=14)
    atr_entry = atr_series[-1] if atr_series else None
    recent_atr = atr_series[-100:]
    atr_avg = statistics.mean(recent_atr) if recent_atr else None
    vol_pct = percentile_rank(recent_atr, atr_entry) if (recent_atr and atr_entry is not None) else None

    ema20_series = _compute_ema_series(closes, 20)
    ema50_series = _compute_ema_series(closes, 50)
    ema_20 = ema20_series[-1] if ema20_series else None
    ema_50 = ema50_series[-1] if ema50_series else None

    regime = "RANGING"
    if adx_14 is not None:
        if adx_14 >= 25.0:
            if ema_20 is not None and ema_50 is not None:
                if ema_20 > ema_50:
                    regime = "TRENDING_UP"
                elif ema_20 < ema_50:
                    regime = "TRENDING_DOWN"
                else:
                    regime = "TRANSITION"
        elif adx_14 < 20.0:
            regime = "RANGING"
        else:
            regime = "TRANSITION"

    stop_to_atr: float | None = None
    choked_stop = False
    if entry is not None and sl is not None and atr_entry is not None and atr_entry > 0:
        stop_to_atr = abs(entry - sl) / atr_entry
        choked_stop = stop_to_atr < 0.5

    ref_time = ensure_utc(open_time) or parsed[-1]["open_time"]
    pdh: float | None = None
    pdl: float | None = None
    psh: float | None = None
    psl: float | None = None

    if ref_time is not None:
        trade_date = ref_time.date()
        prev_day_bars = [b for b in parsed if b["open_time"] is not None and b["open_time"].date() < trade_date]
        if prev_day_bars:
            latest_prev_date = max(b["open_time"].date() for b in prev_day_bars)
            target_day = [b for b in prev_day_bars if b["open_time"].date() == latest_prev_date]
            pdh = max(b["high"] for b in target_day)
            pdl = min(b["low"] for b in target_day)

        cur_session = detect_session_utc(ref_time)
        prev_sess_bars: list[dict[str, Any]] = []
        found_prev = False
        prev_sess_name: str | None = None
        for bar in reversed(parsed):
            ts = bar["open_time"]
            if ts is None:
                continue
            b_sess = detect_session_utc(ts)
            if not found_prev:
                if b_sess != cur_session:
                    found_prev = True
                    prev_sess_name = b_sess
                    prev_sess_bars.append(bar)
            else:
                if b_sess == prev_sess_name:
                    prev_sess_bars.append(bar)
                else:
                    break
        if prev_sess_bars:
            psh = max(b["high"] for b in prev_sess_bars)
            psl = min(b["low"] for b in prev_sess_bars)

    def _dist_atr(level: float | None) -> float | None:
        if entry is None or level is None or atr_entry is None or atr_entry <= 0:
            return None
        return clean_float(abs(entry - level) / atr_entry, 4)

    key_levels = {
        "pdh": clean_float(pdh, 6),
        "pdl": clean_float(pdl, 6),
        "psh": clean_float(psh, 6),
        "psl": clean_float(psl, 6),
        "dist_to_pdh_atr": _dist_atr(pdh),
        "dist_to_pdl_atr": _dist_atr(pdl),
        "dist_to_psh_atr": _dist_atr(psh),
        "dist_to_psl_atr": _dist_atr(psl),
    }

    return {
        "atr_entry": clean_float(atr_entry, 8),
        "atr_avg": clean_float(atr_avg, 8),
        "volatility_percentile": clean_float(vol_pct, 2),
        "stop_to_atr_ratio": clean_float(stop_to_atr, 4),
        "choked_stop": choked_stop,
        "market_regime": {
            "regime": regime,
            "adx_14": clean_float(adx_14, 2),
            "ema_20": clean_float(ema_20, 6),
            "ema_50": clean_float(ema_50, 6),
            "plus_di": clean_float(plus_di, 2),
            "minus_di": clean_float(minus_di, 2),
            "stop_to_atr_ratio": clean_float(stop_to_atr, 4),
            "choked_stop": choked_stop,
            "key_levels": key_levels,
            "bars_analyzed": len(parsed),
        },
    }


def compute_regime_breakdown(
    trades: Sequence[Any],
    source_scope: str = "WEIGHTED",
) -> list[dict[str, Any]]:
    scope = str(source_scope or "WEIGHTED").strip().upper()
    if scope not in SOURCE_SCOPES:
        scope = "WEIGHTED"

    closed_with_weights: list[tuple[Any, float]] = []
    for t in trades:
        if not is_closed_trade(t):
            continue
        w = compute_effective_trade_weight(t, scope)
        if w > 0.0:
            closed_with_weights.append((t, w))

    groups: dict[str, dict[str, Any]] = {}
    for t, w in closed_with_weights:
        mr = extract_field(t, "market_regime") or {}
        regime = str(mr.get("regime", "UNKNOWN") if isinstance(mr, Mapping) else "UNKNOWN").upper()
        if regime not in groups:
            groups[regime] = {
                "regime": regime,
                "trades": 0,
                "wins": 0,
                "w_total": 0.0,
                "w_wins": 0.0,
                "r_pairs": [],
                "net_pnl": 0.0,
                "adx_list": [],
                "choked_stops": 0,
            }
        g = groups[regime]
        g["trades"] += 1
        g["w_total"] += w
        rr = resolve_trade_r(t)
        pnl = to_float(extract_field(t, "net_pnl")) or 0.0
        is_win = (rr > 0) if rr is not None else (pnl > 0)
        if is_win:
            g["wins"] += 1
            g["w_wins"] += w
        if rr is not None:
            g["r_pairs"].append((rr, w))
        g["net_pnl"] += pnl
        if isinstance(mr, Mapping):
            adx = to_float(mr.get("adx_14"))
            if adx is not None:
                g["adx_list"].append(adx)
        stop_atr = to_float(extract_field(t, "stop_to_atr_ratio"))
        if stop_atr is not None and stop_atr < 0.5:
            g["choked_stops"] += 1

    order_rank = {"TRENDING_UP": 0, "TRENDING_DOWN": 1, "RANGING": 2, "TRANSITION": 3, "UNKNOWN": 4}
    sorted_groups = sorted(groups.values(), key=lambda item: order_rank.get(item["regime"], 99))
    return [
        {
            "regime": g["regime"],
            "trades": g["trades"],
            "win_rate_pct": clean_float((g["w_wins"] / g["w_total"] * 100.0) if g["w_total"] > 0 else 0.0, 2),
            "expectancy_r": clean_float(_weighted_mean_pairs(g["r_pairs"]), 4),
            "total_r": clean_float(sum(rv for rv, _ in g["r_pairs"]), 4) if g["r_pairs"] else 0.0,
            "net_pnl": clean_float(g["net_pnl"], 2),
            "avg_adx": clean_float(statistics.mean(g["adx_list"]), 2) if g["adx_list"] else None,
            "choked_stops": g["choked_stops"],
        }
        for g in sorted_groups
    ]


def evaluate_post_exit_bars(
    direction: str,
    status: str,
    actual_entry_price: float | Decimal | None,
    initial_sl: float | Decimal | None,
    initial_tp: float | Decimal | None,
    exit_price: float | Decimal | None,
    atr_entry: float | Decimal | None,
    post_exit_bars: Sequence[Any],
    stop_to_atr_ratio: float | Decimal | None = None,
    final_sl: float | Decimal | None = None,
    net_pnl: float | Decimal | None = None,
    pip_size: float | Decimal | None = None,
    close_reason: str | None = None,
    close_time: datetime | str | None = None,
) -> dict[str, Any]:
    side = direction.upper()
    trade_status = status.upper()
    entry = to_float(actual_entry_price)
    init_sl = to_float(initial_sl)
    if init_sl == 0.0:
        init_sl = None
    fin_sl = to_float(final_sl)
    if fin_sl == 0.0:
        fin_sl = None
    active_sl = fin_sl if fin_sl is not None else init_sl
    init_tp = to_float(initial_tp)
    if init_tp == 0.0:
        init_tp = None
    ex = to_float(exit_price)
    atr = to_float(atr_entry)
    sl_atr = to_float(stop_to_atr_ratio)
    pnl = to_float(net_pnl)
    pip = to_float(pip_size) or 0.0001

    risk_price = abs(entry - init_sl) if (entry is not None and init_sl is not None) else None
    if risk_price is not None and risk_price <= 0:
        risk_price = None
    if sl_atr is None and risk_price is not None and atr is not None and atr > 0:
        sl_atr = risk_price / atr

    sl_tol = max(pip * 3.0, (risk_price or 0.0) * 0.25)
    closed_by_sl = (
        trade_status == "CLOSED_BY_SL"
        or (close_reason or "").upper() == "SL"
        or (
            trade_status == "CLOSED"
            and active_sl is not None
            and ex is not None
            and (pnl is None or pnl < 0)
            and abs(ex - active_sl) <= sl_tol
        )
    )

    close_utc = ensure_utc(close_time)
    bars: list[Any] = []
    for b in post_exit_bars:
        if to_float(extract_field(b, "high")) is None or to_float(extract_field(b, "low")) is None:
            continue
        bar_ts = ensure_utc(extract_field(b, "bar_time") or extract_field(b, "open_time"))
        if close_utc is not None and bar_ts is not None and bar_ts < close_utc:
            continue
        bars.append(b)
    bars_evaluated = len(bars)

    if not bars:
        return {
            "bars_evaluated": 0,
            "hit_tp_after_sl": False,
            "max_favorable_after_exit_r": clean_float(0.0, 4),
            "left_on_table_r": clean_float(0.0, 4),
            "stop_hunt_distance_atr": None,
            "ai_micro_report": "No post-exit bars received yet.",
            "ai_micro_report_fa": "هنوز کندل‌های پس از خروج دریافت نشده‌اند.",
            "ai_micro_report_en": "No post-exit bars received yet.",
        }

    max_high = max(to_float(extract_field(b, "high")) or 0.0 for b in bars)
    min_low = min(to_float(extract_field(b, "low")) or 0.0 for b in bars)

    hit_tp_after_sl = False
    if closed_by_sl and init_tp is not None:
        if side == "BUY":
            hit_tp_after_sl = max_high >= init_tp
        else:
            hit_tp_after_sl = min_low <= init_tp

    max_favorable_after_exit_r: float | None = None
    left_on_table_r: float | None = None
    if risk_price:
        if side == "BUY":
            if entry is not None:
                max_favorable_after_exit_r = max(0.0, (max_high - entry) / risk_price)
            if ex is not None:
                left_on_table_r = max(0.0, (max_high - ex) / risk_price)
        else:
            if entry is not None:
                max_favorable_after_exit_r = max(0.0, (entry - min_low) / risk_price)
            if ex is not None:
                left_on_table_r = max(0.0, (ex - min_low) / risk_price)

    stop_hunt_distance_atr: float | None = None
    if init_sl is not None and atr is not None and atr > 0:
        if side == "BUY":
            extreme_past_sl = max(0.0, init_sl - min(min_low, ex if ex is not None else min_low))
        else:
            extreme_past_sl = max(0.0, max(max_high, ex if ex is not None else max_high) - init_sl)
        stop_hunt_distance_atr = extreme_past_sl / atr

    if hit_tp_after_sl:
        choke_note = (
            f" Stop-to-ATR was {sl_atr:.2f} ATR (choked stop)."
            if sl_atr is not None and sl_atr < 0.5
            else ""
        )
        mfe_note = (
            f" Post-exit excursion reached {max_favorable_after_exit_r:.2f}R."
            if max_favorable_after_exit_r is not None
            else ""
        )
        report = (
            f"Stop Hunt Detected: After SL exit, price reached initial TP ({init_tp:.5f}) within "
            f"{bars_evaluated} bars.{mfe_note}{choke_note}"
        )
        report_fa = (
            f"شکار حد ضرر تشخیص داده شد: پس از خروج با استاپ، قیمت در {bars_evaluated} کندل به هدف اولیه ({init_tp:.5f}) رسید."
            + (f" حداکثر حرکت هم‌جهت پس از خروج: {max_favorable_after_exit_r:.2f}R." if max_favorable_after_exit_r is not None else "")
            + (f" استاپ نسبت به نوسان ({sl_atr:.2f} ATR) تنگ بود." if sl_atr is not None and sl_atr < 0.5 else "")
        )
    elif left_on_table_r is not None and left_on_table_r >= 0.5:
        report = (
            f"Left on Table: Price continued {left_on_table_r:.2f}R beyond exit over {bars_evaluated} bars."
        )
        report_fa = (
            f"سود جاگذاشته پس از خروج: قیمت طی {bars_evaluated} کندل به اندازه {left_on_table_r:.2f}R در جهت سود ادامه یافت."
        )
    else:
        lot_display = left_on_table_r if left_on_table_r is not None else 0.0
        report = (
            f"Exit Validated: Post-exit movement remained within {lot_display:.2f}R across {bars_evaluated} bars."
        )
        report_fa = (
            f"تایید کیفیت خروج: حرکت پس از خروج طی {bars_evaluated} کندل در محدوده {lot_display:.2f}R باقی ماند."
        )

    return {
        "bars_evaluated": bars_evaluated,
        "hit_tp_after_sl": hit_tp_after_sl,
        "max_favorable_after_exit_r": clean_float(max_favorable_after_exit_r, 4),
        "left_on_table_r": clean_float(left_on_table_r, 4),
        "stop_hunt_distance_atr": clean_float(stop_hunt_distance_atr, 4),
        "ai_micro_report": report,
        "ai_micro_report_fa": report_fa,
        "ai_micro_report_en": report,
    }


def evaluate_pending_near_miss(
    direction: str,
    requested_entry: float | Decimal,
    planned_sl: float | Decimal | None,
    planned_tp: float | Decimal | None,
    closest_market_price: float | Decimal | None,
    spread_at_closest: float | Decimal | None = None,
    atr_at_event: float | Decimal | None = None,
    pip_size: float | Decimal | None = None,
    subsequent_bars: Sequence[Any] | None = None,
) -> dict[str, Any]:
    side = direction.upper()
    req_entry = to_float(requested_entry)
    sl = to_float(planned_sl)
    if sl == 0.0:
        sl = None
    tp = to_float(planned_tp)
    if tp == 0.0:
        tp = None
    closest = to_float(closest_market_price)
    spread_pts = to_float(spread_at_closest)
    atr = to_float(atr_at_event)
    pip = to_float(pip_size) or 0.0001

    distance_price = abs(closest - req_entry) if (closest is not None and req_entry is not None) else None
    distance_points = (distance_price / pip) if (distance_price is not None and pip > 0) else None
    distance_to_atr = (distance_price / atr) if (distance_price is not None and atr is not None and atr > 0) else None

    atr_near_miss = distance_to_atr is not None and distance_to_atr <= 0.20
    spread_near_miss = (
        distance_points is not None
        and spread_pts is not None
        and spread_pts > 0
        and distance_points <= (2.0 * spread_pts)
    )
    is_near_miss = atr_near_miss or spread_near_miss

    hypothetical_rr: float | None = None
    if req_entry is not None and sl is not None and tp is not None:
        risk_price = abs(req_entry - sl)
        if risk_price > 0:
            hypothetical_rr = abs(tp - req_entry) / risk_price

    would_have_hit_tp: bool | None = None
    if subsequent_bars and tp is not None:
        hit_tp = False
        hit_sl = False
        for bar in subsequent_bars:
            hi = to_float(extract_field(bar, "high"))
            lo = to_float(extract_field(bar, "low"))
            if hi is None or lo is None:
                continue
            if side == "BUY":
                if sl is not None and lo <= sl:
                    hit_sl = True
                    break
                if hi >= tp:
                    hit_tp = True
                    break
            else:
                if sl is not None and hi >= sl:
                    hit_sl = True
                    break
                if lo <= tp:
                    hit_tp = True
                    break
        if hit_tp:
            would_have_hit_tp = True
        elif hit_sl:
            would_have_hit_tp = False

    if spread_near_miss:
        tag = "SPREAD_MISS"
    elif atr_near_miss:
        tag = "ENTRY_PRECISION_MISS"
    else:
        tag = "CANCELLED"

    return {
        "is_near_miss": is_near_miss,
        "distance_points": clean_float(distance_points, 4),
        "distance_to_atr_ratio": clean_float(distance_to_atr, 4),
        "would_have_hit_tp": would_have_hit_tp,
        "hypothetical_rr": clean_float(hypothetical_rr, 4),
        "tag": tag,
    }
