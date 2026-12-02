from __future__ import annotations

import statistics
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db
from app.core.responses import AppError, api_success
from app.models.analytics import Playbook
from app.models.trading import Trade, TradeJournalEntry
from app.models.user import User
from app.schemas.stage2 import PlaybookCreateRequest, PlaybookUpdateRequest
from app.services.quant_engine import (
    clean_float,
    compute_backtest_stats,
    compute_regime_breakdown,
    ensure_utc,
    is_closed_trade,
    resolve_trade_r,
    to_float,
)

router = APIRouter(prefix="/playbooks", tags=["Living Playbooks"])


def _normalize_checklist_items(raw_items: list[dict[str, Any] | str] | None) -> list[dict[str, Any]]:
    if not raw_items:
        return []
    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items, start=1):
        if isinstance(item, str):
            label = item.strip()
            if not label:
                continue
            normalized.append({"id": f"item_{idx}", "label": label, "weight": 1.0})
        elif isinstance(item, dict):
            label = str(item.get("label") or item.get("text") or "").strip()
            if not label:
                continue
            item_id = str(item.get("id") or item.get("key") or f"item_{idx}").strip()
            weight = to_float(item.get("weight")) or 1.0
            normalized.append({"id": item_id, "label": label, "weight": max(0.1, weight)})
    return normalized


def _serialize_playbook(pb: Playbook, quick_stats: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "id": str(pb.id),
        "user_id": str(pb.user_id),
        "name": pb.name,
        "style_category": pb.style_category,
        "description": pb.description,
        "entry_rules": pb.entry_rules,
        "exit_rules": pb.exit_rules,
        "invalidation_rules": pb.invalidation_rules,
        "checklist_items": pb.checklist_items or [],
        "preferred_sessions": pb.preferred_sessions or [],
        "preferred_symbols": pb.preferred_symbols or [],
        "allowed_htf_tfs": pb.allowed_htf_tfs or [],
        "is_active": pb.is_active,
        "created_at": ensure_utc(pb.created_at).isoformat() if pb.created_at else None,
        "updated_at": ensure_utc(pb.updated_at).isoformat() if pb.updated_at else None,
        "stats": quick_stats,
    }


def _compute_playbook_analytics(trades: list[Trade]) -> dict[str, Any]:
    closed = [t for t in trades if is_closed_trade(t)]
    stats = compute_backtest_stats(closed)
    regimes = compute_regime_breakdown(closed)

    best_session = None
    best_sess_candidates = [s for s in stats["session_breakdown"] if s["trades"] > 0]
    if best_sess_candidates:
        best_session = max(
            best_sess_candidates,
            key=lambda s: (s["expectancy_r"] if s["expectancy_r"] is not None else -999.0, s["trades"]),
        )["session"]

    best_regime = None
    best_reg_candidates = [r for r in regimes if r["trades"] > 0 and r["regime"] != "UNKNOWN"]
    if best_reg_candidates:
        best_regime = max(
            best_reg_candidates,
            key=lambda r: (r["expectancy_r"] if r["expectancy_r"] is not None else -999.0, r["trades"]),
        )["regime"]

    symbol_groups: dict[str, list[float]] = {}
    grade_groups: dict[str, dict[str, Any]] = {}
    for t in closed:
        rr = resolve_trade_r(t)
        pnl = to_float(t.net_pnl) or 0.0
        sym = t.symbol
        symbol_groups.setdefault(sym, []).append(rr if rr is not None else 0.0)
        grade = (t.journal_entry.setup_grade if t.journal_entry else None) or "UNGRADED"
        g_entry = grade_groups.setdefault(grade, {"grade": grade, "trades": 0, "wins": 0, "r_list": []})
        g_entry["trades"] += 1
        if (rr is not None and rr > 0) or (rr is None and pnl > 0):
            g_entry["wins"] += 1
        if rr is not None:
            g_entry["r_list"].append(rr)

    best_symbol = None
    if symbol_groups:
        best_symbol = max(
            symbol_groups.items(),
            key=lambda kv: (statistics.mean(kv[1]), len(kv[1])),
        )[0]

    def _mini_trade(t: Trade) -> dict[str, Any]:
        return {
            "id": str(t.id),
            "symbol": t.symbol,
            "direction": t.direction,
            "session": t.session,
            "open_time": ensure_utc(t.open_time).isoformat() if t.open_time else None,
            "close_time": ensure_utc(t.close_time).isoformat() if t.close_time else None,
            "net_pnl": to_float(t.net_pnl),
            "rr_realized": resolve_trade_r(t),
            "setup_grade": t.journal_entry.setup_grade if t.journal_entry else None,
        }

    ranked = sorted(
        closed,
        key=lambda t: (resolve_trade_r(t) if resolve_trade_r(t) is not None else (to_float(t.net_pnl) or 0.0)),
        reverse=True,
    )
    best_trades = [_mini_trade(t) for t in ranked[:3] if (resolve_trade_r(t) or to_float(t.net_pnl) or 0) > 0]
    worst_trades = [_mini_trade(t) for t in reversed(ranked[-3:]) if (resolve_trade_r(t) or to_float(t.net_pnl) or 0) < 0]

    grade_breakdown = [
        {
            "grade": g["grade"],
            "trades": g["trades"],
            "win_rate_pct": clean_float((g["wins"] / g["trades"] * 100.0) if g["trades"] > 0 else 0.0, 2),
            "expectancy_r": clean_float(statistics.mean(g["r_list"]), 4) if g["r_list"] else None,
        }
        for g in grade_groups.values()
    ]

    return {
        "total_trades": len(trades),
        "closed_trades": stats["total_trades"],
        "win_rate_pct": stats["win_rate_pct"],
        "expectancy_r": stats["expectancy_r"],
        "profit_factor": stats["profit_factor"],
        "total_r": stats["total_r"],
        "net_pnl_usd": stats["net_pnl_usd"],
        "best_session": best_session,
        "best_regime": best_regime,
        "best_symbol": best_symbol,
        "grade_breakdown": grade_breakdown,
        "regime_breakdown": regimes,
        "best_trades": best_trades,
        "worst_trades": worst_trades,
    }


async def _get_user_playbook(db: AsyncSession, playbook_id: UUID, user_id: UUID) -> Playbook:
    pb = await db.get(Playbook, playbook_id)
    if pb is None or pb.user_id != user_id:
        raise AppError(
            code="PLAYBOOK_NOT_FOUND",
            message="Playbook not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return pb


async def _get_playbook_trades(db: AsyncSession, playbook_id: UUID, user_id: UUID) -> list[Trade]:
    stmt = (
        select(Trade)
        .join(TradeJournalEntry, TradeJournalEntry.trade_id == Trade.id)
        .options(selectinload(Trade.journal_entry))
        .where(
            Trade.user_id == user_id,
            TradeJournalEntry.setup_id == playbook_id,
        )
        .order_by(Trade.open_time.desc().nulls_last())
    )
    return list((await db.execute(stmt)).scalars().all())


@router.get("")
async def list_playbooks(
    active_only: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Playbook).where(Playbook.user_id == current_user.id)
    if active_only:
        stmt = stmt.where(Playbook.is_active.is_(True))
    stmt = stmt.order_by(Playbook.created_at.desc())
    playbooks = (await db.execute(stmt)).scalars().all()

    trades_stmt = (
        select(Trade)
        .join(TradeJournalEntry, TradeJournalEntry.trade_id == Trade.id)
        .options(selectinload(Trade.journal_entry))
        .where(
            Trade.user_id == current_user.id,
            TradeJournalEntry.setup_id.is_not(None),
        )
    )
    all_tagged = (await db.execute(trades_stmt)).scalars().all()
    by_setup: dict[UUID, list[Trade]] = {}
    for t in all_tagged:
        if t.journal_entry and t.journal_entry.setup_id:
            by_setup.setdefault(t.journal_entry.setup_id, []).append(t)

    items = [
        _serialize_playbook(pb, _compute_playbook_analytics(by_setup.get(pb.id, [])))
        for pb in playbooks
    ]
    return api_success({"items": items, "total": len(items)})


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_playbook(
    body: PlaybookCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pb = Playbook(
        user_id=current_user.id,
        name=body.name.strip(),
        style_category=body.style_category,
        description=body.description,
        entry_rules=body.entry_rules,
        exit_rules=body.exit_rules,
        invalidation_rules=body.invalidation_rules,
        checklist_items=_normalize_checklist_items(body.checklist_items),
        preferred_sessions=[s.upper() for s in body.preferred_sessions] if body.preferred_sessions else [],
        preferred_symbols=[s.upper() for s in body.preferred_symbols] if body.preferred_symbols else [],
        allowed_htf_tfs=[s.upper() for s in body.allowed_htf_tfs] if body.allowed_htf_tfs else [],
        is_active=True,
    )
    db.add(pb)
    await db.commit()
    await db.refresh(pb)
    return api_success(
        data=_serialize_playbook(pb, _compute_playbook_analytics([])),
        status_code=status.HTTP_201_CREATED,
    )


@router.get("/{playbook_id}")
async def get_playbook(
    playbook_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pb = await _get_user_playbook(db, playbook_id, current_user.id)
    trades = await _get_playbook_trades(db, pb.id, current_user.id)
    return api_success(_serialize_playbook(pb, _compute_playbook_analytics(trades)))


@router.patch("/{playbook_id}")
async def update_playbook(
    playbook_id: UUID,
    body: PlaybookUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pb = await _get_user_playbook(db, playbook_id, current_user.id)
    fields_set = body.model_fields_set
    for field in (
        "name",
        "style_category",
        "description",
        "entry_rules",
        "exit_rules",
        "invalidation_rules",
        "is_active",
    ):
        if field in fields_set:
            val = getattr(body, field)
            if field == "name" and isinstance(val, str):
                val = val.strip()
            setattr(pb, field, val)
    if "checklist_items" in fields_set:
        pb.checklist_items = _normalize_checklist_items(body.checklist_items)
    if "preferred_sessions" in fields_set:
        pb.preferred_sessions = [s.upper() for s in (body.preferred_sessions or [])]
    if "preferred_symbols" in fields_set:
        pb.preferred_symbols = [s.upper() for s in (body.preferred_symbols or [])]
    if "allowed_htf_tfs" in fields_set:
        pb.allowed_htf_tfs = [s.upper() for s in (body.allowed_htf_tfs or [])]

    await db.commit()
    await db.refresh(pb)
    trades = await _get_playbook_trades(db, pb.id, current_user.id)
    return api_success(_serialize_playbook(pb, _compute_playbook_analytics(trades)))


@router.delete("/{playbook_id}")
async def delete_playbook(
    playbook_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pb = await _get_user_playbook(db, playbook_id, current_user.id)
    pb.is_active = False
    await db.commit()
    await db.refresh(pb)
    return api_success({"id": str(pb.id), "is_active": pb.is_active, "deleted": True})


@router.get("/{playbook_id}/stats")
async def get_playbook_stats(
    playbook_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    pb = await _get_user_playbook(db, playbook_id, current_user.id)
    trades = await _get_playbook_trades(db, pb.id, current_user.id)
    return api_success(
        {
            "playbook_id": str(pb.id),
            "name": pb.name,
            **_compute_playbook_analytics(trades),
        }
    )
