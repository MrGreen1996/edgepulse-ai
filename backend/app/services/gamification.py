from __future__ import annotations

import statistics
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.ai_gamification import (
    GamificationProfile,
    GamificationQuestBadge,
    RiskAndPropProfile,
)
from app.models.trading import Trade, TradeIntervention, TradeJournalEntry, TradingAccount
from app.models.user import User
from app.services.quant_engine import (
    CLOSED_TRADE_STATUSES,
    clean_float,
    ensure_utc,
    resolve_trade_r,
    to_float,
)


def compute_level_rank(xp: int) -> str:
    if xp >= 5000:
        return "Institutional"
    if xp >= 2500:
        return "Quant"
    if xp >= 1000:
        return "Disciplined"
    if xp >= 300:
        return "Apprentice"
    return "Rookie"


def compute_league_tier(xp: int) -> str:
    if xp >= 5000:
        return "Obsidian"
    if xp >= 2500:
        return "Diamond"
    if xp >= 1000:
        return "Gold"
    if xp >= 300:
        return "Silver"
    return "Bronze"


def _is_within_allowed_hours(
    open_time: datetime | None,
    allowed_cfg: dict[str, Any] | None,
) -> bool:
    if not open_time or not allowed_cfg:
        return True
    utc_dt = ensure_utc(open_time)
    if utc_dt is None:
        return True
    start_h = allowed_cfg.get("start_hour")
    end_h = allowed_cfg.get("end_hour")
    if start_h is None or end_h is None:
        return True
    try:
        sh = int(start_h)
        eh = int(end_h)
    except (TypeError, ValueError):
        return True
    hr = utc_dt.hour
    if sh <= eh:
        return sh <= hr < eh
    return hr >= sh or hr < eh


def compute_trade_discipline_score(
    trade: Trade,
    journal: TradeJournalEntry | None,
    interventions: list[TradeIntervention],
    risk_profile: RiskAndPropProfile | None,
    account_balance: float,
    prev_loss_close_time: datetime | None,
    in_news_blackout: bool = False,
) -> dict[str, Any]:
    """5-component process-only score (0..100). NEVER rewards USD PnL."""
    max_risk = float(risk_profile.max_risk_per_trade_pct) if risk_profile else 1.0
    if max_risk <= 0:
        max_risk = 1.0

    has_initial_sl = trade.initial_sl is not None and trade.initial_sl > 0
    obs_risk_pct = to_float(trade.risk_percent)
    if obs_risk_pct is None and trade.risk_amount_usd and account_balance > 0:
        obs_risk_pct = (float(trade.risk_amount_usd) / account_balance) * 100.0
    if obs_risk_pct is None and has_initial_sl and trade.actual_entry_price is not None:
        # Rough fallback if EA didn't send risk_percent yet: assume standard within plan when SL set
        obs_risk_pct = max_risk * 0.9

    severe_risk_violation = bool(
        not has_initial_sl or (obs_risk_pct is not None and obs_risk_pct > (1.5 * max_risk))
    )
    if severe_risk_violation:
        c1_risk_sl = 0
    elif obs_risk_pct is not None and obs_risk_pct > max_risk:
        c1_risk_sl = 12
    else:
        c1_risk_sl = 25

    sl_widened_count = sum(1 for iv in interventions if iv.intervention_type == "SL_WIDENED")
    has_bad_intervention = sl_widened_count > 0
    emotions = (
        {str(e).upper() for e in (journal.emotion_before or []) + (journal.emotion_during or [])}
        if journal
        else set()
    )
    early_emotional_exit = any(
        iv.intervention_type == "MANUAL_EARLY_EXIT" for iv in interventions
    ) and bool(emotions & {"FEAR", "GREED", "TILT", "REVENGE"})

    c2_plan = 25
    if sl_widened_count > 0:
        c2_plan -= 20
    if early_emotional_exit:
        c2_plan -= 10
    if journal and journal.exit_reason == "NOT_FOLLOWING_PLAN":
        c2_plan = 0
    c2_plan = max(0, c2_plan)

    open_dt = ensure_utc(trade.open_time)
    allowed_hours_ok = _is_within_allowed_hours(
        open_dt, risk_profile.allowed_trading_hours if risk_profile else None
    )
    revenge_reentry = False
    if prev_loss_close_time is not None and open_dt is not None:
        gap = (open_dt - ensure_utc(prev_loss_close_time)).total_seconds()
        if 0 <= gap < 300:
            revenge_reentry = True

    c3_timing = 20
    if not allowed_hours_ok:
        c3_timing -= 6
    if in_news_blackout:
        c3_timing -= 8
    if revenge_reentry:
        c3_timing -= 12
    c3_timing = max(0, c3_timing)

    c4_journal = 15 if (journal is not None and journal.is_completed) else 0

    grade_points_map = {"A+": 15.0, "A": 12.0, "B": 8.0, "C": 3.0}
    grade_pts = grade_points_map.get(journal.setup_grade or "", 0.0) if journal else 0.0
    vision_score = (
        to_float((journal.ai_vision_audit or {}).get("alignment_score"))
        if (journal and isinstance(journal.ai_vision_audit, dict))
        else None
    )
    if journal and journal.setup_grade and vision_score is not None:
        c5_playbook = int(round((grade_pts + (vision_score / 100.0) * 15.0) / 2.0))
    elif journal and journal.setup_grade:
        c5_playbook = int(round(grade_pts))
    elif vision_score is not None:
        c5_playbook = int(round((vision_score / 100.0) * 15.0))
    else:
        c5_playbook = 0
    c5_playbook = max(0, min(15, c5_playbook))

    total_score = max(0, min(100, c1_risk_sl + c2_plan + c3_timing + c4_journal + c5_playbook))
    severe_violation = bool(severe_risk_violation or sl_widened_count > 0 or revenge_reentry)

    if total_score < 50 or severe_violation:
        target_xp = -25
    elif total_score >= 85:
        target_xp = 50
    elif total_score >= 65:
        target_xp = 25
    else:
        target_xp = 0

    return {
        "discipline_score": total_score,
        "target_xp_delta": target_xp,
        "severe_violation": severe_violation,
        "has_bad_intervention": has_bad_intervention,
        "revenge_reentry": revenge_reentry,
        "components": {
            "risk_and_sl": c1_risk_sl,
            "plan_adherence": c2_plan,
            "timing_news_tilt": c3_timing,
            "journal_completion": c4_journal,
            "playbook_and_vision": c5_playbook,
        },
    }


async def _award_badge_once(
    db: AsyncSession,
    user_id: UUID,
    code: str,
    title: str,
    description: str,
    xp_reward: int,
) -> bool:
    exists = (
        await db.execute(
            select(GamificationQuestBadge.id).where(
                GamificationQuestBadge.user_id == user_id,
                GamificationQuestBadge.item_type == "BADGE",
                GamificationQuestBadge.code == code,
            )
        )
    ).scalar_one_or_none()
    if exists is not None:
        return False
    badge = GamificationQuestBadge(
        user_id=user_id,
        item_type="BADGE",
        code=code,
        title=title,
        description=description,
        progress_current=1,
        progress_target=1,
        status="EARNED",
        xp_reward=xp_reward,
        earned_at=datetime.now(timezone.utc),
    )
    db.add(badge)
    return True


async def evaluate_and_apply_trade_gamification(
    db: AsyncSession,
    trade_id: UUID,
) -> dict[str, Any] | None:
    stmt = (
        select(Trade)
        .options(selectinload(Trade.journal_entry), selectinload(Trade.interventions))
        .where(Trade.id == trade_id)
    )
    trade = (await db.execute(stmt)).scalar_one_or_none()
    if trade is None:
        return None

    acc = await db.get(TradingAccount, trade.account_id)
    risk_profile = (
        await db.execute(
            select(RiskAndPropProfile).where(RiskAndPropProfile.account_id == trade.account_id)
        )
    ).scalar_one_or_none()

    prev_loss_stmt = (
        select(Trade.close_time)
        .where(
            Trade.account_id == trade.account_id,
            Trade.id != trade.id,
            Trade.status.in_(list(CLOSED_TRADE_STATUSES)),
            Trade.net_pnl < 0,
            Trade.close_time.is_not(None),
        )
        .order_by(Trade.close_time.desc())
        .limit(1)
    )
    if trade.open_time is not None:
        prev_loss_stmt = prev_loss_stmt.where(Trade.close_time <= trade.open_time)
    prev_loss = (await db.execute(prev_loss_stmt)).scalar_one_or_none()

    in_news_blackout = False
    if isinstance(trade.news_proximity, dict) and risk_profile is not None:
        abs_min = to_float(trade.news_proximity.get("abs_minutes_to_event"))
        if (
            abs_min is not None
            and trade.news_proximity.get("nearest_event_impact") == "HIGH"
            and abs_min <= float(risk_profile.news_restriction_mins)
        ):
            in_news_blackout = True

    bal = float(acc.current_balance or acc.initial_balance or 10000.0) if acc else 10000.0
    result = compute_trade_discipline_score(
        trade=trade,
        journal=trade.journal_entry,
        interventions=list(trade.interventions or []),
        risk_profile=risk_profile,
        account_balance=bal,
        prev_loss_close_time=prev_loss,
        in_news_blackout=in_news_blackout,
    )

    is_first_scoring = trade.discipline_score is None
    trade.discipline_score = result["discipline_score"]

    profile = (
        await db.execute(
            select(GamificationProfile).where(GamificationProfile.user_id == trade.user_id)
        )
    ).scalar_one_or_none()
    if profile is None:
        profile = GamificationProfile(user_id=trade.user_id)
        db.add(profile)
        await db.flush()

    prev_xp_awarded = int(trade.xp_awarded or 0)
    target_xp = int(result["target_xp_delta"])
    xp_diff = target_xp - prev_xp_awarded
    if xp_diff != 0:
        profile.total_xp = max(0, int(profile.total_xp or 0) + xp_diff)
        trade.xp_awarded = target_xp

    if is_first_scoring or xp_diff < 0 or (prev_xp_awarded < 50 <= target_xp):
        if result["target_xp_delta"] < 0 or result["severe_violation"]:
            profile.current_discipline_streak = 0
        elif result["discipline_score"] >= 85:
            profile.current_discipline_streak = int(profile.current_discipline_streak or 0) + 1
            profile.longest_discipline_streak = max(
                int(profile.longest_discipline_streak or 0),
                profile.current_discipline_streak,
            )

    profile.level_rank = compute_level_rank(profile.total_xp)
    profile.league_tier = compute_league_tier(profile.total_xp)

    # Update Journal streak & Quest / Badge milestones across closed trades
    if trade.status in CLOSED_TRADE_STATUSES:
        recent_closed = list(
            (
                await db.execute(
                    select(Trade)
                    .options(selectinload(Trade.journal_entry), selectinload(Trade.interventions))
                    .where(
                        Trade.user_id == trade.user_id,
                        Trade.status.in_(list(CLOSED_TRADE_STATUSES)),
                    )
                    .order_by(Trade.close_time.desc().nulls_last(), Trade.open_time.desc().nulls_last())
                    .limit(15)
                )
            )
            .scalars()
            .all()
        )

        # Current journal streak
        j_streak = 0
        for rc in recent_closed:
            if rc.journal_entry and rc.journal_entry.is_completed:
                j_streak += 1
            else:
                break
        profile.current_journal_streak = j_streak

        # Skill badges
        if j_streak >= 7:
            await _award_badge_once(
                db, trade.user_id, "JOURNAL_MASTER", "Journal Master", "7 consecutive fully journaled trades.", 100
            )

        last_10 = recent_closed[:10]
        if len(last_10) == 10:
            effs = [to_float(t.entry_efficiency_pct) for t in last_10]
            if all(e is not None for e in effs) and statistics.mean([float(e) for e in effs]) >= 85.0:
                await _award_badge_once(
                    db, trade.user_id, "SNIPER", "Sniper Entry", "Average entry efficiency >= 85% over 10 trades.", 150
                )
            if all(len(t.interventions or []) == 0 for t in last_10):
                await _award_badge_once(
                    db,
                    trade.user_id,
                    "SET_AND_FORGET_PRO",
                    "Set & Forget Pro",
                    "10 consecutive trades with zero manual interventions.",
                    150,
                )

        last_3 = recent_closed[:3]
        if len(last_3) == 3:
            all_losses = all(
                ((to_float(t.net_pnl) or 0.0) < 0.0) for t in last_3
            )
            all_disciplined = all((t.discipline_score or 0) >= 80 for t in last_3)
            vols = [float(t.volume_lots) for t in last_3 if t.volume_lots]
            no_vol_spike = len(vols) < 2 or max(vols) <= (statistics.mean(vols) * 1.2)
            if all_losses and all_disciplined and no_vol_spike:
                await _award_badge_once(
                    db,
                    trade.user_id,
                    "IRON_NERVES",
                    "Iron Nerves",
                    "3 consecutive losses handled with >= 80 discipline score and zero revenge sizing.",
                    120,
                )

        # Progress active quests
        active_quests = (
            await db.execute(
                select(GamificationQuestBadge).where(
                    GamificationQuestBadge.user_id == trade.user_id,
                    GamificationQuestBadge.item_type == "QUEST",
                    GamificationQuestBadge.status == "ACTIVE",
                )
            )
        ).scalars().all()
        for q in active_quests:
            ctype = str((q.criteria_json or {}).get("criteria_type") or q.code).upper()
            progressed = False
            reset = False
            if ctype in {"NO_SL_TP_MODIFY", "SET_AND_FORGET"}:
                if len(trade.interventions or []) == 0:
                    progressed = True
                else:
                    reset = True
            elif ctype in {"COOLDOWN_AFTER_LOSS_20M", "NO_REVENGE"}:
                if not result["revenge_reentry"]:
                    progressed = True
                else:
                    reset = True
            elif ctype == "COMPLETE_JOURNAL_STREAK":
                if trade.journal_entry and trade.journal_entry.is_completed:
                    progressed = True
                else:
                    reset = True
            elif ctype == "ZERO_RISK_VIOLATIONS":
                if not result["severe_violation"]:
                    progressed = True
                else:
                    reset = True

            if reset:
                q.progress_current = 0
            elif progressed and is_first_scoring:
                q.progress_current = int(q.progress_current or 0) + 1
                if q.progress_current >= q.progress_target:
                    q.status = "EARNED"
                    q.earned_at = datetime.now(timezone.utc)
                    profile.total_xp = int(profile.total_xp or 0) + int(q.xp_reward or 50)
                    profile.level_rank = compute_level_rank(profile.total_xp)
                    profile.league_tier = compute_league_tier(profile.total_xp)

    await db.flush()
    return {
        **result,
        "total_xp": profile.total_xp,
        "level_rank": profile.level_rank,
        "league_tier": profile.league_tier,
        "current_discipline_streak": profile.current_discipline_streak,
        "current_journal_streak": profile.current_journal_streak,
    }


async def get_anonymous_leaderboard(
    db: AsyncSession,
    current_user_id: UUID,
    limit: int = 25,
) -> list[dict[str, Any]]:
    realized_r_expr = case(
        (Trade.rr_realized.is_not(None), Trade.rr_realized),
        (Trade.risk_amount_usd > 0, Trade.net_pnl / Trade.risk_amount_usd),
        else_=0,
    )
    trade_stats_sq = (
        select(
            Trade.user_id.label("user_id"),
            func.avg(Trade.discipline_score).label("avg_disc"),
            func.sum(realized_r_expr).label("sum_r"),
        )
        .where(Trade.status.in_(list(CLOSED_TRADE_STATUSES)))
        .group_by(Trade.user_id)
        .subquery()
    )

    stmt = (
        select(
            GamificationProfile,
            User,
            trade_stats_sq.c.avg_disc,
            trade_stats_sq.c.sum_r,
        )
        .join(User, GamificationProfile.user_id == User.id)
        .outerjoin(trade_stats_sq, trade_stats_sq.c.user_id == User.id)
        .where(User.is_active.is_(True))
    )
    agg_rows = (await db.execute(stmt)).all()

    rows: list[dict[str, Any]] = []
    for gp, usr, avg_disc_raw, sum_r_raw in agg_rows:
        avg_disc = round(float(avg_disc_raw), 1) if avg_disc_raw is not None else 0.0
        total_r = round(float(sum_r_raw), 2) if sum_r_raw is not None else 0.0
        handle = (
            usr.username
            if usr.id == current_user_id
            else f"{usr.username[:3]}***{str(usr.id)[:3]}"
        )
        rows.append(
            {
                "handle": handle,
                "is_self": usr.id == current_user_id,
                "level_rank": gp.level_rank,
                "league_tier": gp.league_tier,
                "avg_discipline_score": avg_disc,
                "total_xp": gp.total_xp,
                "total_r": total_r,
                "discipline_streak": gp.current_discipline_streak,
            }
        )

    rows.sort(
        key=lambda r: (r["avg_discipline_score"], r["total_xp"], r["total_r"]),
        reverse=True,
    )
    for idx, r in enumerate(rows[:limit], start=1):
        r["rank"] = idx
    return rows[:limit]
