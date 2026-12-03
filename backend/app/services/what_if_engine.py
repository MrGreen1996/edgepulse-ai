from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from app.services.quant_engine import (
    SOURCE_SCOPES,
    clean_float,
    compute_backtest_stats,
    compute_effective_trade_weight,
    detect_session_utc,
    ensure_utc,
    extract_field,
    is_closed_trade,
    resolve_trade_r,
    to_float,
)


def _cfg_value(config: Any, key: str, default: Any = None) -> Any:
    if isinstance(config, Mapping):
        if key in config:
            return config[key]
        nested = config.get("filters")
        if isinstance(nested, Mapping) and key in nested:
            return nested[key]
        return default
    if hasattr(config, key):
        return getattr(config, key)
    return default


def _reconstruct_set_and_forget_r(
    trade: Any,
    fallback_r: float,
    candles_override: Sequence[Any] | None = None,
) -> tuple[float, bool]:
    direction = str(extract_field(trade, "direction", "BUY") or "BUY").upper()
    entry = to_float(extract_field(trade, "actual_entry_price"))
    init_sl = to_float(extract_field(trade, "initial_sl"))
    if init_sl == 0.0:
        init_sl = None
    init_tp = to_float(extract_field(trade, "initial_tp"))
    if init_tp == 0.0:
        init_tp = None

    if entry is None or init_sl is None:
        return fallback_r, False
    risk_price = abs(entry - init_sl)
    if risk_price <= 0:
        return fallback_r, False

    rr_planned = to_float(extract_field(trade, "rr_planned"))
    if rr_planned is None and init_tp is not None:
        rr_planned = abs(init_tp - entry) / risk_price

    raw_candles = candles_override if candles_override is not None else (extract_field(trade, "candles") or [])
    open_dt = ensure_utc(extract_field(trade, "open_time"))

    sortable: list[tuple[datetime, float, float]] = []
    for bar in raw_candles:
        phase = str(extract_field(bar, "bar_phase", "") or "").upper()
        ts = ensure_utc(extract_field(bar, "bar_time") or extract_field(bar, "open_time"))
        if phase == "PRE_ENTRY":
            continue
        if open_dt is not None and ts is not None and ts < open_dt:
            continue
        hi = to_float(extract_field(bar, "high"))
        lo = to_float(extract_field(bar, "low"))
        if hi is None or lo is None:
            continue
        sortable.append((ts or datetime(1970, 1, 1, tzinfo=timezone.utc), hi, lo))

    if not sortable:
        return fallback_r, False

    sortable.sort(key=lambda row: row[0])

    # Conservative chronological simulation: if BOTH SL & TP fall inside the same bar, SL hits first.
    for _ts, hi, lo in sortable:
        sl_hit = (lo <= init_sl) if direction == "BUY" else (hi >= init_sl)
        tp_hit = (
            False
            if init_tp is None
            else ((hi >= init_tp) if direction == "BUY" else (lo <= init_tp))
        )
        if sl_hit:
            changed = abs(-1.0 - fallback_r) > 1e-4
            return -1.0, changed
        if tp_hit and rr_planned is not None:
            changed = abs(rr_planned - fallback_r) > 1e-4
            return rr_planned, changed

    return fallback_r, False


def _is_revenge_or_tilt(
    trade: Any,
    prev_loss_close_time: datetime | None,
    avg_prev_volume: float | None,
) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    journal = extract_field(trade, "journal_entry")
    err_cat = str(
        extract_field(journal, "error_category")
        or extract_field(trade, "error_category")
        or ""
    ).upper()
    if err_cat in {"REVENGE", "TILT", "FOMO"}:
        reasons.append(f"error_category:{err_cat}")

    tags = extract_field(journal, "error_tags") or extract_field(trade, "error_tags") or []
    for tag in tags:
        upper_tag = str(tag).upper()
        if any(tok in upper_tag for tok in ("REVENGE", "TILT", "OVERTRADING")):
            reasons.append(f"error_tag:{upper_tag}")

    for em_field in ("emotion_before", "emotion_during"):
        ems = extract_field(journal, em_field) or extract_field(trade, em_field) or []
        for em in ems:
            upper_em = str(em).upper()
            if upper_em in {"REVENGE", "ANGRY", "TILT", "FOMO", "FRUSTRATED"}:
                reasons.append(f"{em_field}:{upper_em}")

    open_dt = ensure_utc(extract_field(trade, "open_time"))
    if prev_loss_close_time is not None and open_dt is not None:
        gap_seconds = (open_dt - prev_loss_close_time).total_seconds()
        if 0 <= gap_seconds < 300:
            reasons.append("reentry_under_5m_after_loss")

    vol = to_float(extract_field(trade, "volume_lots"))
    if prev_loss_close_time is not None and avg_prev_volume and avg_prev_volume > 0 and vol is not None:
        if vol >= 1.5 * avg_prev_volume:
            reasons.append("volume_spike_after_loss")

    return bool(reasons), reasons


def simulate_what_if(
    trades_data: Sequence[Any],
    config: Mapping[str, Any] | Any,
    starting_balance: float = 10000.0,
    candles_by_trade_id: Mapping[str, Sequence[Any]] | None = None,
) -> dict[str, Any]:
    raw_scope = str(_cfg_value(config, "source_scope", "WEIGHTED") or "WEIGHTED").strip().upper()
    source_scope = raw_scope if raw_scope in SOURCE_SCOPES else "WEIGHTED"
    closed = [
        t
        for t in trades_data
        if is_closed_trade(t) and compute_effective_trade_weight(t, source_scope) > 0.0
    ]

    def _sort_key(item: Any) -> datetime:
        return (
            ensure_utc(extract_field(item, "close_time"))
            or ensure_utc(extract_field(item, "open_time"))
            or ensure_utc(extract_field(item, "created_at"))
            or datetime(1970, 1, 1, tzinfo=timezone.utc)
        )

    ordered = sorted(closed, key=_sort_key)
    real_stats = compute_backtest_stats(
        ordered,
        starting_balance=starting_balance,
        source_scope=source_scope,
    )

    mode = str(_cfg_value(config, "mode", "") or "").upper()
    set_and_forget = bool(_cfg_value(config, "set_and_forget", False)) or mode == "SET_AND_FORGET"
    exclude_revenge_tilt = (
        bool(_cfg_value(config, "exclude_revenge_tilt", False))
        or mode == "EXCLUDE_REVENGE_TILT"
    )
    exclude_news_trades = bool(_cfg_value(config, "exclude_news_trades", False))

    raw_symbols = _cfg_value(config, "exclude_symbols", []) or []
    excluded_symbols = {str(s).strip().upper() for s in raw_symbols if str(s).strip()}

    raw_sessions = _cfg_value(config, "exclude_sessions", []) or []
    excluded_sessions = {str(s).strip().upper() for s in raw_sessions if str(s).strip()}

    raw_setups = _cfg_value(config, "exclude_setup_ids", []) or []
    excluded_setups = {str(s).strip() for s in raw_setups if str(s).strip()}

    raw_fixed_risk = _cfg_value(config, "fixed_risk_pct", None)
    fixed_risk_pct = to_float(raw_fixed_risk)
    if fixed_risk_pct is None and mode == "FIXED_RISK":
        fixed_risk_pct = 1.0

    simulated_trades: list[dict[str, Any]] = []
    excluded_count = 0
    modified_count = 0

    sim_equity = float(starting_balance) if starting_balance and starting_balance > 0 else 10000.0
    prev_loss_close_time: datetime | None = None
    seen_volumes: list[float] = []

    for t in ordered:
        pnl_real = to_float(extract_field(t, "net_pnl")) or 0.0
        r_real = resolve_trade_r(t)
        r_val = r_real if r_real is not None else 0.0
        close_dt = ensure_utc(extract_field(t, "close_time"))
        open_dt = ensure_utc(extract_field(t, "open_time"))
        vol = to_float(extract_field(t, "volume_lots"))

        avg_prev_vol = (sum(seen_volumes) / len(seen_volumes)) if seen_volumes else None
        if vol is not None and vol > 0:
            seen_volumes.append(vol)

        is_loss_trade = (r_real < 0) if r_real is not None else (pnl_real < 0)

        exclude = False
        if exclude_revenge_tilt:
            is_tilt, _reasons = _is_revenge_or_tilt(t, prev_loss_close_time, avg_prev_vol)
            if is_tilt:
                exclude = True

        sym = str(extract_field(t, "symbol", "") or "").upper()
        if not exclude and excluded_symbols and sym in excluded_symbols:
            exclude = True

        sess = str(extract_field(t, "session") or detect_session_utc(open_dt or close_dt)).upper()
        if not exclude and excluded_sessions and sess in excluded_sessions:
            exclude = True

        prox = extract_field(t, "news_proximity")
        if not exclude and exclude_news_trades and isinstance(prox, Mapping) and prox.get("is_news_trade"):
            exclude = True

        journal = extract_field(t, "journal_entry")
        setup_id = extract_field(journal, "setup_id") or extract_field(t, "setup_id")
        if not exclude and excluded_setups and setup_id is not None and str(setup_id) in excluded_setups:
            exclude = True

        if is_loss_trade and close_dt is not None:
            prev_loss_close_time = close_dt

        if exclude:
            excluded_count += 1
            continue

        sim_r = r_val
        changed = False
        if set_and_forget:
            tid_key = str(extract_field(t, "id", ""))
            bar_override = candles_by_trade_id.get(tid_key) if candles_by_trade_id is not None else None
            sim_r, changed = _reconstruct_set_and_forget_r(t, r_val, candles_override=bar_override)
            if changed:
                modified_count += 1

        if fixed_risk_pct is not None and fixed_risk_pct > 0:
            sim_pnl = sim_equity * (fixed_risk_pct / 100.0) * sim_r
            if abs(sim_pnl - pnl_real) > 0.01 and not changed:
                modified_count += 1
        elif changed:
            risk_usd = to_float(extract_field(t, "risk_amount_usd"))
            if risk_usd is not None and risk_usd > 0:
                sim_pnl = sim_r * risk_usd
            elif r_real is not None and abs(r_real) > 1e-6:
                sim_pnl = pnl_real * (sim_r / r_real)
            else:
                sim_pnl = pnl_real
        else:
            sim_pnl = pnl_real

        sim_equity += sim_pnl

        simulated_trades.append(
            {
                "id": str(extract_field(t, "id", "")),
                "symbol": sym,
                "direction": str(extract_field(t, "direction", "BUY") or "BUY").upper(),
                "status": "CLOSED",
                "session": sess,
                "open_time": open_dt,
                "close_time": close_dt,
                "net_pnl": sim_pnl,
                "rr_planned": extract_field(t, "rr_planned"),
                "rr_realized": sim_r,
                "holding_seconds": extract_field(t, "holding_seconds"),
                "entry_efficiency_pct": extract_field(t, "entry_efficiency_pct"),
                "exit_efficiency_pct": extract_field(t, "exit_efficiency_pct"),
                "stop_to_atr_ratio": extract_field(t, "stop_to_atr_ratio"),
                "data_source": extract_field(t, "data_source", "LIVE_EA"),
                "is_imported_history": extract_field(t, "is_imported_history", False),
                "analytics_weight": extract_field(t, "analytics_weight", 1.0),
            }
        )

    sim_stats = compute_backtest_stats(
        simulated_trades,
        starting_balance=starting_balance,
        source_scope=source_scope,
    )

    def _diff(key: str, digits: int = 4) -> float | None:
        a = sim_stats.get(key)
        b = real_stats.get(key)
        if a is None or b is None:
            return None
        return clean_float(float(a) - float(b), digits)

    return {
        "starting_balance": clean_float(starting_balance, 2),
        "real_curve": real_stats["equity_curve"],
        "simulated_curve": sim_stats["equity_curve"],
        "real_stats": {k: v for k, v in real_stats.items() if k != "equity_curve"},
        "simulated_stats": {k: v for k, v in sim_stats.items() if k != "equity_curve"},
        "excluded_trade_count": excluded_count,
        "modified_trade_count": modified_count,
        "delta": {
            "net_pnl_usd": _diff("net_pnl_usd", 2),
            "total_r": _diff("total_r", 4),
            "win_rate_pct": _diff("win_rate_pct", 2),
            "expectancy_r": _diff("expectancy_r", 4),
            "profit_factor": _diff("profit_factor", 4),
            "max_drawdown_usd": _diff("max_drawdown_usd", 2),
            "max_drawdown_r": _diff("max_drawdown_r", 4),
        },
    }
