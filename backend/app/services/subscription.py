from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.responses import AppError, api_success
from app.models.admin import SubscriptionPlan, UserSubscription
from app.models.trading import TradingAccount
from app.models.user import User
from app.services.quant_engine import ensure_utc

DEFAULT_PLANS: tuple[dict[str, Any], ...] = (
    {
        "code": "FREE",
        "name_fa": "رایگان پایه",
        "name_en": "Free Starter",
        "description_fa": "ثبت خودکار معاملات متاتریدر، ژورنال پایه و آمار عملکرد اولیه",
        "description_en": "Automated MT4/MT5 trade sync, quick journal, and core performance dashboard.",
        "price_usd": Decimal("0.00"),
        "price_irr": 0,
        "billing_cycle": "MONTHLY",
        "max_trading_accounts": 1,
        "monthly_ai_requests": 15,
        "features_json": {
            "voice_journal": True,
            "vision_audit": False,
            "edge_chat": True,
            "prop_guard_hard_lock": False,
            "mentor_portal": False,
            "what_if_simulator": True,
        },
        "sort_order": 1,
    },
    {
        "code": "PRO",
        "name_fa": "حرفه‌ای",
        "name_en": "Pro Trader",
        "description_fa": "دستیار هوشمند کامل، ممیزی تصویر، محافظ سرمایه پراپ و پورتال مربی",
        "description_en": "Full AI assistant, vision audit, Prop Guard hard lock, and Mentor Portal.",
        "price_usd": Decimal("29.00"),
        "price_irr": 1850000,
        "billing_cycle": "MONTHLY",
        "max_trading_accounts": 5,
        "monthly_ai_requests": 300,
        "features_json": {
            "voice_journal": True,
            "vision_audit": True,
            "edge_chat": True,
            "prop_guard_hard_lock": True,
            "mentor_portal": True,
            "what_if_simulator": True,
        },
        "sort_order": 2,
    },
    {
        "code": "INSTITUTIONAL",
        "name_fa": "نهادی و تیمی",
        "name_en": "Institutional",
        "description_fa": "حساب‌های نامحدود، تحلیل کوانت کامل، اولویت دستیار هوشمند و پشتیبانی اختصاصی",
        "description_en": "Unlimited accounts, full quant suite, high-capacity AI assistant, and priority support.",
        "price_usd": Decimal("79.00"),
        "price_irr": 4950000,
        "billing_cycle": "MONTHLY",
        "max_trading_accounts": 25,
        "monthly_ai_requests": 2000,
        "features_json": {
            "voice_journal": True,
            "vision_audit": True,
            "edge_chat": True,
            "prop_guard_hard_lock": True,
            "mentor_portal": True,
            "what_if_simulator": True,
        },
        "sort_order": 3,
    },
)

subscriptions_router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])


async def ensure_default_plans_seeded(db: AsyncSession) -> list[SubscriptionPlan]:
    """Idempotently ensure FREE/PRO/INSTITUTIONAL plans exist (works on SQLite tests and PostgreSQL)."""
    existing = (
        await db.execute(select(SubscriptionPlan).order_by(SubscriptionPlan.sort_order.asc()))
    ).scalars().all()
    existing_codes = {p.code.upper() for p in existing}

    inserted = False
    for spec in DEFAULT_PLANS:
        if spec["code"] in existing_codes:
            continue
        db.add(
            SubscriptionPlan(
                code=spec["code"],
                name_fa=spec["name_fa"],
                name_en=spec["name_en"],
                description_fa=spec["description_fa"],
                description_en=spec["description_en"],
                price_usd=spec["price_usd"],
                price_irr=spec["price_irr"],
                billing_cycle=spec["billing_cycle"],
                max_trading_accounts=spec["max_trading_accounts"],
                monthly_ai_requests=spec["monthly_ai_requests"],
                features_json=dict(spec["features_json"]),
                sort_order=spec["sort_order"],
                is_active=True,
            )
        )
        inserted = True

    if inserted:
        await db.flush()
        existing = (
            await db.execute(select(SubscriptionPlan).order_by(SubscriptionPlan.sort_order.asc()))
        ).scalars().all()
    return list(existing)


def serialize_plan(plan: SubscriptionPlan) -> dict[str, Any]:
    return {
        "id": str(plan.id),
        "code": plan.code,
        "name_fa": plan.name_fa,
        "name_en": plan.name_en,
        "description_fa": plan.description_fa,
        "description_en": plan.description_en,
        "price_usd": float(plan.price_usd or 0),
        "price_irr": plan.price_irr,
        "billing_cycle": plan.billing_cycle,
        "max_trading_accounts": plan.max_trading_accounts,
        "monthly_ai_requests": plan.monthly_ai_requests,
        "features_json": dict(plan.features_json or {}),
        "sort_order": plan.sort_order,
        "is_active": bool(plan.is_active),
    }


def serialize_subscription(
    sub: UserSubscription,
    plan: SubscriptionPlan,
    accounts_used: int | None = None,
) -> dict[str, Any]:
    monthly_limit = int(plan.monthly_ai_requests)
    used = int(sub.ai_requests_used_this_month or 0)
    remaining = None if monthly_limit < 0 else max(0, monthly_limit - used)
    out: dict[str, Any] = {
        "id": str(sub.id),
        "status": sub.status,
        "starts_at": ensure_utc(sub.starts_at).isoformat() if sub.starts_at else None,
        "expires_at": ensure_utc(sub.expires_at).isoformat() if sub.expires_at else None,
        "quota_reset_at": ensure_utc(sub.quota_reset_at).isoformat() if sub.quota_reset_at else None,
        "ai_requests_used_this_month": used,
        "monthly_ai_requests": monthly_limit,
        "ai_requests_remaining": remaining,
        "max_trading_accounts": plan.max_trading_accounts,
        "plan_code": plan.code,
        "plan": serialize_plan(plan),
    }
    if accounts_used is not None:
        out["accounts_used"] = accounts_used
    return out


async def get_active_user_subscription(
    db: AsyncSession,
    user_id: UUID,
) -> tuple[UserSubscription, SubscriptionPlan]:
    plans = await ensure_default_plans_seeded(db)
    plans_by_id = {p.id: p for p in plans}
    free_plan = next((p for p in plans if p.code.upper() == "FREE"), plans[0])

    now = datetime.now(timezone.utc)
    sub = (
        await db.execute(
            select(UserSubscription)
            .where(
                UserSubscription.user_id == user_id,
                UserSubscription.status == "ACTIVE",
            )
            .order_by(UserSubscription.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    if sub is not None and sub.expires_at is not None:
        exp_utc = ensure_utc(sub.expires_at)
        if exp_utc is not None and exp_utc <= now:
            sub.status = "EXPIRED"
            sub = None

    if sub is None:
        sub = UserSubscription(
            user_id=user_id,
            plan_id=free_plan.id,
            status="ACTIVE",
            starts_at=now,
            quota_reset_at=now + timedelta(days=30),
            ai_requests_used_this_month=0,
        )
        db.add(sub)
        await db.flush()
        plan = free_plan
    else:
        plan = plans_by_id.get(sub.plan_id) or (await db.get(SubscriptionPlan, sub.plan_id)) or free_plan
        reset_utc = ensure_utc(sub.quota_reset_at) if sub.quota_reset_at is not None else None
        if reset_utc is None or reset_utc <= now:
            sub.ai_requests_used_this_month = 0
            sub.quota_reset_at = now + timedelta(days=30)
            await db.flush()

    return sub, plan


async def check_ai_quota_and_increment(
    db: AsyncSession,
    user_id: UUID,
    amount: int = 1,
) -> tuple[UserSubscription, SubscriptionPlan]:
    sub, plan = await get_active_user_subscription(db, user_id)
    user = await db.get(User, user_id)
    if user is not None and (user.role or "").lower() == "admin":
        return sub, plan

    limit = int(plan.monthly_ai_requests)
    used = int(sub.ai_requests_used_this_month or 0)
    if limit >= 0 and (used + amount) > limit:
        raise AppError(
            code="AI_QUOTA_EXCEEDED",
            message=f"Monthly AI quota reached ({used}/{limit}) on plan {plan.code}.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            meta={
                "used": used,
                "limit": limit,
                "plan_code": plan.code,
                "quota_reset_at": ensure_utc(sub.quota_reset_at).isoformat() if sub.quota_reset_at else None,
            },
        )
    sub.ai_requests_used_this_month = used + amount
    await db.flush()
    return sub, plan


async def check_account_limit(
    db: AsyncSession,
    user_id: UUID,
) -> tuple[UserSubscription, SubscriptionPlan]:
    sub, plan = await get_active_user_subscription(db, user_id)
    user = await db.get(User, user_id)
    if user is not None and (user.role or "").lower() == "admin":
        return sub, plan

    current_accounts = int(
        (
            await db.execute(
                select(func.count(TradingAccount.id)).where(TradingAccount.user_id == user_id)
            )
        ).scalar()
        or 0
    )
    max_allowed = int(plan.max_trading_accounts)
    if max_allowed >= 0 and current_accounts >= max_allowed:
        raise AppError(
            code="PLAN_ACCOUNT_LIMIT_REACHED",
            message=f"Trading account limit reached ({current_accounts}/{max_allowed}) on plan {plan.code}.",
            status_code=status.HTTP_403_FORBIDDEN,
            meta={
                "current_accounts": current_accounts,
                "max_accounts": max_allowed,
                "plan_code": plan.code,
            },
        )
    return sub, plan


@subscriptions_router.get("/plans")
async def list_public_plans(
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(get_current_user),
):
    plans = await ensure_default_plans_seeded(db)
    await db.commit()
    return api_success({"items": [serialize_plan(p) for p in plans if p.is_active]})


@subscriptions_router.get("/me")
async def get_my_subscription(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sub, plan = await get_active_user_subscription(db, current_user.id)
    accounts_used = int(
        (
            await db.execute(
                select(func.count(TradingAccount.id)).where(TradingAccount.user_id == current_user.id)
            )
        ).scalar()
        or 0
    )
    await db.commit()
    return api_success(serialize_subscription(sub, plan, accounts_used=accounts_used))
