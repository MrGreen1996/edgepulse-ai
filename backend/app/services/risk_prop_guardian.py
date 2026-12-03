from __future__ import annotations

import statistics
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.redis import RedisManager
from app.models.ai_gamification import GamificationProfile, RiskAndPropProfile
from app.models.analytics import EconomicEvent
from app.models.ea import EaCommandQueue
from app.models.trading import Trade, TradingAccount
from app.services.economic_calendar import extract_symbol_currencies
from app.services.notification_hub import NotificationDispatcher
from app.services.quant_engine import CLOSED_TRADE_STATUSES, clean_float, ensure_utc, to_float


def _resolve_tz(tz_name: str | None) -> timezone | ZoneInfo:
    if not tz_name:
        return timezone.utc
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return timezone.utc


async def activate_hard_lock(
    db: AsyncSession,
    account: TradingAccount,
    duration_minutes: int = 30,
    reason: str = "MANUAL_COOLDOWN",
    redis_mgr: RedisManager | None = None,
) -> EaCommandQueue:
    now = datetime.now(timezone.utc)
    until_dt = now + timedelta(minutes=max(1, duration_minutes))
    account.is_hard_locked = True
    account.hard_lock_until = until_dt
    account.hard_lock_reason = reason

    cmd = EaCommandQueue(
        account_id=account.id,
        command_type="HARD_LOCK_CLOSE_ALL",
        payload={
            "reason": reason,
            "duration_minutes": duration_minutes,
            "hard_lock_until": until_dt.isoformat(),
        },
        status="PENDING",
    )
    db.add(cmd)
    await db.flush()

    if redis_mgr is not None:
        dispatcher = NotificationDispatcher(redis_mgr)
        await dispatcher.dispatch_risk_event(
            db=db,
            user_id=account.user_id,
            event_type="risk.hard_locked",
            payload={
                "account_id": str(account.id),
                "command_id": str(cmd.id),
                "reason": reason,
                "duration_minutes": duration_minutes,
                "hard_lock_until": until_dt.isoformat(),
            },
        )
    return cmd


async def disable_hard_lock(
    db: AsyncSession,
    account: TradingAccount,
    redis_mgr: RedisManager | None = None,
) -> EaCommandQueue:
    account.is_hard_locked = False
    account.hard_lock_until = None
    account.hard_lock_reason = None

    cmd = EaCommandQueue(
        account_id=account.id,
        command_type="DISABLE_LOCK",
        payload={"unlocked_at": datetime.now(timezone.utc).isoformat()},
        status="PENDING",
    )
    db.add(cmd)
    await db.flush()

    if redis_mgr is not None:
        dispatcher = NotificationDispatcher(redis_mgr)
        await dispatcher.dispatch_risk_event(
            db=db,
            user_id=account.user_id,
            event_type="risk.unlocked",
            payload={
                "account_id": str(account.id),
                "command_id": str(cmd.id),
            },
        )
    return cmd


async def evaluate_account_risk_and_tilt(
    db: AsyncSession,
    account_id: UUID,
    floating_pnl: float | None = None,
    redis_mgr: RedisManager | None = None,
    emit_alerts: bool = True,
) -> dict[str, Any]:
    account = await db.get(TradingAccount, account_id)
    if account is None:
        return {}

    now = datetime.now(timezone.utc)

    # Auto-unlock expired Hard Lock cleanly on heartbeat/eval
    if account.is_hard_locked and account.hard_lock_until is not None:
        if ensure_utc(account.hard_lock_until) <= now:
            await disable_hard_lock(db, account, redis_mgr=redis_mgr)

    profile = (
        await db.execute(
            select(RiskAndPropProfile).where(RiskAndPropProfile.account_id == account.id)
        )
    ).scalar_one_or_none()
    if profile is None:
        profile = RiskAndPropProfile(account_id=account.id)
        db.add(profile)
        await db.flush()

    gp = (
        await db.execute(
            select(GamificationProfile).where(GamificationProfile.user_id == account.user_id)
        )
    ).scalar_one_or_none()
    if gp is None:
        gp = GamificationProfile(user_id=account.user_id)
        db.add(gp)
        await db.flush()

    trades = list(
        (
            await db.execute(
                select(Trade)
                .options(selectinload(Trade.interventions))
                .where(Trade.account_id == account.id)
                .order_by(Trade.open_time.asc().nulls_last(), Trade.created_at.asc())
            )
        )
        .scalars()
        .all()
    )

    reset_tz = _resolve_tz(profile.reset_timezone)
    today_local = now.astimezone(reset_tz).date()

    init_bal = float(account.initial_balance or 0)
    cur_bal = float(account.current_balance or init_bal or 0)
    cur_eq = float(account.current_equity or cur_bal or 0)
    if init_bal <= 0:
        init_bal = max(cur_bal, cur_eq, 10000.0)
    if cur_bal <= 0 and cur_eq <= 0:
        cur_bal = init_bal
        cur_eq = init_bal

    basis = (profile.dd_calculation_basis or "higher_of_both").lower()
    closed_trades = [t for t in trades if t.status in CLOSED_TRADE_STATUSES]

    today_realized_pnl = 0.0
    prior_realized_pnl = 0.0
    daily_pnl_map: dict[Any, float] = {}
    for tr in closed_trades:
        ref_dt = ensure_utc(tr.close_time) or ensure_utc(tr.open_time) or ensure_utc(tr.created_at)
        pnl = to_float(tr.net_pnl) or 0.0
        if ref_dt is not None:
            d_local = ref_dt.astimezone(reset_tz).date()
            daily_pnl_map[d_local] = daily_pnl_map.get(d_local, 0.0) + pnl
            if d_local == today_local:
                today_realized_pnl += pnl
            elif d_local < today_local:
                prior_realized_pnl += pnl

    day_start_bal = max(init_bal + prior_realized_pnl, cur_bal - today_realized_pnl, 1.0)
    effective_floating = floating_pnl if floating_pnl is not None else (cur_eq - cur_bal)

    if basis == "balance":
        day_base = max(day_start_bal, 1.0)
        day_pnl = today_realized_pnl
        total_ref = init_bal
        total_curr = cur_bal
    elif basis == "equity":
        day_base = max(day_start_bal, 1.0)
        day_pnl = today_realized_pnl + effective_floating
        total_ref = init_bal
        total_curr = cur_eq
    elif basis == "trailing_eod":
        running_eod = init_bal
        peak_eod = init_bal
        for d_key in sorted(k for k in daily_pnl_map if k < today_local):
            running_eod += daily_pnl_map[d_key]
            peak_eod = max(peak_eod, running_eod)
        day_base = max(peak_eod, day_start_bal, 1.0)
        day_pnl = today_realized_pnl + min(0.0, effective_floating)
        total_ref = peak_eod
        total_curr = min(cur_bal, cur_eq) if effective_floating < 0 else cur_bal
    else:  # higher_of_both
        day_base = max(day_start_bal, init_bal, 1.0)
        day_pnl = min(today_realized_pnl, today_realized_pnl + effective_floating)
        total_ref = max(init_bal, cur_bal)
        total_curr = min(cur_bal, cur_eq)

    daily_dd_pct = max(0.0, (-day_pnl / day_base) * 100.0) if day_pnl < 0 else 0.0
    daily_limit_pct = max(0.1, float(profile.daily_loss_limit_pct or Decimal("5.00")))
    daily_dd_used_ratio = daily_dd_pct / daily_limit_pct
    daily_hp_remaining_pct = max(0.0, min(100.0, (1.0 - daily_dd_used_ratio) * 100.0))

    total_dd_pct = max(0.0, ((total_ref - total_curr) / max(total_ref, 1.0)) * 100.0)
    max_total_limit = max(0.1, float(profile.max_total_dd_pct or Decimal("10.00")))
    total_dd_used_ratio = total_dd_pct / max_total_limit

    phase_target = to_float(profile.phase_target_pct)
    net_gain_pct = ((cur_eq - init_bal) / max(init_bal, 1.0)) * 100.0
    phase_progress_pct = (
        max(0.0, min(100.0, (net_gain_pct / phase_target) * 100.0))
        if phase_target and phase_target > 0
        else None
    )

    # Prop consistency rule check (max single winning day / total positive net profit)
    total_pos_profit = sum(v for v in daily_pnl_map.values() if v > 0)
    max_day_profit = max((v for v in daily_pnl_map.values() if v > 0), default=0.0)
    net_overall = sum(daily_pnl_map.values())
    consistency_share_pct = (
        clean_float((max_day_profit / max(total_pos_profit, 1e-6)) * 100.0, 2)
        if net_overall > 0 and total_pos_profit > 0
        else 0.0
    )
    cons_rule = to_float(profile.consistency_rule_pct)
    consistency_ok = True
    if cons_rule is not None and cons_rule > 0 and consistency_share_pct is not None:
        consistency_ok = consistency_share_pct <= cons_rule

    # News Blackout check
    active_currencies: set[str] = {"USD", "EUR"}
    for tr in trades[-20:]:
        active_currencies.update(extract_symbol_currencies(tr.symbol))

    blackout_mins = int(profile.news_restriction_mins or 2)
    upcoming_news = (
        await db.execute(
            select(EconomicEvent)
            .where(
                EconomicEvent.currency.in_(sorted(active_currencies)),
                EconomicEvent.impact == "HIGH",
                EconomicEvent.event_time >= now - timedelta(minutes=blackout_mins),
                EconomicEvent.event_time <= now + timedelta(hours=6),
            )
            .order_by(EconomicEvent.event_time.asc())
        )
    ).scalars().all()

    in_news_blackout = False
    next_high_news_mins: float | None = None
    next_high_news_title: str | None = None
    for ev in upcoming_news:
        ev_dt = ensure_utc(ev.event_time)
        if ev_dt is None:
            continue
        delta_m = (ev_dt - now).total_seconds() / 60.0
        if next_high_news_mins is None:
            next_high_news_mins = clean_float(delta_m, 1)
            next_high_news_title = ev.title
        if abs(delta_m) <= blackout_mins:
            in_news_blackout = True

    # 4-signal Real-Time Tilt Detector
    tilt_signals: list[dict[str, Any]] = []
    tilt_score = 0

    all_recent = sorted(
        trades,
        key=lambda t: ensure_utc(t.open_time) or ensure_utc(t.created_at) or datetime(1970, 1, 1, tzinfo=timezone.utc),
    )
    volumes = [float(t.volume_lots) for t in all_recent[:-1] if t.volume_lots and float(t.volume_lots) > 0]
    avg_vol = statistics.mean(volumes) if volumes else None

    if len(all_recent) >= 2:
        latest = all_recent[-1]
        prev = all_recent[-2]
        prev_pnl = to_float(prev.net_pnl)
        prev_close = ensure_utc(prev.close_time)
        latest_open = ensure_utc(latest.open_time)
        if prev_pnl is not None and prev_pnl < 0 and prev_close and latest_open:
            gap_s = (latest_open - prev_close).total_seconds()
            if 0 <= gap_s < 300:
                tilt_score += 30
                tilt_signals.append(
                    {
                        "code": "FAST_REENTRY_AFTER_LOSS",
                        "severity": "HIGH",
                        "points": 30,
                        "gap_seconds": int(gap_s),
                        "detail": f"Re-entered {int(gap_s)}s (<5m) after closed loss",
                        "detail_fa": f"ورود مجدد تنها {int(gap_s)} ثانیه (<۵ دقیقه) پس از معامله زیان‌ده",
                        "detail_en": f"Re-entered {int(gap_s)}s (<5m) after closed loss",
                    }
                )

        latest_vol = float(latest.volume_lots) if latest.volume_lots else 0.0
        if avg_vol and avg_vol > 0 and latest_vol >= 1.5 * avg_vol:
            ratio = round(latest_vol / avg_vol, 2)
            tilt_score += 30
            tilt_signals.append(
                {
                    "code": "VOLUME_SPIKE_MARTINGALE",
                    "severity": "HIGH",
                    "points": 30,
                    "ratio": ratio,
                    "detail": f"Lot size {ratio}x rolling average ({latest_vol:.2f} lots)",
                    "detail_fa": f"جهش ناگهانی حجم به {ratio} برابر میانگین ({latest_vol:.2f} لات)",
                    "detail_en": f"Lot size {ratio}x rolling average ({latest_vol:.2f} lots)",
                }
            )

    if all_recent and profile.allowed_trading_hours:
        latest_open = ensure_utc(all_recent[-1].open_time)
        sh = profile.allowed_trading_hours.get("start_hour")
        eh = profile.allowed_trading_hours.get("end_hour")
        if latest_open is not None and sh is not None and eh is not None:
            hr = latest_open.hour
            outside = (hr < int(sh) or hr >= int(eh)) if int(sh) <= int(eh) else (int(eh) <= hr < int(sh))
            if outside:
                tilt_score += 20
                tilt_signals.append(
                    {
                        "code": "OUTSIDE_ALLOWED_HOURS",
                        "severity": "MEDIUM",
                        "points": 20,
                        "hour_utc": hr,
                        "detail": f"Opened at {hr:02d}:00 UTC outside {int(sh):02d}:00-{int(eh):02d}:00",
                        "detail_fa": f"ورود در ساعت {hr:02d}:00 UTC خارج از پنجره مجاز ({int(sh):02d}:00 تا {int(eh):02d}:00)",
                        "detail_en": f"Opened at {hr:02d}:00 UTC outside {int(sh):02d}:00-{int(eh):02d}:00",
                    }
                )

    widened_today = 0
    for tr in trades:
        for iv in tr.interventions or []:
            iv_dt = ensure_utc(iv.event_time)
            if iv.intervention_type == "SL_WIDENED" and iv_dt and iv_dt.astimezone(reset_tz).date() == today_local:
                widened_today += 1
    if widened_today > 0:
        pts = min(50, widened_today * 25)
        tilt_score += pts
        tilt_signals.append(
            {
                "code": "SL_WIDENED_TODAY",
                "severity": "HIGH",
                "points": pts,
                "count": widened_today,
                "detail": f"Stop-loss widened {widened_today} time(s) today",
                "detail_fa": f"عریض کردن حد ضرر به تعداد {widened_today} بار در روز جاری",
                "detail_en": f"Stop-loss widened {widened_today} time(s) today",
            }
        )

    consec_losses = 0
    for tr in reversed(closed_trades):
        if (to_float(tr.net_pnl) or 0.0) < 0:
            consec_losses += 1
        else:
            break
    if consec_losses >= 3:
        tilt_score += 20
        tilt_signals.append(
            {
                "code": "CONSECUTIVE_LOSSES",
                "severity": "MEDIUM",
                "points": 20,
                "count": consec_losses,
                "detail": f"{consec_losses} consecutive losing trades",
                "detail_fa": f"{consec_losses} معامله زیان‌ده پیاپی",
                "detail_en": f"{consec_losses} consecutive losing trades",
            }
        )

    tilt_score = max(0, min(100, tilt_score))

    gp.daily_hp_remaining_pct = Decimal(str(round(daily_hp_remaining_pct, 2)))
    gp.tilt_meter_score = tilt_score

    auto_triggered_lock = False
    if (daily_dd_used_ratio >= 0.90 or total_dd_used_ratio >= 0.90) and not account.is_hard_locked:
        if (profile.enforcement_mode or "SOFT_ALERT").upper() == "HARD_LOCK":
            await activate_hard_lock(
                db=db,
                account=account,
                duration_minutes=int(profile.cooldown_minutes_default or 30),
                reason="PROP_GUARD_90_PCT_DD_BREACH",
                redis_mgr=redis_mgr if emit_alerts else None,
            )
            auto_triggered_lock = True
        elif emit_alerts and redis_mgr is not None:
            dispatcher = NotificationDispatcher(redis_mgr)
            await dispatcher.dispatch_risk_event(
                db=db,
                user_id=account.user_id,
                event_type="risk.alert",
                payload={
                    "account_id": str(account.id),
                    "daily_dd_pct": clean_float(daily_dd_pct, 2),
                    "daily_hp_remaining_pct": clean_float(daily_hp_remaining_pct, 2),
                    "total_dd_pct": clean_float(total_dd_pct, 2),
                    "tilt_score": tilt_score,
                    "cooldown_minutes": int(profile.cooldown_minutes_default or 30),
                    "severity": "CRITICAL",
                },
            )
    elif emit_alerts and redis_mgr is not None and (daily_dd_used_ratio >= 0.70 or tilt_score >= 65):
        dispatcher = NotificationDispatcher(redis_mgr)
        ev_name = "tilt.alert" if tilt_score >= 65 else "risk.alert"
        await dispatcher.dispatch_risk_event(
            db=db,
            user_id=account.user_id,
            event_type=ev_name,
            payload={
                "account_id": str(account.id),
                "daily_dd_pct": clean_float(daily_dd_pct, 2),
                "daily_hp_remaining_pct": clean_float(daily_hp_remaining_pct, 2),
                "total_dd_pct": clean_float(total_dd_pct, 2),
                "tilt_score": tilt_score,
                "tilt_signals": tilt_signals,
                "cooldown_minutes": int(profile.cooldown_minutes_default or 30),
                "severity": "WARNING",
            },
        )

    await db.flush()
    return {
        "account_id": str(account.id),
        "dd_calculation_basis": basis,
        "daily_dd_pct": clean_float(daily_dd_pct, 2),
        "daily_loss_limit_pct": clean_float(daily_limit_pct, 2),
        "daily_hp_remaining_pct": clean_float(daily_hp_remaining_pct, 2),
        "total_dd_pct": clean_float(total_dd_pct, 2),
        "max_total_dd_pct": clean_float(max_total_limit, 2),
        "phase_progress_pct": clean_float(phase_progress_pct, 2),
        "consistency_max_day_share_pct": consistency_share_pct,
        "consistency_ok": consistency_ok,
        "in_news_blackout": in_news_blackout,
        "next_high_news_mins": next_high_news_mins,
        "next_high_news_title": next_high_news_title,
        "tilt_meter_score": tilt_score,
        "tilt_signals": tilt_signals,
        "consecutive_losses": consec_losses,
        "enforcement_mode": profile.enforcement_mode,
        "is_hard_locked": account.is_hard_locked,
        "hard_lock_until": ensure_utc(account.hard_lock_until).isoformat() if account.hard_lock_until else None,
        "hard_lock_reason": account.hard_lock_reason,
        "auto_triggered_lock": auto_triggered_lock,
    }
