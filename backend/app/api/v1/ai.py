from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_redis
from app.core.redis import RedisManager
from app.core.responses import AppError, api_success
from app.models.ai_gamification import AiInteractionAndDebrief
from app.models.user import User
from app.schemas.stage3 import (
    DailyReadinessRequest,
    DebriefRequest,
    EdgeChatRequest,
    FlightCheckRequest,
    OnboardingQuizRequest,
)
from app.services.cold_start import (
    compute_reality_gap,
    get_today_readiness,
    refresh_dna_calibration_stage,
    submit_onboarding_quiz,
    upsert_daily_readiness,
)
from app.services.gemini_ai import GeminiService
from app.services.quant_engine import ensure_utc

router = APIRouter(prefix="/ai", tags=["AI Co-Pilot & Trader DNA"])


def get_gemini_service() -> GeminiService:
    return GeminiService()


@router.post("/voice-to-journal")
async def post_voice_to_journal(
    file: Annotated[UploadFile, File(...)],
    trade_id: Annotated[UUID | None, Form()] = None,
    channel: Annotated[str, Form()] = "WEB",
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    redis_mgr: RedisManager = Depends(get_redis),
    gemini: GeminiService = Depends(get_gemini_service),
):
    audio_bytes = await file.read()
    mime_type = file.content_type or "audio/ogg"
    result = await gemini.parse_voice_to_journal(
        db=db,
        user=current_user,
        audio_bytes=audio_bytes,
        mime_type=mime_type,
        trade_id=trade_id,
        channel=channel,
        redis_mgr=redis_mgr,
    )
    return api_success(result)


@router.post("/vision-audit/{trade_id}")
async def post_vision_audit(
    trade_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
):
    result = await gemini.audit_trade_chart_vision(
        db=db,
        user=current_user,
        trade_id=trade_id,
        channel="WEB",
    )
    return api_success(result)


@router.post("/flight-check")
async def post_pre_trade_flight_check(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
):
    content_type = request.headers.get("content-type", "").lower()
    chart_bytes: bytes | None = None
    image_mime = "image/png"

    if "application/json" in content_type:
        body = FlightCheckRequest.model_validate(await request.json())
    else:
        form = await request.form()
        raw_setup = form.get("setup_id")
        raw_entry = form.get("entry_price")
        raw_sl = form.get("sl_price")
        raw_tp = form.get("tp_price")
        raw_risk = form.get("risk_pct")
        body = FlightCheckRequest(
            symbol=str(form.get("symbol") or ""),
            direction=str(form.get("direction") or "BUY").upper(),  # type: ignore[arg-type]
            setup_id=UUID(str(raw_setup)) if raw_setup else None,
            entry_price=float(str(raw_entry)) if raw_entry else None,
            sl_price=float(str(raw_sl)) if raw_sl else None,
            tp_price=float(str(raw_tp)) if raw_tp else None,
            risk_pct=float(str(raw_risk)) if raw_risk else None,
            idea_text=str(form.get("idea_text")) if form.get("idea_text") else None,
        )
        uploaded = form.get("file")
        if uploaded is not None and hasattr(uploaded, "read"):
            chart_bytes = await uploaded.read()  # type: ignore[union-attr]
            if getattr(uploaded, "content_type", None):
                image_mime = str(uploaded.content_type)

    result = await gemini.run_pre_trade_flight_check(
        db=db,
        user=current_user,
        symbol=body.symbol,
        direction=body.direction,
        setup_id=body.setup_id,
        entry_price=body.entry_price,
        sl_price=body.sl_price,
        tp_price=body.tp_price,
        risk_pct=body.risk_pct,
        idea_text=body.idea_text,
        chart_image_bytes=chart_bytes,
        image_mime_type=image_mime,
        channel="WEB",
    )
    return api_success(result)


@router.post("/debrief")
async def post_generate_debrief(
    body: DebriefRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
):
    result = await gemini.generate_debrief(
        db=db,
        user=current_user,
        period_days=body.period_days,
        channel="WEB",
    )
    return api_success(result)


@router.get("/debriefs")
async def list_ai_debriefs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(AiInteractionAndDebrief)
            .where(
                AiInteractionAndDebrief.user_id == current_user.id,
                AiInteractionAndDebrief.interaction_type.in_(["DAILY_DEBRIEF", "WEEKLY_DEBRIEF"]),
            )
            .order_by(AiInteractionAndDebrief.created_at.desc())
            .limit(15)
        )
    ).scalars().all()
    return api_success(
        {
            "items": [
                {
                    "id": str(r.id),
                    "interaction_type": r.interaction_type,
                    "channel": r.channel,
                    "structured_response": r.structured_response,
                    "model_used": r.model_used,
                    "tokens_used": r.tokens_used,
                    "created_at": ensure_utc(r.created_at).isoformat() if r.created_at else None,
                }
                for r in rows
            ]
        }
    )


@router.post("/chat")
async def post_edge_chat(
    body: EdgeChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    gemini: GeminiService = Depends(get_gemini_service),
):
    result = await gemini.chat_with_your_edge(
        db=db,
        user=current_user,
        question=body.question,
        channel="WEB",
    )
    return api_success(result)


@router.get("/dna")
async def get_trader_dna(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    snapshot = await refresh_dna_calibration_stage(db, current_user.id)
    await db.commit()
    return api_success(snapshot)


@router.post("/dna/quiz")
async def post_onboarding_quiz(
    body: OnboardingQuizRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await submit_onboarding_quiz(db, current_user, body.model_dump())
    await db.commit()
    return api_success(result)


@router.post("/dna/reality-gap")
async def post_compute_reality_gap(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    report = await compute_reality_gap(db, current_user.id)
    await db.commit()
    return api_success(report)


@router.post("/daily-readiness")
async def post_daily_readiness(
    body: DailyReadinessRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    data = await upsert_daily_readiness(
        db=db,
        user_id=current_user.id,
        sleep_score=body.sleep_score,
        stress_score=body.stress_score,
        focus_score=body.focus_score,
        notes=body.notes,
        checked_in_via=body.checked_in_via,
    )
    await db.commit()
    return api_success(data)


@router.get("/daily-readiness/today")
async def get_daily_readiness_today(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return api_success(await get_today_readiness(db, current_user.id))
