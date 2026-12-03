from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_redis, require_admin_user
from app.core.redis import RedisManager
from app.core.responses import AppError, api_success
from app.models.admin import (
    AdminAuditLog,
    AdminBroadcast,
    SubscriptionPlan,
    UserNotification,
    UserSubscription,
)
from app.models.ai_gamification import AiInteractionAndDebrief
from app.models.trading import Trade, TradingAccount
from app.models.user import AuthToken, User
from app.services.admin_broadcast import AdminBroadcastService
from app.services.quant_engine import ensure_utc
from app.services.subscription import (
    ensure_default_plans_seeded,
    serialize_plan,
)

router = APIRouter(prefix="/admin", tags=["Admin Enterprise"])


def get_admin_broadcast_service() -> AdminBroadcastService:
    return AdminBroadcastService()


class BlockUserRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


class UpdateUserRoleRequest(BaseModel):
    role: Literal["trader", "admin"]


class AdminUserPatchRequest(BaseModel):
    full_name: str | None = Field(default=None, max_length=160)
    locale: Literal["fa", "en"] | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    role: Literal["trader", "admin"] | None = None
    is_active: bool | None = None


class AssignSubscriptionRequest(BaseModel):
    plan_code: str = Field(..., min_length=2, max_length=64)
    expires_days: int | None = Field(default=30, ge=1, le=3650)
    admin_notes: str | None = Field(default=None, max_length=1000)
    reset_quota: bool = True


class AdminPlanCreateRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=64)
    name_fa: str = Field(..., min_length=1, max_length=120)
    name_en: str = Field(..., min_length=1, max_length=120)
    description_fa: str | None = Field(default=None, max_length=2000)
    description_en: str | None = Field(default=None, max_length=2000)
    price_usd: Decimal = Field(default=Decimal("0.00"), ge=0)
    price_irr: int | None = Field(default=None, ge=0)
    billing_cycle: Literal["MONTHLY", "YEARLY", "LIFETIME"] = "MONTHLY"
    max_trading_accounts: int = Field(default=1, ge=-1, le=1000)
    monthly_ai_requests: int = Field(default=30, ge=-1, le=1000000)
    features_json: dict[str, Any] = Field(default_factory=dict)
    sort_order: int = Field(default=10, ge=0, le=999)
    is_active: bool = True


class AdminPlanPatchRequest(BaseModel):
    name_fa: str | None = Field(default=None, min_length=1, max_length=120)
    name_en: str | None = Field(default=None, min_length=1, max_length=120)
    description_fa: str | None = Field(default=None, max_length=2000)
    description_en: str | None = Field(default=None, max_length=2000)
    price_usd: Decimal | None = Field(default=None, ge=0)
    price_irr: int | None = Field(default=None, ge=0)
    billing_cycle: Literal["MONTHLY", "YEARLY", "LIFETIME"] | None = None
    max_trading_accounts: int | None = Field(default=None, ge=-1, le=1000)
    monthly_ai_requests: int | None = Field(default=None, ge=-1, le=1000000)
    features_json: dict[str, Any] | None = None
    sort_order: int | None = Field(default=None, ge=0, le=999)
    is_active: bool | None = None


class AdminBroadcastJsonRequest(BaseModel):
    audience_type: Literal["ALL", "PLAN", "USER", "ACTIVE_ONLY", "EA_CONNECTED"] = "ALL"
    target_user_id: UUID | None = None
    target_plan_code: str | None = Field(default=None, max_length=64)
    media_type: Literal["TEXT", "PHOTO", "VIDEO", "VOICE", "DOCUMENT"] = "TEXT"
    title: str = Field(..., min_length=1, max_length=200)
    body_text: str = Field(..., min_length=1, max_length=4000)
    channels: list[Literal["IN_APP", "TELEGRAM"]] = Field(default_factory=lambda: ["IN_APP", "TELEGRAM"])


def _record_audit_log(
    db: AsyncSession,
    *,
    admin_user_id: UUID,
    action: str,
    target_type: str,
    target_id: str,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AdminAuditLog(
            admin_user_id=admin_user_id,
            action=action[:64],
            target_type=target_type[:64],
            target_id=target_id[:128],
            details_json=details,
        )
    )


async def _active_plan_map(db: AsyncSession, user_ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
    plans = await ensure_default_plans_seeded(db)
    plan_by_id = {p.id: p for p in plans}
    free_plan = next((p for p in plans if p.code.upper() == "FREE"), plans[0])
    if not user_ids:
        return {}

    subs = (
        await db.execute(
            select(UserSubscription)
            .where(
                UserSubscription.user_id.in_(user_ids),
                UserSubscription.status == "ACTIVE",
            )
            .order_by(UserSubscription.created_at.desc())
        )
    ).scalars().all()

    now = datetime.now(timezone.utc)
    result: dict[UUID, dict[str, Any]] = {}
    for sub in subs:
        if sub.user_id in result:
            continue
        if sub.expires_at is not None:
            exp = ensure_utc(sub.expires_at)
            if exp is not None and exp <= now:
                continue
        plan = plan_by_id.get(sub.plan_id, free_plan)
        result[sub.user_id] = {
            "plan_code": plan.code,
            "plan_name_en": plan.name_en,
            "plan_name_fa": plan.name_fa,
            "subscription_status": sub.status,
            "ai_requests_used_this_month": sub.ai_requests_used_this_month,
            "monthly_ai_requests": plan.monthly_ai_requests,
            "max_trading_accounts": plan.max_trading_accounts,
            "expires_at": ensure_utc(sub.expires_at).isoformat() if sub.expires_at else None,
        }

    for uid in user_ids:
        if uid not in result:
            result[uid] = {
                "plan_code": free_plan.code,
                "plan_name_en": free_plan.name_en,
                "plan_name_fa": free_plan.name_fa,
                "subscription_status": "ACTIVE",
                "ai_requests_used_this_month": 0,
                "monthly_ai_requests": free_plan.monthly_ai_requests,
                "max_trading_accounts": free_plan.max_trading_accounts,
                "expires_at": None,
            }
    return result


@router.get("/overview")
async def get_admin_overview(
    _admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    await ensure_default_plans_seeded(db)
    now = datetime.now(timezone.utc)
    since_30d = now - timedelta(days=30)
    since_14d = now - timedelta(days=13)

    total_users = int((await db.execute(select(func.count(User.id)))).scalar() or 0)
    active_users = int(
        (await db.execute(select(func.count(User.id)).where(User.is_active.is_(True)))).scalar() or 0
    )
    blocked_users = total_users - active_users

    total_accounts = int((await db.execute(select(func.count(TradingAccount.id)))).scalar() or 0)
    connected_accounts_now = int(
        (
            await db.execute(
                select(func.count(TradingAccount.id)).where(
                    TradingAccount.last_heartbeat_at >= (now - timedelta(seconds=90))
                )
            )
        ).scalar()
        or 0
    )

    total_trades = int((await db.execute(select(func.count(Trade.id)))).scalar() or 0)
    history_trades = int(
        (await db.execute(select(func.count(Trade.id)).where(Trade.is_imported_history.is_(True)))).scalar() or 0
    )
    live_trades = total_trades - history_trades

    ai_rows_30d = (
        await db.execute(
            select(
                AiInteractionAndDebrief.created_at,
                AiInteractionAndDebrief.tokens_used,
            ).where(AiInteractionAndDebrief.created_at >= since_30d)
        )
    ).all()
    ai_calls_30d = len(ai_rows_30d)
    tokens_used_30d = sum(int(row[1] or 0) for row in ai_rows_30d)

    daily_map: dict[str, dict[str, Any]] = {}
    for offset in range(14):
        day_str = (since_14d + timedelta(days=offset)).date().isoformat()
        daily_map[day_str] = {"date": day_str, "ai_calls": 0, "tokens": 0}
    for created_at, tokens_used in ai_rows_30d:
        dt = ensure_utc(created_at)
        if dt is None:
            continue
        key = dt.date().isoformat()
        if key in daily_map:
            daily_map[key]["ai_calls"] += 1
            daily_map[key]["tokens"] += int(tokens_used or 0)

    all_user_ids = list((await db.execute(select(User.id))).scalars().all())
    plan_map = await _active_plan_map(db, all_user_ids)
    plan_counts: dict[str, int] = {}
    for pinfo in plan_map.values():
        code = pinfo["plan_code"]
        plan_counts[code] = plan_counts.get(code, 0) + 1

    total_broadcasts = int((await db.execute(select(func.count(AdminBroadcast.id)))).scalar() or 0)
    await db.commit()

    return api_success(
        {
            "total_users": total_users,
            "active_users": active_users,
            "blocked_users": blocked_users,
            "total_accounts": total_accounts,
            "connected_accounts_now": connected_accounts_now,
            "total_trades": total_trades,
            "live_trades_count": live_trades,
            "history_trades_count": history_trades,
            "ai_calls_30d": ai_calls_30d,
            "tokens_used_30d": tokens_used_30d,
            "daily_ai_usage": list(daily_map.values()),
            "plan_breakdown": [{"plan_code": k, "users_count": v} for k, v in sorted(plan_counts.items())],
            "total_broadcasts": total_broadcasts,
        }
    )


@router.get("/users")
async def list_admin_users(
    q: str | None = Query(default=None),
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    plan_code: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    _admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(User).order_by(User.created_at.desc())
    if q and q.strip():
        needle = f"%{q.strip()}%"
        filters = [
            User.username.ilike(needle),
            User.full_name.ilike(needle),
            User.phone_number.ilike(needle),
        ]
        if q.strip().isdigit():
            filters.append(User.telegram_id == int(q.strip()))
        stmt = stmt.where(or_(*filters))
    if role and role.strip().lower() in {"trader", "admin"}:
        stmt = stmt.where(User.role == role.strip().lower())
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))

    all_matching = list((await db.execute(stmt)).scalars().all())
    plan_map = await _active_plan_map(db, [u.id for u in all_matching])
    if plan_code and plan_code.strip() and plan_code.upper() != "ALL":
        desired_code = plan_code.strip().upper()
        all_matching = [u for u in all_matching if plan_map[u.id]["plan_code"].upper() == desired_code]

    total = len(all_matching)
    offset = (page - 1) * page_size
    page_users = all_matching[offset : offset + page_size]
    page_ids = [u.id for u in page_users]

    acct_counts: dict[UUID, int] = {}
    trade_counts: dict[UUID, int] = {}
    ai_counts: dict[UUID, int] = {}
    if page_ids:
        for uid, cnt in (
            await db.execute(
                select(TradingAccount.user_id, func.count(TradingAccount.id))
                .where(TradingAccount.user_id.in_(page_ids))
                .group_by(TradingAccount.user_id)
            )
        ).all():
            acct_counts[uid] = int(cnt or 0)
        for uid, cnt in (
            await db.execute(
                select(Trade.user_id, func.count(Trade.id))
                .where(Trade.user_id.in_(page_ids))
                .group_by(Trade.user_id)
            )
        ).all():
            trade_counts[uid] = int(cnt or 0)
        for uid, cnt in (
            await db.execute(
                select(AiInteractionAndDebrief.user_id, func.count(AiInteractionAndDebrief.id))
                .where(AiInteractionAndDebrief.user_id.in_(page_ids))
                .group_by(AiInteractionAndDebrief.user_id)
            )
        ).all():
            ai_counts[uid] = int(cnt or 0)

    items = []
    for u in page_users:
        pinfo = plan_map[u.id]
        items.append(
            {
                "id": str(u.id),
                "username": u.username,
                "full_name": u.full_name,
                "phone_number": u.phone_number,
                "telegram_id": u.telegram_id,
                "locale": u.locale,
                "role": u.role,
                "is_active": bool(u.is_active),
                "blocked_reason": u.blocked_reason,
                "onboarding_completed": bool(u.onboarding_completed),
                "history_import_consent": u.history_import_consent,
                "last_active_at": ensure_utc(u.last_active_at).isoformat() if u.last_active_at else None,
                "created_at": ensure_utc(u.created_at).isoformat() if u.created_at else None,
                "accounts_count": acct_counts.get(u.id, 0),
                "trades_count": trade_counts.get(u.id, 0),
                "ai_calls_total": ai_counts.get(u.id, 0),
                **pinfo,
            }
        )

    await db.commit()
    return api_success(
        {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.get("/users/{user_id}")
async def get_admin_user_detail(
    user_id: UUID,
    _admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(
            code="USER_NOT_FOUND",
            message="User not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    plan_map = await _active_plan_map(db, [user.id])
    accounts = (
        await db.execute(select(TradingAccount).where(TradingAccount.user_id == user.id))
    ).scalars().all()
    trades_count = int(
        (await db.execute(select(func.count(Trade.id)).where(Trade.user_id == user.id))).scalar() or 0
    )
    ai_calls = int(
        (
            await db.execute(
                select(func.count(AiInteractionAndDebrief.id)).where(
                    AiInteractionAndDebrief.user_id == user.id
                )
            )
        ).scalar()
        or 0
    )
    logs = (
        await db.execute(
            select(AdminAuditLog)
            .where(AdminAuditLog.target_id == str(user.id))
            .order_by(AdminAuditLog.created_at.desc())
            .limit(20)
        )
    ).scalars().all()

    return api_success(
        {
            "user": {
                "id": str(user.id),
                "username": user.username,
                "full_name": user.full_name,
                "phone_number": user.phone_number,
                "telegram_id": user.telegram_id,
                "locale": user.locale,
                "timezone": user.timezone,
                "role": user.role,
                "is_active": bool(user.is_active),
                "blocked_reason": user.blocked_reason,
                "onboarding_completed": bool(user.onboarding_completed),
                "tour_completed": bool(user.tour_completed),
                "history_import_consent": user.history_import_consent,
                "last_active_at": ensure_utc(user.last_active_at).isoformat() if user.last_active_at else None,
                "created_at": ensure_utc(user.created_at).isoformat() if user.created_at else None,
            },
            "subscription": plan_map[user.id],
            "accounts": [
                {
                    "id": str(a.id),
                    "broker_name": a.broker_name,
                    "account_number": a.account_number,
                    "platform": a.platform,
                    "account_type": a.account_type,
                    "current_balance": float(a.current_balance or 0),
                    "current_equity": float(a.current_equity or 0),
                    "last_heartbeat_at": ensure_utc(a.last_heartbeat_at).isoformat() if a.last_heartbeat_at else None,
                }
                for a in accounts
            ],
            "trades_count": trades_count,
            "ai_calls_total": ai_calls,
            "recent_audit_logs": [
                {
                    "id": str(log.id),
                    "action": log.action,
                    "details_json": log.details_json,
                    "created_at": ensure_utc(log.created_at).isoformat() if log.created_at else None,
                }
                for log in logs
            ],
        }
    )


@router.post("/users/{user_id}/block")
async def block_user(
    user_id: UUID,
    body: BlockUserRequest,
    admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    if user_id == admin.id:
        raise AppError(
            code="CANNOT_BLOCK_SELF",
            message="Administrators cannot block their own account",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(code="USER_NOT_FOUND", message="User not found", status_code=status.HTTP_404_NOT_FOUND)

    now = datetime.now(timezone.utc)
    user.is_active = False
    user.blocked_reason = (body.reason or "Blocked by platform administrator").strip()
    await db.execute(
        update(AuthToken)
        .where(AuthToken.user_id == user.id, AuthToken.used_at.is_(None))
        .values(used_at=now)
    )
    _record_audit_log(
        db,
        admin_user_id=admin.id,
        action="USER_BLOCKED",
        target_type="USER",
        target_id=str(user.id),
        details={"username": user.username, "reason": user.blocked_reason},
    )
    await db.commit()
    await redis_mgr.publish_user_event(
        str(user.id),
        "account.blocked",
        {"reason": user.blocked_reason},
    )
    return api_success({"user_id": str(user.id), "is_active": False, "blocked_reason": user.blocked_reason})


@router.post("/users/{user_id}/unblock")
async def unblock_user(
    user_id: UUID,
    admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(code="USER_NOT_FOUND", message="User not found", status_code=status.HTTP_404_NOT_FOUND)

    user.is_active = True
    user.blocked_reason = None
    _record_audit_log(
        db,
        admin_user_id=admin.id,
        action="USER_UNBLOCKED",
        target_type="USER",
        target_id=str(user.id),
        details={"username": user.username},
    )
    await db.commit()
    return api_success({"user_id": str(user.id), "is_active": True})


@router.patch("/users/{user_id}/role")
async def update_user_role(
    user_id: UUID,
    body: UpdateUserRoleRequest,
    admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    if user_id == admin.id and body.role != "admin":
        raise AppError(
            code="CANNOT_DEMOTE_SELF",
            message="Administrators cannot demote their own role",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(code="USER_NOT_FOUND", message="User not found", status_code=status.HTTP_404_NOT_FOUND)

    prev_role = user.role
    user.role = body.role
    _record_audit_log(
        db,
        admin_user_id=admin.id,
        action="USER_ROLE_UPDATED",
        target_type="USER",
        target_id=str(user.id),
        details={"previous_role": prev_role, "new_role": body.role},
    )
    await db.commit()
    return api_success({"user_id": str(user.id), "role": user.role})


@router.patch("/users/{user_id}")
async def admin_patch_user(
    user_id: UUID,
    body: AdminUserPatchRequest,
    admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(code="USER_NOT_FOUND", message="User not found", status_code=status.HTTP_404_NOT_FOUND)

    if user_id == admin.id:
        if body.role is not None and body.role != "admin":
            raise AppError(
                code="CANNOT_DEMOTE_SELF",
                message="Administrators cannot demote their own role",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if body.is_active is False:
            raise AppError(
                code="CANNOT_BLOCK_SELF",
                message="Administrators cannot deactivate their own account",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    changed: dict[str, Any] = {}
    if body.full_name is not None:
        user.full_name = body.full_name.strip() or None
        changed["full_name"] = user.full_name
    if body.locale is not None:
        user.locale = body.locale
        changed["locale"] = user.locale
    if body.timezone is not None:
        user.timezone = body.timezone.strip()[:64]
        changed["timezone"] = user.timezone
    if body.role is not None:
        user.role = body.role
        changed["role"] = user.role
    if body.is_active is not None:
        user.is_active = body.is_active
        changed["is_active"] = bool(user.is_active)

    _record_audit_log(
        db,
        admin_user_id=admin.id,
        action="USER_PROFILE_UPDATED",
        target_type="USER",
        target_id=str(user.id),
        details=changed,
    )
    await db.commit()
    await db.refresh(user)
    return api_success(
        {
            "id": str(user.id),
            "full_name": user.full_name,
            "locale": user.locale,
            "timezone": user.timezone,
            "role": user.role,
            "is_active": bool(user.is_active),
        }
    )


@router.post("/users/{user_id}/subscription")
async def assign_user_subscription(
    user_id: UUID,
    body: AssignSubscriptionRequest,
    admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
):
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(code="USER_NOT_FOUND", message="User not found", status_code=status.HTTP_404_NOT_FOUND)

    await ensure_default_plans_seeded(db)
    desired_code = body.plan_code.strip().upper()
    plan = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == desired_code))
    ).scalar_one_or_none()
    if plan is None:
        raise AppError(
            code="PLAN_NOT_FOUND",
            message=f"Subscription plan '{desired_code}' not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    now = datetime.now(timezone.utc)
    existing_active = (
        await db.execute(
            select(UserSubscription).where(
                UserSubscription.user_id == user.id,
                UserSubscription.status == "ACTIVE",
            )
        )
    ).scalars().all()
    prev_used = 0
    for old in existing_active:
        prev_used = max(prev_used, int(old.ai_requests_used_this_month or 0))
        old.status = "SUPERSEDED"

    expires_at = (now + timedelta(days=body.expires_days)) if body.expires_days is not None else None
    new_sub = UserSubscription(
        user_id=user.id,
        plan_id=plan.id,
        status="ACTIVE",
        starts_at=now,
        expires_at=expires_at,
        quota_reset_at=now + timedelta(days=30),
        ai_requests_used_this_month=0 if body.reset_quota else prev_used,
        assigned_by_admin_id=admin.id,
        admin_notes=body.admin_notes,
    )
    db.add(new_sub)
    notif = UserNotification(
        user_id=user.id,
        category="SUBSCRIPTION",
        title=f"Subscription updated to {plan.name_en}",
        body_text=f"Your EdgePulse AI plan is now {plan.name_en} ({plan.code}).",
        media_type="TEXT",
        is_read=False,
    )
    db.add(notif)
    _record_audit_log(
        db,
        admin_user_id=admin.id,
        action="SUBSCRIPTION_ASSIGNED",
        target_type="USER",
        target_id=str(user.id),
        details={
            "plan_code": plan.code,
            "expires_days": body.expires_days,
            "reset_quota": body.reset_quota,
        },
    )
    await db.commit()
    await db.refresh(new_sub)
    await redis_mgr.publish_user_event(
        str(user.id),
        "notification.new",
        {"category": "SUBSCRIPTION", "title": notif.title, "plan_code": plan.code},
    )

    return api_success(
        {
            "subscription_id": str(new_sub.id),
            "user_id": str(user.id),
            "plan_code": plan.code,
            "status": new_sub.status,
            "expires_at": expires_at.isoformat() if expires_at else None,
            "monthly_ai_requests": plan.monthly_ai_requests,
            "max_trading_accounts": plan.max_trading_accounts,
        }
    )


@router.delete("/users/{user_id}")
async def delete_user_admin(
    user_id: UUID,
    admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    if user_id == admin.id:
        raise AppError(
            code="CANNOT_DELETE_SELF",
            message="Administrators cannot delete their own account",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    user = await db.get(User, user_id)
    if user is None:
        raise AppError(code="USER_NOT_FOUND", message="User not found", status_code=status.HTTP_404_NOT_FOUND)

    _record_audit_log(
        db,
        admin_user_id=admin.id,
        action="USER_DELETED",
        target_type="USER",
        target_id=str(user.id),
        details={"username": user.username, "phone_number": user.phone_number},
    )
    await db.delete(user)
    await db.commit()
    return api_success({"deleted": True, "user_id": str(user_id)})


@router.get("/plans")
async def list_admin_plans(
    _admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    plans = await ensure_default_plans_seeded(db)
    await db.commit()
    return api_success({"items": [serialize_plan(p) for p in plans]})


@router.post("/plans", status_code=status.HTTP_201_CREATED)
async def create_admin_plan(
    body: AdminPlanCreateRequest,
    admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    code = body.code.strip().upper().replace(" ", "_")
    existing = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            code="PLAN_CODE_EXISTS",
            message=f"Subscription plan '{code}' already exists",
            status_code=status.HTTP_409_CONFLICT,
        )

    plan = SubscriptionPlan(
        code=code,
        name_fa=body.name_fa.strip(),
        name_en=body.name_en.strip(),
        description_fa=body.description_fa,
        description_en=body.description_en,
        price_usd=body.price_usd,
        price_irr=body.price_irr,
        billing_cycle=body.billing_cycle,
        max_trading_accounts=body.max_trading_accounts,
        monthly_ai_requests=body.monthly_ai_requests,
        features_json=body.features_json,
        sort_order=body.sort_order,
        is_active=body.is_active,
    )
    db.add(plan)
    await db.flush()
    _record_audit_log(
        db,
        admin_user_id=admin.id,
        action="PLAN_CREATED",
        target_type="PLAN",
        target_id=plan.code,
        details={"monthly_ai_requests": plan.monthly_ai_requests, "max_trading_accounts": plan.max_trading_accounts},
    )
    await db.commit()
    await db.refresh(plan)
    return api_success(serialize_plan(plan), status_code=status.HTTP_201_CREATED)


@router.patch("/plans/{plan_id}")
async def update_admin_plan(
    plan_id: UUID,
    body: AdminPlanPatchRequest,
    admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await db.get(SubscriptionPlan, plan_id)
    if plan is None:
        raise AppError(code="PLAN_NOT_FOUND", message="Plan not found", status_code=status.HTTP_404_NOT_FOUND)

    for field_name, val in body.model_dump(exclude_unset=True).items():
        setattr(plan, field_name, val)

    _record_audit_log(
        db,
        admin_user_id=admin.id,
        action="PLAN_UPDATED",
        target_type="PLAN",
        target_id=plan.code,
        details=body.model_dump(mode="json", exclude_unset=True),
    )
    await db.commit()
    await db.refresh(plan)
    return api_success(serialize_plan(plan))


@router.post("/broadcasts")
async def send_admin_broadcast(
    request: Request,
    admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
    service: AdminBroadcastService = Depends(get_admin_broadcast_service),
):
    content_type = request.headers.get("content-type", "").lower()
    media_bytes: bytes | None = None
    media_filename: str | None = None
    media_mime_type: str | None = None

    if "application/json" in content_type:
        body = AdminBroadcastJsonRequest.model_validate(await request.json())
        audience_type = body.audience_type
        target_user_id = body.target_user_id
        target_plan_code = body.target_plan_code
        media_type = body.media_type
        title = body.title
        body_text = body.body_text
        channels = list(body.channels)
    else:
        form = await request.form()
        audience_type = str(form.get("audience_type") or "ALL").upper()
        raw_target_user = form.get("target_user_id")
        target_user_id = UUID(str(raw_target_user)) if raw_target_user else None
        raw_plan = form.get("target_plan_code")
        target_plan_code = str(raw_plan) if raw_plan else None
        media_type = str(form.get("media_type") or "TEXT").upper()
        title = str(form.get("title") or "").strip()
        body_text = str(form.get("body_text") or "").strip()
        if not title or not body_text:
            raise AppError(
                code="INVALID_BROADCAST_PAYLOAD",
                message="Both title and body_text are required",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        raw_channels = form.get("channels")
        if raw_channels:
            raw_str = str(raw_channels).strip()
            if raw_str.startswith("["):
                channels = [str(c).upper() for c in json.loads(raw_str)]
            else:
                channels = [c.strip().upper() for c in raw_str.split(",") if c.strip()]
        else:
            channels = ["IN_APP", "TELEGRAM"]

        uploaded = form.get("file")
        if uploaded is not None and hasattr(uploaded, "read"):
            media_bytes = await uploaded.read()  # type: ignore[union-attr]
            media_filename = getattr(uploaded, "filename", None)
            media_mime_type = getattr(uploaded, "content_type", None)

    result = await service.dispatch_broadcast(
        db=db,
        redis_mgr=redis_mgr,
        admin_user=admin,
        audience_type=audience_type,
        media_type=media_type,
        title=title,
        body_text=body_text,
        channels=channels,
        target_user_id=target_user_id,
        target_plan_code=target_plan_code,
        media_bytes=media_bytes,
        media_filename=media_filename,
        media_mime_type=media_mime_type,
    )
    _record_audit_log(
        db,
        admin_user_id=admin.id,
        action="BROADCAST_SENT",
        target_type="BROADCAST",
        target_id=result["id"],
        details={
            "audience_type": result["audience_type"],
            "media_type": result["media_type"],
            "total_recipients": result["total_recipients"],
        },
    )
    await db.commit()
    return api_success(result, status_code=status.HTTP_201_CREATED)


@router.get("/broadcasts")
async def list_admin_broadcasts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(AdminBroadcast)
            .order_by(AdminBroadcast.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    total = int((await db.execute(select(func.count(AdminBroadcast.id)))).scalar() or 0)
    return api_success(
        {
            "items": [
                {
                    "id": str(b.id),
                    "audience_type": b.audience_type,
                    "target_user_id": str(b.target_user_id) if b.target_user_id else None,
                    "target_plan_code": b.target_plan_code,
                    "media_type": b.media_type,
                    "title": b.title,
                    "body_text": b.body_text,
                    "media_filename": b.media_filename,
                    "channels": list(b.channels or []),
                    "total_recipients": b.total_recipients,
                    "telegram_sent_count": b.telegram_sent_count,
                    "telegram_failed_count": b.telegram_failed_count,
                    "created_at": ensure_utc(b.created_at).isoformat() if b.created_at else None,
                }
                for b in rows
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.get("/audit-logs")
async def list_admin_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    _admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(AdminAuditLog)
            .order_by(AdminAuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).scalars().all()
    total = int((await db.execute(select(func.count(AdminAuditLog.id)))).scalar() or 0)
    return api_success(
        {
            "items": [
                {
                    "id": str(r.id),
                    "admin_user_id": str(r.admin_user_id) if r.admin_user_id else None,
                    "action": r.action,
                    "target_type": r.target_type,
                    "target_id": r.target_id,
                    "details_json": r.details_json,
                    "created_at": ensure_utc(r.created_at).isoformat() if r.created_at else None,
                }
                for r in rows
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.get("/exports/users.csv")
async def export_users_csv(
    _admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    users = (await db.execute(select(User).order_by(User.created_at.desc()))).scalars().all()
    plan_map = await _active_plan_map(db, [u.id for u in users])
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "username",
            "full_name",
            "phone_number",
            "telegram_id",
            "role",
            "is_active",
            "plan_code",
            "ai_used_month",
            "onboarding_completed",
            "history_import_consent",
            "created_at",
        ]
    )
    for u in users:
        p = plan_map[u.id]
        writer.writerow(
            [
                str(u.id),
                u.username,
                u.full_name or "",
                u.phone_number,
                u.telegram_id or "",
                u.role,
                u.is_active,
                p["plan_code"],
                p["ai_requests_used_this_month"],
                u.onboarding_completed,
                u.history_import_consent,
                ensure_utc(u.created_at).isoformat() if u.created_at else "",
            ]
        )
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="edgepulse_users.csv"'},
    )


@router.get("/exports/trades.csv")
async def export_trades_csv(
    _admin: User = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    trades = (
        await db.execute(select(Trade).order_by(Trade.created_at.desc()).limit(5000))
    ).scalars().all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "user_id",
            "account_id",
            "broker_ticket",
            "symbol",
            "direction",
            "status",
            "data_source",
            "mfe_precision",
            "analytics_weight",
            "net_pnl",
            "rr_realized",
            "discipline_score",
            "open_time",
            "close_time",
        ]
    )
    for t in trades:
        writer.writerow(
            [
                str(t.id),
                str(t.user_id),
                str(t.account_id),
                t.broker_ticket,
                t.symbol,
                t.direction,
                t.status,
                t.data_source,
                t.mfe_precision,
                float(t.analytics_weight or 1.0),
                float(t.net_pnl) if t.net_pnl is not None else "",
                float(t.rr_realized) if t.rr_realized is not None else "",
                t.discipline_score if t.discipline_score is not None else "",
                ensure_utc(t.open_time).isoformat() if t.open_time else "",
                ensure_utc(t.close_time).isoformat() if t.close_time else "",
            ]
        )
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="edgepulse_trades.csv"'},
    )
