from __future__ import annotations

import statistics
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.ai_gamification import (
    GamificationQuestBadge,
    RiskAndPropProfile,
    TraderDnaProfile,
)
from app.models.analytics import DailyReadiness, EconomicEvent
from app.models.trading import Trade, TradingAccount
from app.models.user import User
from app.services.economic_calendar import extract_symbol_currencies
from app.services.quant_engine import (
    CLOSED_TRADE_STATUSES,
    clean_float,
    compute_backtest_stats,
    ensure_utc,
    resolve_trade_r,
    to_float,
)


STARTER_PLAYBOOKS_BY_STYLE: dict[str, list[dict[str, Any]]] = {
    "SCALPING": [
        {
            "name": "Session Liquidity Sweep",
            "name_fa": "جمع‌آوری نقدینگی ابتدای سشن",
            "style_category": "SCALPING",
            "description": "High-precision stop-run reversal at previous session high/low with <= 15m confirmation.",
            "description_fa": "برگشت دقیق پس از شکار نقدینگی در سقف یا کف سشن قبلی با تایید تایم‌فریم ۱۵ دقیقه.",
            "preferred_sessions": ["LONDON", "OVERLAP", "NY"],
        },
        {
            "name": "Opening Drive Pullback",
            "name_fa": "اصلاح پس از حرکت بازگشایی سشن",
            "style_category": "SCALPING",
            "description": "Momentum continuation on first M5 pullback after London/NY killzone expansion.",
            "description_fa": "ادامه مومنتوم در اولین اصلاح ۵ دقیقه‌ای پس از شروع پرقدرت سشن لندن یا نیویورک.",
            "preferred_sessions": ["LONDON", "NY"],
        },
    ],
    "DAY_TRADING": [
        {
            "name": "HTF Trend Structure Continuation",
            "name_fa": "هم‌جهت با روند تایم‌فریم بالا",
            "style_category": "DAY_TRADING",
            "description": "Aligned H1/H4 trend pullback into institutional value zone on M15 entry.",
            "description_fa": "ورود در پولبک هم‌جهت با روند یک‌ساعته و چهارساعته در نواحی ارزشمند.",
            "preferred_sessions": ["LONDON", "OVERLAP"],
        },
        {
            "name": "PDH / PDL Break & Retest",
            "name_fa": "شکست و پولبک به سقف و کف روز قبل",
            "style_category": "DAY_TRADING",
            "description": "Previous day high/low breakout with clean structural retest and >= 2R target.",
            "description_fa": "شکست معتبر سقف یا کف روز گذشته همراه با پولبک تمیز و نسبت سود به ریسک بالای ۲.",
            "preferred_sessions": ["LONDON", "NY"],
        },
    ],
    "SWING": [
        {
            "name": "Weekly / Daily Orderblock Reversal",
            "name_fa": "برگشت از نواحی کلیدی روزانه و هفتگی",
            "style_category": "SWING",
            "description": "D1 liquidity sweep into H4 structural shift for multi-day 3R+ continuation.",
            "description_fa": "شکار نقدینگی در تایم روزانه و تغییر ساختار چهارساعته برای حرکت‌های چندروزه با بازده بالا.",
            "preferred_sessions": ["LONDON", "NY"],
        },
    ],
}


def _derive_quiz_psychology_metrics(answers: dict[str, Any]) -> dict[str, Any]:
    # Support flexible dict q1..q8 scores (1..5 or strings)
    numeric_scores: list[float] = []
    for k, v in answers.items():
        if k.startswith("q") and isinstance(v, (int, float)) and not isinstance(v, bool):
            numeric_scores.append(float(v))

    declared_patience = to_float(answers.get("patience_score")) or (
        statistics.mean(numeric_scores[:3]) * 20.0 if len(numeric_scores) >= 3 else 75.0
    )
    declared_stop_disc = to_float(answers.get("stop_discipline_score")) or (
        statistics.mean(numeric_scores[3:6]) * 20.0 if len(numeric_scores) >= 6 else 85.0
    )
    declared_tilt_ctrl = to_float(answers.get("tilt_control_score")) or (
        statistics.mean(numeric_scores[6:8]) * 20.0 if len(numeric_scores) >= 8 else 80.0
    )
    return {
        "self_reported_patience_pct": round(max(10.0, min(100.0, declared_patience)), 1),
        "self_reported_stop_discipline_pct": round(max(10.0, min(100.0, declared_stop_disc)), 1),
        "self_reported_tilt_control_pct": round(max(10.0, min(100.0, declared_tilt_ctrl)), 1),
    }


async def get_or_create_dna_profile(db: AsyncSession, user_id: UUID) -> TraderDnaProfile:
    dna = (
        await db.execute(select(TraderDnaProfile).where(TraderDnaProfile.user_id == user_id))
    ).scalar_one_or_none()
    if dna is None:
        dna = TraderDnaProfile(
            user_id=user_id,
            calibration_stage=0,
            total_tracked_trades=0,
            calibration_progress_pct=Decimal("0.00"),
            tone_preference="balanced",
        )
        db.add(dna)
        await db.flush()
    return dna


async def submit_onboarding_quiz(
    db: AsyncSession,
    user: User,
    quiz_payload: dict[str, Any],
) -> dict[str, Any]:
    dna = await get_or_create_dna_profile(db, user.id)
    style = str(quiz_payload.get("trading_style") or "DAY_TRADING").strip().upper()
    declared_risk = float(to_float(quiz_payload.get("declared_max_risk_pct")) or 1.0)
    declared_risk = max(0.1, min(10.0, declared_risk))
    psych = _derive_quiz_psychology_metrics(quiz_payload)

    declared_profile = {
        "trading_style": style,
        "timeframes": [str(x).upper() for x in (quiz_payload.get("timeframes") or ["M15", "H1"])],
        "markets": [str(x).upper() for x in (quiz_payload.get("markets") or ["EURUSD", "XAUUSD"])],
        "declared_max_risk_pct": round(declared_risk, 2),
        "preferred_sessions": [
            str(x).upper() for x in (quiz_payload.get("preferred_sessions") or ["LONDON", "NY"])
        ],
        "account_type": str(quiz_payload.get("account_type") or "personal").lower(),
        **psych,
    }

    if style == "SCALPING" and declared_risk > 1.5:
        archetype = "Aggressive Momentum Scalper"
    elif style == "SCALPING":
        archetype = "Session Liquidity Sniper"
    elif style == "SWING":
        archetype = "Patient Macro Swing Strategist"
    else:
        archetype = "Structured Intraday Executor"

    dna.onboarding_quiz_answers = quiz_payload
    dna.declared_profile = declared_profile
    dna.archetype_label = dna.archetype_label or archetype
    if quiz_payload.get("tone_preference"):
        dna.tone_preference = str(quiz_payload["tone_preference"]).lower()[:32]
    dna.last_recalibrated_at = datetime.now(timezone.utc)

    # Initialize baseline RiskAndPropProfile across user accounts
    accounts = (
        await db.execute(select(TradingAccount).where(TradingAccount.user_id == user.id))
    ).scalars().all()
    for acc in accounts:
        rp = (
            await db.execute(
                select(RiskAndPropProfile).where(RiskAndPropProfile.account_id == acc.id)
            )
        ).scalar_one_or_none()
        if rp is None:
            rp = RiskAndPropProfile(
                account_id=acc.id,
                daily_loss_limit_pct=Decimal("5.00"),
                max_total_dd_pct=Decimal("10.00"),
                max_risk_per_trade_pct=Decimal(str(round(declared_risk, 2))),
            )
            db.add(rp)
        else:
            rp.max_risk_per_trade_pct = Decimal(str(round(declared_risk, 2)))

    await db.flush()
    recommendations = STARTER_PLAYBOOKS_BY_STYLE.get(
        style, STARTER_PLAYBOOKS_BY_STYLE["DAY_TRADING"]
    )
    return {
        "dna_id": str(dna.id),
        "calibration_stage": dna.calibration_stage,
        "calibration_progress_pct": float(dna.calibration_progress_pct),
        "archetype_label": dna.archetype_label,
        "declared_profile": dna.declared_profile,
        "starter_playbooks": recommendations,
    }


def _friction_mode_for_stage(stage: int) -> str:
    if stage <= 0:
        return "ONBOARDING"
    if stage == 1:
        return "HIGH_TOUCH"
    if stage == 2:
        return "REALITY_CHECK"
    return "LOW_FRICTION_ANOMALY_ONLY"


async def compute_reality_gap(
    db: AsyncSession,
    user_id: UUID,
) -> dict[str, Any]:
    dna = await get_or_create_dna_profile(db, user_id)
    stmt = (
        select(Trade)
        .options(selectinload(Trade.interventions), selectinload(Trade.journal_entry))
        .where(Trade.user_id == user_id, Trade.status.in_(list(CLOSED_TRADE_STATUSES)))
        .order_by(Trade.close_time.asc().nulls_last(), Trade.open_time.asc().nulls_last())
    )
    closed_trades = list((await db.execute(stmt)).scalars().all())

    accounts = (
        await db.execute(select(TradingAccount).where(TradingAccount.user_id == user_id))
    ).scalars().all()
    avg_balance = (
        sum(float(a.current_balance or a.initial_balance or 10000.0) for a in accounts)
        / max(1, len(accounts))
        if accounts
        else 10000.0
    )

    declared = dna.declared_profile or {
        "declared_max_risk_pct": 1.0,
        "self_reported_patience_pct": 80.0,
        "self_reported_stop_discipline_pct": 85.0,
        "self_reported_tilt_control_pct": 80.0,
    }
    declared_risk = float(to_float(declared.get("declared_max_risk_pct")) or 1.0)

    bt = compute_backtest_stats(
        closed_trades,
        starting_balance=avg_balance,
        source_scope="WEIGHTED",
    )
    total = len(closed_trades)

    risk_pcts: list[float] = []
    sl_widened_trades = 0
    early_exit_trades = 0
    revenge_trades = 0
    discipline_scores: list[float] = []
    prev_loss_close: datetime | None = None

    for tr in closed_trades:
        rp = to_float(tr.risk_percent)
        if rp is None and tr.risk_amount_usd and avg_balance > 0:
            rp = (float(tr.risk_amount_usd) / avg_balance) * 100.0
        if rp is not None and rp > 0:
            risk_pcts.append(rp)

        ivs = list(tr.interventions or [])
        if any(iv.intervention_type == "SL_WIDENED" for iv in ivs):
            sl_widened_trades += 1

        rr = resolve_trade_r(tr)
        mfe_r = to_float(tr.rr_max_potential)
        if (
            rr is not None
            and rr > 0
            and mfe_r is not None
            and mfe_r >= 1.0
            and rr < mfe_r * 0.65
        ) or any(iv.intervention_type in {"MANUAL_EARLY_EXIT", "EARLY_BE"} for iv in ivs):
            if rr is not None and rr > 0:
                early_exit_trades += 1

        open_dt = ensure_utc(tr.open_time)
        close_dt = ensure_utc(tr.close_time) or open_dt
        if prev_loss_close is not None and open_dt is not None:
            if 0 <= (open_dt - prev_loss_close).total_seconds() < 300:
                revenge_trades += 1

        pnl = to_float(tr.net_pnl) or 0.0
        if (rr is not None and rr < 0) or (rr is None and pnl < 0):
            if close_dt is not None:
                prev_loss_close = close_dt

        if tr.discipline_score is not None:
            discipline_scores.append(float(tr.discipline_score))

    actual_avg_risk = statistics.mean(risk_pcts) if risk_pcts else declared_risk
    actual_max_risk = max(risk_pcts) if risk_pcts else declared_risk
    sl_widened_rate = (sl_widened_trades / total * 100.0) if total > 0 else 0.0
    win_total = max(1, bt["win_count"])
    early_exit_rate = (early_exit_trades / win_total * 100.0) if bt["win_count"] > 0 else 0.0
    revenge_rate = (revenge_trades / total * 100.0) if total > 0 else 0.0
    avg_disc = statistics.mean(discipline_scores) if discipline_scores else None

    observed_profile = {
        "closed_trades_analyzed": total,
        "actual_avg_risk_pct": clean_float(actual_avg_risk, 2),
        "max_risk_pct_observed": clean_float(actual_max_risk, 2),
        "sl_widened_rate_pct": clean_float(sl_widened_rate, 2),
        "early_exit_rate_pct": clean_float(early_exit_rate, 2),
        "revenge_reentry_rate_pct": clean_float(revenge_rate, 2),
        "disposition_ratio": bt["disposition_ratio"],
        "win_rate_pct": bt["win_rate_pct"],
        "expectancy_r": bt["expectancy_r"],
        "avg_discipline_score": clean_float(avg_disc, 1),
    }

    gaps: list[dict[str, Any]] = []
    if actual_avg_risk > declared_risk * 1.2:
        gaps.append(
            {
                "metric": "risk_per_trade",
                "severity": "HIGH" if actual_avg_risk > declared_risk * 1.5 else "MEDIUM",
                "declared_value": f"{declared_risk:.2f}%",
                "observed_value": f"{actual_avg_risk:.2f}%",
                "message_fa": f"شما ریسک مجاز را {declared_risk:.2f}٪ اعلام کردید، اما میانگین ریسک واقعی شما {actual_avg_risk:.2f}٪ است.",
                "message_en": f"You declared {declared_risk:.2f}% max risk, but live telemetry averages {actual_avg_risk:.2f}% per trade.",
            }
        )
    if sl_widened_rate >= 10.0:
        gaps.append(
            {
                "metric": "stop_discipline",
                "severity": "HIGH" if sl_widened_rate >= 25.0 else "MEDIUM",
                "declared_value": f"{declared.get('self_reported_stop_discipline_pct', 85)}%",
                "observed_value": f"{sl_widened_rate:.1f}% SL widened",
                "message_fa": f"در {sl_widened_rate:.1f}٪ معاملات استاپ‌لاس خود را بزرگ کرده‌اید (نقض دیسیپلین پلن).",
                "message_en": f"Stop-loss was widened in {sl_widened_rate:.1f}% of executed trades.",
            }
        )
    if early_exit_rate >= 40.0 or (bt["disposition_ratio"] is not None and bt["disposition_ratio"] > 1.5):
        gaps.append(
            {
                "metric": "patience_and_holding",
                "severity": "MEDIUM",
                "declared_value": f"{declared.get('self_reported_patience_pct', 80)}%",
                "observed_value": f"{early_exit_rate:.1f}% early exits",
                "message_fa": f"خروج زودهنگام از ترس در {early_exit_rate:.1f}٪ برنده‌ها ثبت شده است (نسبت دیسپوزیشن: {bt['disposition_ratio'] or '-'}x).",
                "message_en": f"Early fear-based exits occurred on {early_exit_rate:.1f}% of winning trades (disposition ratio: {bt['disposition_ratio'] or '-'}x).",
            }
        )
    if revenge_rate >= 10.0:
        gaps.append(
            {
                "metric": "tilt_control",
                "severity": "HIGH",
                "declared_value": f"{declared.get('self_reported_tilt_control_pct', 80)}%",
                "observed_value": f"{revenge_rate:.1f}% <5m re-entries",
                "message_fa": f"در {revenge_rate:.1f}٪ معاملات، کمتر از ۵ دقیقه پس از استاپ دوباره وارد بازار شده‌اید.",
                "message_en": f"{revenge_rate:.1f}% of entries happened under 5 minutes after a stop-out.",
            }
        )

    if total >= 30 and not gaps:
        calibrated_archetype = "Institutional Disciplined Executor"
    elif sl_widened_rate >= 25 or revenge_rate >= 15:
        calibrated_archetype = "High-Adrenaline Impulse Trader"
    elif early_exit_rate >= 50:
        calibrated_archetype = "Risk-Averse Early Profit Taker"
    else:
        calibrated_archetype = dna.archetype_label or "Calibrating Edge Trader"

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "total_trades_analyzed": total,
        "reality_gap_count": len(gaps),
        "gaps": gaps,
        "summary_fa": (
            f"آینه حقیقت ({total} معامله): {len(gaps)} شکاف میان خوداظهاری و عملکرد واقعی شناسایی شد."
            if gaps
            else f"آینه حقیقت ({total} معامله): رفتار اجرایی شما با پروفایل خوداظهاری هم‌راستاست."
        ),
        "summary_en": (
            f"Reality Mirror ({total} trades): {len(gaps)} measurable behavioral discrepancy(ies) detected."
            if gaps
            else f"Reality Mirror ({total} trades): execution telemetry aligns cleanly with your declared DNA."
        ),
    }

    dna.observed_profile = observed_profile
    dna.reality_gap_report = report
    if total >= 30:
        dna.archetype_label = calibrated_archetype
    dna.last_recalibrated_at = datetime.now(timezone.utc)
    await db.flush()
    return report


async def refresh_dna_calibration_stage(db: AsyncSession, user_id: UUID) -> dict[str, Any]:
    dna = await get_or_create_dna_profile(db, user_id)
    closed_count = int(
        (
            await db.execute(
                select(func.count(Trade.id)).where(
                    Trade.user_id == user_id,
                    Trade.status.in_(list(CLOSED_TRADE_STATUSES)),
                )
            )
        ).scalar()
        or 0
    )

    dna.total_tracked_trades = closed_count
    if closed_count >= 100:
        dna.calibration_stage = 3
        dna.calibration_progress_pct = Decimal("100.00")
    elif closed_count >= 30:
        dna.calibration_stage = 2
        pct = min(100.0, 30.0 + ((closed_count - 30) / 70.0) * 70.0)
        dna.calibration_progress_pct = Decimal(str(round(pct, 2)))
    elif closed_count >= 1:
        dna.calibration_stage = 1
        pct = min(30.0, (closed_count / 30.0) * 30.0)
        dna.calibration_progress_pct = Decimal(str(round(pct, 2)))
    else:
        dna.calibration_stage = 0
        dna.calibration_progress_pct = Decimal("0.00")

    dna.last_recalibrated_at = datetime.now(timezone.utc)
    if dna.calibration_stage >= 2:
        await compute_reality_gap(db, user_id)
    else:
        await db.flush()

    return {
        "calibration_stage": dna.calibration_stage,
        "total_tracked_trades": dna.total_tracked_trades,
        "calibration_progress_pct": float(dna.calibration_progress_pct),
        "friction_mode": _friction_mode_for_stage(dna.calibration_stage),
        "archetype_label": dna.archetype_label,
        "declared_profile": dna.declared_profile,
        "observed_profile": dna.observed_profile,
        "reality_gap_report": dna.reality_gap_report,
        "tone_preference": dna.tone_preference,
    }


def should_suppress_repetitive_prompts(
    dna: TraderDnaProfile | None,
    discipline_score: int | None,
    tilt_score: int = 0,
    has_bad_intervention: bool = False,
) -> bool:
    if dna is None or dna.calibration_stage < 3:
        return False
    is_clean = (
        (discipline_score is None or discipline_score >= 80)
        and tilt_score < 50
        and not has_bad_intervention
    )
    return is_clean


async def upsert_daily_readiness(
    db: AsyncSession,
    user_id: UUID,
    sleep_score: int,
    stress_score: int,
    focus_score: int,
    notes: str | None = None,
    checked_in_via: str = "WEB",
) -> dict[str, Any]:
    today = datetime.now(timezone.utc).date()
    readiness_index = int(
        round((sleep_score * 0.35 + (11 - stress_score) * 0.30 + focus_score * 0.35) * 10)
    )
    readiness_index = max(0, min(100, readiness_index))

    active_quest = (
        await db.execute(
            select(GamificationQuestBadge)
            .where(
                GamificationQuestBadge.user_id == user_id,
                GamificationQuestBadge.item_type == "QUEST",
                GamificationQuestBadge.status == "ACTIVE",
            )
            .limit(1)
        )
    ).scalar_one_or_none()

    if readiness_index < 55:
        focus_rule = "Readiness below 55%: reduce size to 0.5x and execute A+ setups only."
        focus_rule_fa = "آمادگی زیر ۵۵٪ است: حجم معاملات را نصف کنید و فقط ستاپ‌های درجه یک را بگیرید."
    elif active_quest is not None:
        focus_rule = f"Active Quest: {active_quest.title} ({active_quest.progress_current}/{active_quest.progress_target})"
        focus_rule_fa = f"چالش فعال امروز: {active_quest.title} ({active_quest.progress_current} از {active_quest.progress_target})"
    else:
        focus_rule = "Zero SL widening, honor hard daily loss limit, and respect news blackout."
        focus_rule_fa = "بدون جابه‌جایی حد ضرر به سمت ضرر، رعایت سقف ضرر روزانه و پرهیز از معامله هنگام خبر مهم."

    row_values = {
        "user_id": user_id,
        "trade_date": today,
        "sleep_score": sleep_score,
        "stress_score": stress_score,
        "focus_score": focus_score,
        "readiness_index": readiness_index,
        "daily_focus_rule": focus_rule,
        "notes": notes,
        "checked_in_via": checked_in_via.upper()[:24],
    }

    existing = (
        await db.execute(
            select(DailyReadiness).where(
                DailyReadiness.user_id == user_id,
                DailyReadiness.trade_date == today,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        existing = DailyReadiness(**row_values)
        db.add(existing)
    else:
        for k, v in row_values.items():
            if k not in {"user_id", "trade_date"}:
                setattr(existing, k, v)
    await db.flush()
    return await get_today_readiness(db, user_id)


async def get_today_readiness(db: AsyncSession, user_id: UUID) -> dict[str, Any]:
    today = datetime.now(timezone.utc).date()
    row = (
        await db.execute(
            select(DailyReadiness).where(
                DailyReadiness.user_id == user_id,
                DailyReadiness.trade_date == today,
            )
        )
    ).scalar_one_or_none()

    active_quests = (
        await db.execute(
            select(GamificationQuestBadge).where(
                GamificationQuestBadge.user_id == user_id,
                GamificationQuestBadge.item_type == "QUEST",
                GamificationQuestBadge.status == "ACTIVE",
            )
        )
    ).scalars().all()

    symbols = (
        await db.execute(
            select(Trade.symbol).where(Trade.user_id == user_id).distinct().limit(20)
        )
    ).scalars().all()
    currencies: set[str] = {"USD", "EUR"}
    for s in symbols:
        currencies.update(extract_symbol_currencies(s))

    now = datetime.now(timezone.utc)
    day_end = now + timedelta(hours=24)
    events = (
        await db.execute(
            select(EconomicEvent)
            .where(
                EconomicEvent.currency.in_(sorted(currencies)),
                EconomicEvent.impact.in_(["HIGH", "MEDIUM"]),
                EconomicEvent.event_time >= now - timedelta(minutes=30),
                EconomicEvent.event_time <= day_end,
            )
            .order_by(EconomicEvent.event_time.asc())
            .limit(15)
        )
    ).scalars().all()

    rule_en = row.daily_focus_rule if row else (
        f"Active Quest: {active_quests[0].title}" if active_quests else "Complete 30s pre-market check-in before trading."
    )
    rule_fa = (
        f"چالش فعال: {active_quests[0].title}"
        if (not row and active_quests)
        else (
            "فرم ۳۰ ثانیه‌ای آمادگی پیش از بازار را تکمیل کنید."
            if not row
            else (
                "آمادگی زیر ۵۵٪ است: حجم را نصف کنید و فقط ستاپ‌های درجه یک را معامله کنید."
                if row.readiness_index < 55
                else (
                    f"چالش فعال: {active_quests[0].title}"
                    if active_quests
                    else "حد ضرر را جابه‌جا نکنید، به سقف ضرر روزانه پایبند بمانید و در زمان خبرهای مهم معامله نکنید."
                )
            )
        )
    )
    return {
        "trade_date": today.isoformat(),
        "checked_in": row is not None,
        "sleep_score": row.sleep_score if row else None,
        "stress_score": row.stress_score if row else None,
        "focus_score": row.focus_score if row else None,
        "readiness_index": row.readiness_index if row else None,
        "daily_focus_rule": rule_en,
        "daily_focus_rule_en": rule_en,
        "daily_focus_rule_fa": rule_fa,
        "notes": row.notes if row else None,
        "checked_in_via": row.checked_in_via if row else None,
        "active_quests": [
            {
                "id": str(q.id),
                "code": q.code,
                "title": q.title,
                "progress_current": q.progress_current,
                "progress_target": q.progress_target,
                "xp_reward": q.xp_reward,
            }
            for q in active_quests
        ],
        "upcoming_news": [
            {
                "id": str(ev.id),
                "event_time": ensure_utc(ev.event_time).isoformat() if ev.event_time else None,
                "currency": ev.currency,
                "impact": ev.impact,
                "title": ev.title,
            }
            for ev in events
        ],
    }
