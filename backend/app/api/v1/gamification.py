from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.responses import AppError, api_success
from app.models.ai_gamification import GamificationProfile, GamificationQuestBadge
from app.models.trading import Trade
from app.models.user import User
from app.services.gamification import (
    evaluate_and_apply_trade_gamification,
    get_anonymous_leaderboard,
)
from app.services.quant_engine import ensure_utc

router = APIRouter(prefix="/gamification", tags=["Process Gamification"])

BADGE_TRANSLATIONS: dict[str, tuple[str, str, str, str]] = {
    "SNIPER": (
        "ورود دقیق (اسنایپر)",
        "Sniper Entry",
        "میانگین دقت ورود >= ۸۵٪ در ۱۰ معامله متوالی.",
        "Average entry efficiency >= 85% over 10 trades.",
    ),
    "SET_AND_FORGET_PRO": (
        "حرفه‌ای بدون دستکاری",
        "Set & Forget Pro",
        "۱۰ معامله پیاپی بدون تغییر دستی حد ضرر یا حد سود.",
        "10 consecutive trades with zero manual interventions.",
    ),
    "IRON_NERVES": (
        "اعصاب فولادین",
        "Iron Nerves",
        "مدیریت ۳ ضرر متوالی با امتیاز انضباط بالای ۸۰ و بدون افزایش حجم.",
        "3 consecutive losses handled with >= 80 discipline score and zero revenge sizing.",
    ),
    "JOURNAL_MASTER": (
        "استاد ژورنال‌نویسی",
        "Journal Master",
        "تکمیل مستمر یادداشت و ثبت احساسات در ۷ معامله متوالی.",
        "Consistent completed journaling streak across consecutive trades.",
    ),
}


@router.get("/overview")
async def get_gamification_overview(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = (
        await db.execute(
            select(GamificationProfile).where(GamificationProfile.user_id == current_user.id)
        )
    ).scalar_one_or_none()
    if profile is None:
        profile = GamificationProfile(user_id=current_user.id)
        db.add(profile)
        await db.commit()
        await db.refresh(profile)

    qb_rows = (
        await db.execute(
            select(GamificationQuestBadge)
            .where(GamificationQuestBadge.user_id == current_user.id)
            .order_by(GamificationQuestBadge.earned_at.desc().nulls_last())
        )
    ).scalars().all()

    quests = [
        {
            "id": str(r.id),
            "code": r.code,
            "title": r.title,
            "title_fa": r.description if r.description and any("\u0600" <= ch <= "\u06ff" for ch in r.description) else r.title,
            "title_en": r.title,
            "description": r.description,
            "progress_current": r.progress_current,
            "progress_target": r.progress_target,
            "status": r.status,
            "xp_reward": r.xp_reward,
            "expires_at": ensure_utc(r.expires_at).isoformat() if r.expires_at else None,
            "earned_at": ensure_utc(r.earned_at).isoformat() if r.earned_at else None,
        }
        for r in qb_rows
        if r.item_type == "QUEST"
    ]
    badges = [
        {
            "id": str(r.id),
            "code": r.code,
            "title": r.title,
            "description": r.description,
            "title_fa": BADGE_TRANSLATIONS.get(r.code.upper(), (r.title, r.title, r.description or "", r.description or ""))[0],
            "title_en": BADGE_TRANSLATIONS.get(r.code.upper(), (r.title, r.title, r.description or "", r.description or ""))[1],
            "description_fa": BADGE_TRANSLATIONS.get(r.code.upper(), (r.title, r.title, r.description or "", r.description or ""))[2],
            "description_en": BADGE_TRANSLATIONS.get(r.code.upper(), (r.title, r.title, r.description or "", r.description or ""))[3],
            "xp_reward": r.xp_reward,
            "earned_at": ensure_utc(r.earned_at).isoformat() if r.earned_at else None,
        }
        for r in qb_rows
        if r.item_type == "BADGE"
    ]

    recent_scored = (
        await db.execute(
            select(Trade)
            .where(Trade.user_id == current_user.id, Trade.discipline_score.is_not(None))
            .order_by(Trade.close_time.desc().nulls_last(), Trade.open_time.desc().nulls_last())
            .limit(10)
        )
    ).scalars().all()

    next_rank_xp = (
        300 if profile.total_xp < 300 else (1000 if profile.total_xp < 1000 else (2500 if profile.total_xp < 2500 else 5000))
    )

    return api_success(
        {
            "profile": {
                "total_xp": profile.total_xp,
                "next_rank_xp": next_rank_xp,
                "level_rank": profile.level_rank,
                "league_tier": profile.league_tier,
                "current_discipline_streak": profile.current_discipline_streak,
                "longest_discipline_streak": profile.longest_discipline_streak,
                "current_journal_streak": profile.current_journal_streak,
                "tilt_meter_score": profile.tilt_meter_score,
                "daily_hp_remaining_pct": float(profile.daily_hp_remaining_pct),
            },
            "quests": quests,
            "badges": badges,
            "recent_scores": [
                {
                    "trade_id": str(t.id),
                    "symbol": t.symbol,
                    "direction": t.direction,
                    "discipline_score": t.discipline_score,
                    "xp_awarded": t.xp_awarded,
                    "close_time": ensure_utc(t.close_time).isoformat() if t.close_time else None,
                }
                for t in recent_scored
            ],
        }
    )


@router.get("/leaderboard")
async def get_leaderboard(
    limit: int = Query(default=25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await get_anonymous_leaderboard(db, current_user.id, limit=limit)
    return api_success({"items": rows})


@router.post("/evaluate/{trade_id}")
async def evaluate_trade_discipline(
    trade_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tr = await db.get(Trade, trade_id)
    if tr is None or tr.user_id != current_user.id:
        raise AppError(
            code="TRADE_NOT_FOUND",
            message="Trade not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    res = await evaluate_and_apply_trade_gamification(db, trade_id)
    await db.commit()
    return api_success(res)
