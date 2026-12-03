from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_redis
from app.core.config import Settings, get_settings
from app.core.redis import RedisManager
from app.core.responses import AppError, api_success
from app.core.security import hash_token
from app.models.analytics import Playbook
from app.models.trading import Trade
from app.models.user import MentorShareAndComment, User
from app.schemas.stage3 import MentorPublicCommentRequest, MentorShareCreateRequest
from app.services.notification_hub import NotificationDispatcher
from app.services.quant_engine import (
    ensure_utc,
    resolve_trade_r,
    to_float,
)
from app.services.verified_cards import (
    build_balance_free_metrics,
    render_verified_card_png,
    render_verified_card_svg,
)

router = APIRouter(prefix="/mentor", tags=["Mentor Portal & Verified Cards"])


async def _resolve_valid_share(
    db: AsyncSession,
    raw_token: str,
    settings: Settings,
) -> MentorShareAndComment:
    token_h = hash_token(raw_token, settings.JWT_SECRET_KEY)
    share = (
        await db.execute(
            select(MentorShareAndComment)
            .where(
                MentorShareAndComment.share_token_hash == token_h,
                MentorShareAndComment.comment_text.is_(None),
            )
            .limit(1)
        )
    ).scalar_one_or_none()
    if share is None:
        raise AppError(
            code="MENTOR_SHARE_NOT_FOUND",
            message="Mentor share link not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if share.expires_at is not None and ensure_utc(share.expires_at) < datetime.now(timezone.utc):
        raise AppError(
            code="MENTOR_SHARE_EXPIRED",
            message="Mentor share link has expired",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return share


@router.get("/shares")
async def list_mentor_shares(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(MentorShareAndComment)
            .where(
                MentorShareAndComment.owner_user_id == current_user.id,
                MentorShareAndComment.comment_text.is_(None),
            )
            .order_by(MentorShareAndComment.created_at.desc())
        )
    ).scalars().all()
    return api_success(
        {
            "items": [
                {
                    "id": str(r.id),
                    "scope": r.scope,
                    "hide_balance": r.hide_balance,
                    "expires_at": ensure_utc(r.expires_at).isoformat() if r.expires_at else None,
                    "created_at": ensure_utc(r.created_at).isoformat() if r.created_at else None,
                }
                for r in rows
            ]
        }
    )


@router.post("/shares", status_code=status.HTTP_201_CREATED)
async def create_mentor_share(
    body: MentorShareCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    raw_token = f"mshare_{secrets.token_urlsafe(24)}"
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=body.expires_days)
        if body.expires_days is not None
        else None
    )
    row = MentorShareAndComment(
        owner_user_id=current_user.id,
        share_token_hash=hash_token(raw_token, settings.JWT_SECRET_KEY),
        scope=body.scope,
        hide_balance=body.hide_balance,
        expires_at=expires_at,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)

    domain = settings.APP_DOMAIN.rstrip("/")
    return api_success(
        status_code=status.HTTP_201_CREATED,
        data={
            "id": str(row.id),
            "share_token": raw_token,
            "public_url": f"{domain}/mentor/{raw_token}",
            "scope": row.scope,
            "hide_balance": row.hide_balance,
            "expires_at": ensure_utc(row.expires_at).isoformat() if row.expires_at else None,
        },
    )


@router.delete("/shares/{share_id}")
async def revoke_mentor_share(
    share_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = (
        await db.execute(
            select(MentorShareAndComment).where(
                MentorShareAndComment.id == share_id,
                MentorShareAndComment.owner_user_id == current_user.id,
                MentorShareAndComment.comment_text.is_(None),
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise AppError(
            code="MENTOR_SHARE_NOT_FOUND",
            message="Mentor share not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    # Delete ONLY the root share row so historical mentor coaching comments remain permanently on trades.
    await db.execute(
        delete(MentorShareAndComment).where(
            MentorShareAndComment.id == share_id,
            MentorShareAndComment.owner_user_id == current_user.id,
            MentorShareAndComment.comment_text.is_(None),
        )
    )
    await db.commit()
    return api_success({"id": str(share_id), "revoked": True})


@router.get("/verified-card")
async def get_verified_card(
    format: str = Query(default="svg", pattern="^(svg|png|json)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    metrics = await build_balance_free_metrics(db, current_user)
    safe_metrics = {k: v for k, v in metrics.items() if k != "recent_trades"}
    if format == "json":
        return api_success(safe_metrics)
    if format == "png":
        png_bytes = render_verified_card_png(safe_metrics)
        return Response(content=png_bytes, media_type="image/png")
    svg_str = render_verified_card_svg(safe_metrics)
    return Response(content=svg_str, media_type="image/svg+xml")


@router.get("/public/{token}")
async def get_public_mentor_view(
    token: str,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    share = await _resolve_valid_share(db, token, settings)
    owner = await db.get(User, share.owner_user_id)
    if owner is None:
        raise AppError(
            code="MENTOR_SHARE_NOT_FOUND",
            message="Owner not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    metrics = await build_balance_free_metrics(db, owner)
    recent_trades: list[Trade] = metrics.pop("recent_trades", [])

    playbooks_out: list[dict[str, Any]] = []
    if share.scope in ("FULL_JOURNAL", "PLAYBOOK_ONLY"):
        pbs = (
            await db.execute(
                select(Playbook).where(Playbook.user_id == owner.id, Playbook.is_active.is_(True))
            )
        ).scalars().all()
        playbooks_out = [
            {"id": str(p.id), "name": p.name, "style_category": p.style_category}
            for p in pbs
        ]

    trades_out: list[dict[str, Any]] = []
    if share.scope == "FULL_JOURNAL":
        for tr in recent_trades[:40]:
            item: dict[str, Any] = {
                "id": str(tr.id),
                "symbol": tr.symbol,
                "direction": tr.direction,
                "status": tr.status,
                "session": tr.session,
                "open_time": ensure_utc(tr.open_time).isoformat() if tr.open_time else None,
                "close_time": ensure_utc(tr.close_time).isoformat() if tr.close_time else None,
                "rr_planned": to_float(tr.rr_planned),
                "rr_realized": resolve_trade_r(tr),
                "rr_max_potential": to_float(tr.rr_max_potential),
                "discipline_score": tr.discipline_score,
                "setup_grade": tr.journal_entry.setup_grade if tr.journal_entry else None,
                "notes_text": tr.journal_entry.notes_text if tr.journal_entry else None,
            }
            if not share.hide_balance:
                item["net_pnl"] = to_float(tr.net_pnl)
            trades_out.append(item)

    comments_rows = (
        await db.execute(
            select(MentorShareAndComment)
            .where(
                MentorShareAndComment.share_token_hash == share.share_token_hash,
                MentorShareAndComment.comment_text.is_not(None),
            )
            .order_by(MentorShareAndComment.created_at.desc())
        )
    ).scalars().all()

    return api_success(
        {
            "share": {
                "scope": share.scope,
                "hide_balance": share.hide_balance,
                "expires_at": ensure_utc(share.expires_at).isoformat() if share.expires_at else None,
            },
            "metrics": metrics,
            "playbooks": playbooks_out,
            "trades": trades_out,
            "comments": [
                {
                    "id": str(c.id),
                    "trade_id": str(c.trade_id) if c.trade_id else None,
                    "mentor_name": c.mentor_name,
                    "comment_text": c.comment_text,
                    "created_at": ensure_utc(c.created_at).isoformat() if c.created_at else None,
                }
                for c in comments_rows
            ],
        }
    )


@router.post("/public/{token}/comments", status_code=status.HTTP_201_CREATED)
async def post_public_mentor_comment(
    token: str,
    body: MentorPublicCommentRequest,
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
    settings: Settings = Depends(get_settings),
):
    share = await _resolve_valid_share(db, token, settings)
    trade = await db.get(Trade, body.trade_id)
    if trade is None or trade.user_id != share.owner_user_id:
        raise AppError(
            code="TRADE_NOT_FOUND",
            message="Trade not found for this shared journal",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    comment = MentorShareAndComment(
        owner_user_id=share.owner_user_id,
        share_token_hash=share.share_token_hash,
        scope=share.scope,
        hide_balance=share.hide_balance,
        expires_at=share.expires_at,
        trade_id=trade.id,
        mentor_name=body.mentor_name.strip(),
        comment_text=body.comment_text.strip(),
    )
    db.add(comment)
    await db.commit()
    await db.refresh(comment)

    dispatcher = NotificationDispatcher(redis_mgr)
    await dispatcher.dispatch_risk_event(
        db=db,
        user_id=share.owner_user_id,
        event_type="mentor.commented",
        payload={
            "comment_id": str(comment.id),
            "trade_id": str(trade.id),
            "symbol": trade.symbol,
            "mentor_name": comment.mentor_name,
            "comment_text": comment.comment_text,
        },
    )

    return api_success(
        status_code=status.HTTP_201_CREATED,
        data={
            "id": str(comment.id),
            "trade_id": str(comment.trade_id),
            "mentor_name": comment.mentor_name,
            "comment_text": comment.comment_text,
            "created_at": ensure_utc(comment.created_at).isoformat() if comment.created_at else None,
        },
    )
