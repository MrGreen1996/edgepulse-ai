from __future__ import annotations

import asyncio
import base64
import gc
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import UUID

import httpx
from fastapi import status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings, get_settings
from app.core.redis import RedisManager
from app.core.responses import AppError
from app.models.ai_gamification import (
    AiInteractionAndDebrief,
    GamificationProfile,
    GamificationQuestBadge,
    RiskAndPropProfile,
)
from app.models.analytics import Playbook
from app.models.trading import PendingNearMiss, PostExitAnalysis, Trade, TradeCandle, TradeJournalEntry, TradingAccount
from app.models.user import User
from app.services.cold_start import refresh_dna_calibration_stage
from app.services.economic_calendar import evaluate_trade_news_proximity
from app.services.gamification import evaluate_and_apply_trade_gamification
from app.services.quant_engine import (
    CLOSED_TRADE_STATUSES,
    clean_float,
    compute_backtest_stats,
    compute_mfe_mae_analytics,
    ensure_utc,
    resolve_trade_r,
    to_float,
)
from app.services.risk_prop_guardian import evaluate_account_risk_and_tilt
from app.services.storage import SupabaseStorageClient, storage_client
from app.services.subscription import check_ai_quota_and_increment
from app.services.what_if_engine import simulate_what_if

logger = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class VoiceJournalExtraction(BaseModel):
    transcript: str = ""
    setup_name: str | None = None
    htf_bias: Literal["BULLISH", "BEARISH", "NEUTRAL"] | None = None
    confidence_pct: int | None = Field(default=None, ge=0, le=100)
    emotion_before: list[str] = Field(default_factory=list)
    emotion_during: list[str] = Field(default_factory=list)
    emotion_after: list[str] = Field(default_factory=list)
    sl_reason: str | None = None
    tp_reason: str | None = None
    error_category: Literal["NONE", "SYSTEMIC_STOP", "HUMAN_ERROR"] = "NONE"
    error_tags: list[str] = Field(default_factory=list)
    notes_text: str | None = None


class VisionAuditOutput(BaseModel):
    alignment_score: int = Field(..., ge=0, le=100)
    verdict: Literal["ALIGNED", "PARTIAL", "CONTRADICTS"]
    visual_observations: list[str] = Field(default_factory=list)
    rule_violations: list[str] = Field(default_factory=list)
    coaching_note_fa: str = ""
    coaching_note_en: str = ""


class FlightCheckOutput(BaseModel):
    verdict: Literal["GREEN", "YELLOW", "RED"]
    readiness_score: int = Field(..., ge=0, le=100)
    risk_check_ok: bool = True
    news_check_ok: bool = True
    playbook_check_ok: bool = True
    warnings: list[str] = Field(default_factory=list)
    summary_fa: str = ""
    summary_en: str = ""


class DebriefQuestSuggestion(BaseModel):
    code: str
    title_fa: str
    title_en: str
    criteria_type: str = "NO_SL_TP_MODIFY"
    target_count: int = Field(default=5, ge=1, le=30)
    xp_reward: int = Field(default=100, ge=25, le=500)


class DebriefOutput(BaseModel):
    period_type: str = "WEEKLY"
    biggest_strength_fa: str = ""
    biggest_strength_en: str = ""
    biggest_leak_title: str = ""
    biggest_leak_usd: float = 0.0
    biggest_leak_r: float = 0.0
    prescription_rules: list[str] = Field(default_factory=list)
    suggested_quest: DebriefQuestSuggestion


def _extract_json_block(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.S).strip()
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.S)
        if match:
            try:
                parsed = json.loads(match.group(0))
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
    return {}


class GeminiService:
    """Zero-bloat async httpx REST client for Google Gemini 2.5 Flash & Pro."""

    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
        storage: SupabaseStorageClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.http_client = http_client
        self.storage = storage or storage_client

    async def _post_generate_content(
        self,
        model: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        api_key = (self.settings.GEMINI_API_KEY or "").strip()
        if not api_key and self.http_client is None:
            raise AppError(
                code="GEMINI_NOT_CONFIGURED",
                message="GEMINI_API_KEY is not configured on the server.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        url = f"{GEMINI_BASE_URL}/{model}:generateContent?key={api_key or 'mock-test-key'}"
        owns_client = self.http_client is None
        client = self.http_client or httpx.AsyncClient(timeout=30.0, trust_env=False)
        try:
            max_attempts = 3
            last_exc: Exception | None = None
            for attempt in range(max_attempts):
                try:
                    resp = await client.post(url, json=payload)
                    if resp.status_code in (429, 503) and attempt < max_attempts - 1:
                        delay = 0.05 if self.settings.APP_ENV == "test" else 0.4 * (2**attempt)
                        await asyncio.sleep(delay)
                        continue
                    if resp.status_code >= 400:
                        raise AppError(
                            code="GEMINI_UPSTREAM_ERROR",
                            message=f"Gemini API returned HTTP {resp.status_code}",
                            status_code=status.HTTP_502_BAD_GATEWAY,
                        )
                    return resp.json()
                except httpx.TransportError as exc:
                    last_exc = exc
                    if attempt < max_attempts - 1:
                        delay = 0.05 if self.settings.APP_ENV == "test" else 0.4 * (2**attempt)
                        await asyncio.sleep(delay)
                        continue
            raise AppError(
                code="GEMINI_TRANSPORT_ERROR",
                message=f"Gemini transport failed: {last_exc}",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        finally:
            if owns_client:
                await client.aclose()

    @staticmethod
    def _extract_tokens(raw_resp: dict[str, Any]) -> int | None:
        meta = raw_resp.get("usageMetadata") or {}
        tot = meta.get("totalTokenCount")
        return int(tot) if isinstance(tot, int) else None

    @staticmethod
    def _extract_text_and_calls(raw_resp: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        candidates = raw_resp.get("candidates") or []
        if not candidates:
            return "", []
        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []
        texts: list[str] = []
        calls: list[dict[str, Any]] = []
        for p in parts:
            if isinstance(p, dict):
                if "text" in p and p["text"] is not None:
                    texts.append(str(p["text"]))
                if "functionCall" in p and isinstance(p["functionCall"], dict):
                    calls.append(p["functionCall"])
        return "\n".join(texts).strip(), calls

    async def _log_interaction(
        self,
        db: AsyncSession,
        user_id: UUID,
        interaction_type: str,
        channel: str,
        prompt_summary: str,
        structured_response: dict[str, Any],
        model_used: str,
        tokens_used: int | None,
        trade_id: UUID | None = None,
    ) -> AiInteractionAndDebrief:
        rec = AiInteractionAndDebrief(
            user_id=user_id,
            trade_id=trade_id,
            interaction_type=interaction_type[:32],
            channel=channel[:24],
            prompt_summary=prompt_summary[:2000],
            structured_response=structured_response,
            model_used=model_used[:64],
            tokens_used=tokens_used,
        )
        db.add(rec)
        await db.flush()
        return rec

    async def parse_voice_to_journal(
        self,
        db: AsyncSession,
        user: User,
        audio_bytes: bytes,
        mime_type: str = "audio/ogg",
        trade_id: UUID | None = None,
        channel: str = "WEB",
        redis_mgr: RedisManager | None = None,
    ) -> dict[str, Any]:
        if not audio_bytes:
            raise AppError(
                code="EMPTY_AUDIO",
                message="Voice note audio payload is empty",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        await check_ai_quota_and_increment(db, user.id)

        if trade_id is not None:
            trade = (
                await db.execute(
                    select(Trade)
                    .options(selectinload(Trade.journal_entry))
                    .where(Trade.id == trade_id, Trade.user_id == user.id)
                )
            ).scalar_one_or_none()
        else:
            trade = (
                await db.execute(
                    select(Trade)
                    .options(selectinload(Trade.journal_entry))
                    .where(Trade.user_id == user.id, Trade.status == "OPEN")
                    .order_by(Trade.open_time.desc().nulls_last())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if trade is None:
                trade = (
                    await db.execute(
                        select(Trade)
                        .options(selectinload(Trade.journal_entry))
                        .where(Trade.user_id == user.id)
                        .order_by(Trade.created_at.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()

        if trade is None:
            raise AppError(
                code="TRADE_NOT_FOUND",
                message="No trade found to attach voice journal",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        ext = "webm" if "webm" in mime_type else ("wav" if "wav" in mime_type else "ogg")
        ts_sec = int(datetime.now(timezone.utc).timestamp())
        storage_path = f"{user.id}/{trade.id}/VOICE_{ts_sec}.{ext}"
        if self.storage.is_configured:
            await self.storage.upload_bytes(storage_path, audio_bytes, content_type=mime_type)

        playbooks = list(
            (
                await db.execute(
                    select(Playbook).where(Playbook.user_id == user.id, Playbook.is_active.is_(True))
                )
            )
            .scalars()
            .all()
        )
        pb_names = [pb.name for pb in playbooks]

        schema = {
            "type": "OBJECT",
            "properties": {
                "transcript": {"type": "STRING"},
                "setup_name": {"type": "STRING", "nullable": True},
                "htf_bias": {"type": "STRING", "enum": ["BULLISH", "BEARISH", "NEUTRAL"], "nullable": True},
                "confidence_pct": {"type": "INTEGER", "nullable": True},
                "emotion_before": {"type": "ARRAY", "items": {"type": "STRING"}},
                "emotion_during": {"type": "ARRAY", "items": {"type": "STRING"}},
                "emotion_after": {"type": "ARRAY", "items": {"type": "STRING"}},
                "sl_reason": {"type": "STRING", "nullable": True},
                "tp_reason": {"type": "STRING", "nullable": True},
                "error_category": {"type": "STRING", "enum": ["NONE", "SYSTEMIC_STOP", "HUMAN_ERROR"]},
                "error_tags": {"type": "ARRAY", "items": {"type": "STRING"}},
                "notes_text": {"type": "STRING", "nullable": True},
            },
            "required": ["transcript", "error_category"],
        }

        prompt = (
            f"Transcribe this trader's Persian or English voice note for trade {trade.symbol} ({trade.direction}) "
            f"and extract structured journal fields. Active Playbook setups: {pb_names}. "
            "Map setup_name strictly to one of the active Playbook names if mentioned."
        )
        model = self.settings.GEMINI_FLASH_MODEL
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": prompt},
                        {
                            "inline_data": {
                                "mime_type": mime_type,
                                "data": base64.b64encode(audio_bytes).decode("ascii"),
                            }
                        },
                    ],
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "temperature": 0.1,
            },
        }
        raw_resp = await self._post_generate_content(model, payload)
        text, _calls = self._extract_text_and_calls(raw_resp)
        extracted = VoiceJournalExtraction.model_validate(_extract_json_block(text))

        journal = trade.journal_entry
        if journal is None:
            journal = TradeJournalEntry(trade_id=trade.id)
            db.add(journal)
            await db.flush()

        if extracted.setup_name:
            needle = extracted.setup_name.strip().lower()
            matched_pb = next((p for p in playbooks if p.name.strip().lower() == needle), None)
            if matched_pb:
                journal.setup_id = matched_pb.id

        if extracted.htf_bias is not None:
            journal.htf_bias = extracted.htf_bias
            journal.htf_aligned = (
                (trade.direction == "BUY")
                if extracted.htf_bias == "BULLISH"
                else (trade.direction == "SELL" if extracted.htf_bias == "BEARISH" else False)
            )
        if extracted.confidence_pct is not None:
            journal.confidence_pct = extracted.confidence_pct
        if extracted.emotion_before:
            journal.emotion_before = [e.upper()[:32] for e in extracted.emotion_before]
        if extracted.emotion_during:
            journal.emotion_during = [e.upper()[:32] for e in extracted.emotion_during]
        if extracted.emotion_after:
            journal.emotion_after = [e.upper()[:32] for e in extracted.emotion_after]
        if extracted.sl_reason:
            journal.sl_reason = extracted.sl_reason
        if extracted.tp_reason:
            journal.tp_reason = extracted.tp_reason
        journal.error_category = extracted.error_category
        if extracted.error_tags:
            journal.error_tags = [t.upper()[:48] for t in extracted.error_tags]
        journal.notes_text = extracted.notes_text or extracted.transcript
        journal.voice_transcript = extracted.transcript
        journal.voice_storage_path = storage_path
        journal.is_completed = True
        journal.completed_via = channel.upper()[:16]
        journal.updated_at = datetime.now(timezone.utc)
        trade.updated_at = datetime.now(timezone.utc)

        await db.flush()
        disc = await evaluate_and_apply_trade_gamification(db, trade.id)
        data_out = {
            "trade_id": str(trade.id),
            "symbol": trade.symbol,
            "direction": trade.direction,
            "setup_id": str(journal.setup_id) if journal.setup_id else None,
            "setup_name": extracted.setup_name,
            "voice_storage_path": storage_path,
            "discipline_score": disc["discipline_score"] if disc else trade.discipline_score,
            **extracted.model_dump(),
        }
        await self._log_interaction(
            db=db,
            user_id=user.id,
            trade_id=trade.id,
            interaction_type="VOICE_JOURNAL",
            channel=channel,
            prompt_summary=f"Voice journal ({mime_type}, {len(audio_bytes)} bytes)",
            structured_response=data_out,
            model_used=model,
            tokens_used=self._extract_tokens(raw_resp),
        )
        await db.commit()

        if redis_mgr is not None:
            sync_payload = {
                "trade_id": str(trade.id),
                "user_id": str(user.id),
                "telegram_id": user.telegram_id,
                "symbol": trade.symbol,
                "direction": trade.direction,
                "htf_bias": journal.htf_bias,
                "confidence_pct": journal.confidence_pct,
                "notes_text": journal.notes_text,
                "completed_via": journal.completed_via,
            }
            await redis_mgr.publish_user_event(str(user.id), "journal.updated", sync_payload)
            await redis_mgr.publish_telegram_outbound("journal.updated", sync_payload)

        return data_out

    async def audit_trade_chart_vision(
        self,
        db: AsyncSession,
        user: User,
        trade_id: UUID,
        channel: str = "WEB",
    ) -> dict[str, Any]:
        stmt = (
            select(Trade)
            .options(selectinload(Trade.journal_entry), selectinload(Trade.media))
            .where(Trade.id == trade_id, Trade.user_id == user.id)
        )
        trade = (await db.execute(stmt)).scalar_one_or_none()
        if trade is None:
            raise AppError(
                code="TRADE_NOT_FOUND",
                message="Trade not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        sorted_media = sorted(trade.media, key=lambda m: 0 if "OPEN_ENTRY" in m.media_type else (1 if "HTF" in m.media_type else 2))
        image_parts: list[dict[str, Any]] = []
        for m in sorted_media[:2]:
            img_bytes = await self.storage.download_bytes(m.storage_path)
            if img_bytes:
                image_parts.append(
                    {
                        "inline_data": {
                            "mime_type": "image/png",
                            "data": base64.b64encode(img_bytes).decode("ascii"),
                        }
                    }
                )

        if not image_parts:
            raise AppError(
                code="NO_SCREENSHOT_FOUND",
                message="No chart screenshot found in storage for this trade",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        await check_ai_quota_and_increment(db, user.id)

        pb_rules = "No specific playbook rules linked."
        if trade.journal_entry and trade.journal_entry.setup_id:
            pb = await db.get(Playbook, trade.journal_entry.setup_id)
            if pb:
                pb_rules = (
                    f"Playbook: {pb.name} | Entry Rules: {pb.entry_rules} | "
                    f"Exit Rules: {pb.exit_rules} | Invalidation: {pb.invalidation_rules}"
                )

        schema = {
            "type": "OBJECT",
            "properties": {
                "alignment_score": {"type": "INTEGER"},
                "verdict": {"type": "STRING", "enum": ["ALIGNED", "PARTIAL", "CONTRADICTS"]},
                "visual_observations": {"type": "ARRAY", "items": {"type": "STRING"}},
                "rule_violations": {"type": "ARRAY", "items": {"type": "STRING"}},
                "coaching_note_fa": {"type": "STRING"},
                "coaching_note_en": {"type": "STRING"},
            },
            "required": ["alignment_score", "verdict", "coaching_note_fa", "coaching_note_en"],
        }

        prompt = (
            f"Perform an objective Multimodal Vision Audit on {trade.symbol} ({trade.direction}). "
            f"Entry={trade.actual_entry_price}, InitialSL={trade.initial_sl}, InitialTP={trade.initial_tp}. "
            f"{pb_rules}. Detect extended candles, S/R collisions, and playbook adherence."
        )
        model = self.settings.GEMINI_FLASH_MODEL
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}, *image_parts]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "temperature": 0.1,
            },
        }
        raw_resp = await self._post_generate_content(model, payload)
        text, _calls = self._extract_text_and_calls(raw_resp)
        parsed = VisionAuditOutput.model_validate(_extract_json_block(text))
        result_dict = parsed.model_dump()

        journal = trade.journal_entry
        if journal is None:
            journal = TradeJournalEntry(trade_id=trade.id)
            db.add(journal)
            await db.flush()
        journal.ai_vision_audit = result_dict
        journal.updated_at = datetime.now(timezone.utc)
        await db.flush()

        disc = await evaluate_and_apply_trade_gamification(db, trade.id)
        result_dict["discipline_score"] = disc["discipline_score"] if disc else trade.discipline_score

        await self._log_interaction(
            db=db,
            user_id=user.id,
            trade_id=trade.id,
            interaction_type="VISION_AUDIT",
            channel=channel,
            prompt_summary=prompt,
            structured_response=result_dict,
            model_used=model,
            tokens_used=self._extract_tokens(raw_resp),
        )
        await db.commit()
        return result_dict

    async def run_pre_trade_flight_check(
        self,
        db: AsyncSession,
        user: User,
        symbol: str,
        direction: Literal["BUY", "SELL"],
        setup_id: UUID | None = None,
        entry_price: float | None = None,
        sl_price: float | None = None,
        tp_price: float | None = None,
        risk_pct: float | None = None,
        idea_text: str | None = None,
        chart_image_bytes: bytes | None = None,
        image_mime_type: str = "image/png",
        channel: str = "WEB",
    ) -> dict[str, Any]:
        await check_ai_quota_and_increment(db, user.id)
        now = datetime.now(timezone.utc)
        sym = symbol.strip().upper()

        account = (
            await db.execute(
                select(TradingAccount)
                .where(TradingAccount.user_id == user.id)
                .order_by(TradingAccount.created_at.asc())
                .limit(1)
            )
        ).scalar_one_or_none()

        risk_snapshot: dict[str, Any] = {}
        max_risk_pct = 1.0
        news_restriction_mins = 2
        if account is not None:
            risk_snapshot = await evaluate_account_risk_and_tilt(db, account.id, emit_alerts=False)
            rp = (
                await db.execute(
                    select(RiskAndPropProfile).where(RiskAndPropProfile.account_id == account.id)
                )
            ).scalar_one_or_none()
            if rp is not None:
                max_risk_pct = float(rp.max_risk_per_trade_pct)
                news_restriction_mins = int(rp.news_restriction_mins)

        news_prox = await evaluate_trade_news_proximity(
            db=db, symbol=sym, open_time=now, window_minutes=max(30, news_restriction_mins)
        )
        nearest_abs = to_float(news_prox.get("abs_minutes_to_event"))
        high_news_blocked = bool(
            risk_snapshot.get("in_news_blackout")
            or (
                nearest_abs is not None
                and news_prox.get("nearest_event_impact") == "HIGH"
                and nearest_abs <= news_restriction_mins
            )
        )
        hard_locked = bool(account and account.is_hard_locked)
        risk_exceeded = bool(risk_pct is not None and risk_pct > max_risk_pct)

        pb_info = "No setup selected."
        if setup_id is not None:
            pb = await db.get(Playbook, setup_id)
            if pb and pb.user_id == user.id:
                pb_info = f"Setup={pb.name}, EntryRules={pb.entry_rules}, PreferredSessions={pb.preferred_sessions}"

        schema = {
            "type": "OBJECT",
            "properties": {
                "verdict": {"type": "STRING", "enum": ["GREEN", "YELLOW", "RED"]},
                "readiness_score": {"type": "INTEGER"},
                "risk_check_ok": {"type": "BOOLEAN"},
                "news_check_ok": {"type": "BOOLEAN"},
                "playbook_check_ok": {"type": "BOOLEAN"},
                "warnings": {"type": "ARRAY", "items": {"type": "STRING"}},
                "summary_fa": {"type": "STRING"},
                "summary_en": {"type": "STRING"},
            },
            "required": ["verdict", "readiness_score", "summary_fa", "summary_en"],
        }

        prompt = (
            f"Pre-Trade 5s Flight Check for {sym} {direction} | Entry={entry_price} SL={sl_price} TP={tp_price} "
            f"PlannedRiskPct={risk_pct}% (MaxAllowed={max_risk_pct}%). "
            f"HardLocked={hard_locked}, HighNewsBlackout={high_news_blocked}, NearestNews={news_prox.get('nearest_event_title')}, "
            f"DailyHP={risk_snapshot.get('daily_hp_remaining_pct', 100)}%, Tilt={risk_snapshot.get('tilt_meter_score', 0)}. "
            f"{pb_info}. Trader Idea: {idea_text or 'N/A'}."
        )
        parts: list[dict[str, Any]] = [{"text": prompt}]
        if chart_image_bytes:
            parts.append(
                {
                    "inline_data": {
                        "mime_type": image_mime_type,
                        "data": base64.b64encode(chart_image_bytes).decode("ascii"),
                    }
                }
            )

        model = self.settings.GEMINI_FLASH_MODEL
        payload = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "temperature": 0.1,
            },
        }
        raw_resp = await self._post_generate_content(model, payload)
        text, _calls = self._extract_text_and_calls(raw_resp)
        fc = FlightCheckOutput.model_validate(_extract_json_block(text))

        # Hard deterministic safety override: NEVER trust optimistic AI under hard risk/news/lock breach
        warnings = list(fc.warnings)
        forced_red_reasons: list[str] = []
        if hard_locked:
            fc.risk_check_ok = False
            forced_red_reasons.append("HARD_LOCK_ACTIVE")
            warnings.append("Account Hard Lock is active; trading is blocked.")
        if high_news_blocked:
            fc.news_check_ok = False
            forced_red_reasons.append("HIGH_NEWS_BLACKOUT")
            warnings.append(
                f"Within {news_restriction_mins}m HIGH news restriction window ({news_prox.get('nearest_event_title')})."
            )
        if risk_exceeded:
            fc.risk_check_ok = False
            forced_red_reasons.append("RISK_LIMIT_EXCEEDED")
            warnings.append(f"Planned risk {risk_pct}% exceeds account max {max_risk_pct}%.")

        if forced_red_reasons:
            fc.verdict = "RED"
            fc.readiness_score = min(fc.readiness_score, 20)

        out = {
            **fc.model_dump(),
            "warnings": warnings,
            "forced_guardrails": forced_red_reasons,
            "news_proximity": news_prox,
            "risk_snapshot": {
                "daily_hp_remaining_pct": risk_snapshot.get("daily_hp_remaining_pct", 100.0),
                "tilt_meter_score": risk_snapshot.get("tilt_meter_score", 0),
                "is_hard_locked": hard_locked,
            },
        }
        await self._log_interaction(
            db=db,
            user_id=user.id,
            interaction_type="FLIGHT_CHECK",
            channel=channel,
            prompt_summary=prompt,
            structured_response=out,
            model_used=model,
            tokens_used=self._extract_tokens(raw_resp),
        )
        await db.commit()
        return out

    async def _load_candles_for_intervened_trades(
        self,
        db: AsyncSession,
        trades: list[Trade],
        max_trades: int = 50,
    ) -> dict[str, list[TradeCandle]]:
        """Load non-pre-entry candles ONLY for trades that had manual interventions."""
        intervened_ids = [t.id for t in trades if t.interventions][:max_trades]
        if not intervened_ids:
            return {}
        rows = (
            await db.execute(
                select(TradeCandle)
                .where(
                    TradeCandle.trade_id.in_(intervened_ids),
                    TradeCandle.bar_phase != "PRE_ENTRY",
                )
                .order_by(TradeCandle.bar_time.asc())
                .limit(max_trades * 200)
            )
        ).scalars().all()
        grouped: dict[str, list[TradeCandle]] = {}
        for bar in rows:
            grouped.setdefault(str(bar.trade_id), []).append(bar)
        return grouped

    async def generate_debrief(
        self,
        db: AsyncSession,
        user: User,
        period_days: int = 7,
        channel: str = "WEB",
    ) -> dict[str, Any]:
        await check_ai_quota_and_increment(db, user.id)
        period_type = "DAILY" if period_days <= 1 else "WEEKLY"
        since = datetime.now(timezone.utc) - timedelta(days=max(1, period_days))

        stmt = (
            select(Trade)
            .options(selectinload(Trade.journal_entry), selectinload(Trade.interventions))
            .where(
                Trade.user_id == user.id,
                Trade.status.in_(list(CLOSED_TRADE_STATUSES)),
                Trade.close_time >= since,
            )
        )
        trades = list((await db.execute(stmt)).scalars().all())
        bt = compute_backtest_stats(trades)
        candles_map = await self._load_candles_for_intervened_trades(db, trades)
        saf = simulate_what_if(trades, {"set_and_forget": True}, candles_by_trade_id=candles_map)
        no_tilt = simulate_what_if(trades, {"exclude_revenge_tilt": True})

        error_counts: dict[str, int] = {}
        disc_scores: list[int] = []
        for tr in trades:
            if tr.discipline_score is not None:
                disc_scores.append(tr.discipline_score)
            if tr.journal_entry and tr.journal_entry.error_tags:
                for tag in tr.journal_entry.error_tags:
                    error_counts[tag] = error_counts.get(tag, 0) + 1

        avg_disc = round(sum(disc_scores) / len(disc_scores), 1) if disc_scores else 0.0
        top_tags = sorted(error_counts.items(), key=lambda x: x[1], reverse=True)[:5]

        schema = {
            "type": "OBJECT",
            "properties": {
                "period_type": {"type": "STRING"},
                "biggest_strength_fa": {"type": "STRING"},
                "biggest_strength_en": {"type": "STRING"},
                "biggest_leak_title": {"type": "STRING"},
                "biggest_leak_usd": {"type": "NUMBER"},
                "biggest_leak_r": {"type": "NUMBER"},
                "prescription_rules": {"type": "ARRAY", "items": {"type": "STRING"}},
                "suggested_quest": {
                    "type": "OBJECT",
                    "properties": {
                        "code": {"type": "STRING"},
                        "title_fa": {"type": "STRING"},
                        "title_en": {"type": "STRING"},
                        "criteria_type": {"type": "STRING"},
                        "target_count": {"type": "INTEGER"},
                        "xp_reward": {"type": "INTEGER"},
                    },
                    "required": ["code", "title_fa", "title_en", "criteria_type", "target_count", "xp_reward"],
                },
            },
            "required": [
                "biggest_strength_fa",
                "biggest_strength_en",
                "biggest_leak_title",
                "prescription_rules",
                "suggested_quest",
            ],
        }

        prompt = (
            f"Generate an executive {period_type} trading debrief from exact telemetry: "
            f"Trades={bt['total_trades']}, WinRate={bt['win_rate_pct']}%, TotalR={bt['total_r']}, "
            f"NetPnL=${bt['net_pnl_usd']}, AvgDiscipline={avg_disc}/100, "
            f"SetAndForgetDeltaPnL=${saf['delta']['net_pnl_usd']}, TiltExclusionDeltaPnL=${no_tilt['delta']['net_pnl_usd']}, "
            f"TopErrorTags={top_tags}. Provide STRICTLY 1 to 2 actionable prescription rules and one dynamic quest."
        )
        model = self.settings.GEMINI_FLASH_MODEL
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": schema,
                "temperature": 0.2,
            },
        }
        raw_resp = await self._post_generate_content(model, payload)
        text, _calls = self._extract_text_and_calls(raw_resp)
        debrief = DebriefOutput.model_validate(_extract_json_block(text))
        debrief.prescription_rules = debrief.prescription_rules[:2] or [
            "Honor initial SL/TP without widening stops."
        ]

        # Create/activate suggested AI Boss-Fight Quest if not already active
        q_code = debrief.suggested_quest.code.upper()[:64]
        existing_q = (
            await db.execute(
                select(GamificationQuestBadge).where(
                    GamificationQuestBadge.user_id == user.id,
                    GamificationQuestBadge.item_type == "QUEST",
                    GamificationQuestBadge.code == q_code,
                    GamificationQuestBadge.status == "ACTIVE",
                )
            )
        ).scalar_one_or_none()
        created_quest_id: str | None = str(existing_q.id) if existing_q else None
        if existing_q is None:
            q_row = GamificationQuestBadge(
                user_id=user.id,
                item_type="QUEST",
                code=q_code,
                title=debrief.suggested_quest.title_en[:160],
                description=debrief.suggested_quest.title_fa,
                criteria_json={"criteria_type": debrief.suggested_quest.criteria_type},
                progress_current=0,
                progress_target=debrief.suggested_quest.target_count,
                status="ACTIVE",
                xp_reward=debrief.suggested_quest.xp_reward,
                expires_at=datetime.now(timezone.utc) + timedelta(days=7),
            )
            db.add(q_row)
            await db.flush()
            created_quest_id = str(q_row.id)

        out = {
            **debrief.model_dump(),
            "period_type": period_type,
            "telemetry": {
                "total_trades": bt["total_trades"],
                "win_rate_pct": bt["win_rate_pct"],
                "total_r": bt["total_r"],
                "net_pnl_usd": bt["net_pnl_usd"],
                "avg_discipline_score": avg_disc,
                "set_and_forget_delta": saf["delta"],
                "tilt_exclusion_delta": no_tilt["delta"],
            },
            "created_quest_id": created_quest_id,
        }
        await self._log_interaction(
            db=db,
            user_id=user.id,
            interaction_type=f"{period_type}_DEBRIEF",
            channel=channel,
            prompt_summary=prompt,
            structured_response=out,
            model_used=model,
            tokens_used=self._extract_tokens(raw_resp),
        )
        await db.commit()
        gc.collect()
        return out

    async def _execute_edge_tool(
        self,
        db: AsyncSession,
        user_id: UUID,
        name: str,
        args: dict[str, Any],
    ) -> dict[str, Any]:
        """Strictly user_id-scoped deterministic Python analytics tools (zero raw LLM SQL)."""
        base_trades = list(
            (
                await db.execute(
                    select(Trade)
                    .options(
                        selectinload(Trade.journal_entry),
                        selectinload(Trade.interventions),
                    )
                    .where(Trade.user_id == user_id)
                )
            )
            .scalars()
            .all()
        )

        if name == "get_filtered_performance":
            filtered = base_trades
            days = args.get("days")
            if isinstance(days, (int, float)) and days > 0:
                cutoff = datetime.now(timezone.utc) - timedelta(days=int(days))
                filtered = [
                    t for t in filtered if (ensure_utc(t.close_time) or ensure_utc(t.open_time) or cutoff) >= cutoff
                ]
            if args.get("symbol"):
                sym = str(args["symbol"]).strip().upper()
                filtered = [t for t in filtered if t.symbol == sym]
            if args.get("session"):
                sess = str(args["session"]).strip().upper()
                filtered = [t for t in filtered if (t.session or "").upper() == sess]
            if args.get("direction"):
                d = str(args["direction"]).strip().upper()
                filtered = [t for t in filtered if t.direction == d]
            if args.get("prev_trade_outcome"):
                po = str(args["prev_trade_outcome"]).strip().upper()
                filtered = [t for t in filtered if (t.prev_trade_outcome or "").upper() == po]
            if args.get("regime"):
                reg = str(args["regime"]).strip().upper()
                filtered = [
                    t for t in filtered
                    if str((t.market_regime or {}).get("regime", "")).upper() == reg
                ]
            if args.get("is_news_trade") is not None:
                flag = bool(args["is_news_trade"])
                filtered = [
                    t for t in filtered
                    if bool((t.news_proximity or {}).get("is_news_trade")) == flag
                ]
            if args.get("setup_name"):
                sname = str(args["setup_name"]).strip().lower()
                pbs = (
                    await db.execute(select(Playbook).where(Playbook.user_id == user_id))
                ).scalars().all()
                matched_ids = {p.id for p in pbs if p.name.strip().lower() == sname}
                filtered = [
                    t for t in filtered if t.journal_entry and t.journal_entry.setup_id in matched_ids
                ]
            bt = compute_backtest_stats(filtered)
            return {
                "total_trades": bt["total_trades"],
                "win_rate_pct": bt["win_rate_pct"],
                "expectancy_r": bt["expectancy_r"],
                "profit_factor": bt["profit_factor"],
                "total_r": bt["total_r"],
                "net_pnl_usd": bt["net_pnl_usd"],
                "session_breakdown": bt["session_breakdown"],
            }

        if name == "get_mfe_mae_and_stop_hunt_stats":
            sym = str(args["symbol"]).upper() if args.get("symbol") else None
            subset = [t for t in base_trades if (sym is None or t.symbol == sym)]
            mm = compute_mfe_mae_analytics(subset)
            pe_rows = (
                await db.execute(
                    select(PostExitAnalysis)
                    .join(Trade, PostExitAnalysis.trade_id == Trade.id)
                    .where(Trade.user_id == user_id)
                )
            ).scalars().all()
            nm_rows = (
                await db.execute(
                    select(PendingNearMiss)
                    .join(Trade, PendingNearMiss.trade_id == Trade.id)
                    .where(Trade.user_id == user_id)
                )
            ).scalars().all()
            return {
                "optimal_sl_80th_r": mm["optimal_sl_80th_r"],
                "optimal_tp_75th_r": mm["optimal_tp_75th_r"],
                "sl_expectancy_uplift_pct": mm["sl_expectancy_uplift_pct"],
                "stop_hunts_detected": sum(1 for p in pe_rows if p.hit_tp_after_sl),
                "post_exit_count": len(pe_rows),
                "near_miss_count": len(nm_rows),
            }

        if name == "get_what_if_delta":
            sym = str(args["symbol"]).upper() if args.get("symbol") else None
            subset = [t for t in base_trades if (sym is None or t.symbol == sym)]
            use_saf = bool(args.get("set_and_forget", False))
            candles_map = (
                await self._load_candles_for_intervened_trades(db, subset) if use_saf else None
            )
            res = simulate_what_if(
                subset,
                {
                    "set_and_forget": use_saf,
                    "exclude_revenge_tilt": bool(args.get("exclude_revenge_tilt", False)),
                    "exclude_news_trades": bool(args.get("exclude_news_trades", False)),
                },
                candles_by_trade_id=candles_map,
            )
            return {"delta": res["delta"], "excluded": res["excluded_trade_count"], "modified": res["modified_trade_count"]}

        if name == "get_playbook_comparison":
            pbs = (
                await db.execute(select(Playbook).where(Playbook.user_id == user_id, Playbook.is_active.is_(True)))
            ).scalars().all()
            out = []
            for pb in pbs:
                pb_trades = [t for t in base_trades if t.journal_entry and t.journal_entry.setup_id == pb.id]
                bt = compute_backtest_stats(pb_trades)
                out.append(
                    {
                        "name": pb.name,
                        "trades": bt["total_trades"],
                        "win_rate_pct": bt["win_rate_pct"],
                        "expectancy_r": bt["expectancy_r"],
                        "total_r": bt["total_r"],
                    }
                )
            return {"playbooks": out}

        if name == "get_discipline_and_tilt_profile":
            gp = (
                await db.execute(select(GamificationProfile).where(GamificationProfile.user_id == user_id))
            ).scalar_one_or_none()
            scores = [t.discipline_score for t in base_trades if t.discipline_score is not None]
            return {
                "total_xp": gp.total_xp if gp else 0,
                "level_rank": gp.level_rank if gp else "Rookie",
                "tilt_meter_score": gp.tilt_meter_score if gp else 0,
                "daily_hp_remaining_pct": float(gp.daily_hp_remaining_pct) if gp else 100.0,
                "avg_discipline_score": clean_float(sum(scores) / len(scores), 1) if scores else None,
            }

        if name == "get_ghost_trade_hesitation_cost":
            from app.models.trading import GhostTrade

            ghosts = (
                await db.execute(select(GhostTrade).where(GhostTrade.user_id == user_id))
            ).scalars().all()
            return {
                "total_ghost_trades": len(ghosts),
                "won_count": sum(1 for g in ghosts if g.status == "WON"),
                "lost_count": sum(1 for g in ghosts if g.status == "LOST"),
                "total_cost_of_hesitation_usd": round(sum(max(0.0, to_float(g.cost_of_hesitation_usd) or 0.0) for g in ghosts), 2),
                "total_hypothetical_r": round(sum(to_float(g.hypothetical_r) or 0.0 for g in ghosts if g.hypothetical_r is not None), 2),
            }

        return {"error": f"Unknown tool {name}"}

    async def chat_with_your_edge(
        self,
        db: AsyncSession,
        user: User,
        question: str,
        channel: str = "WEB",
    ) -> dict[str, Any]:
        await check_ai_quota_and_increment(db, user.id)
        tool_declarations = [
            {
                "name": "get_filtered_performance",
                "description": "Compute win rate, expectancy, profit factor, and R breakdown for filtered closed trades belonging strictly to this user.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "symbol": {"type": "STRING"},
                        "session": {"type": "STRING"},
                        "direction": {"type": "STRING"},
                        "prev_trade_outcome": {"type": "STRING"},
                        "regime": {"type": "STRING"},
                        "is_news_trade": {"type": "BOOLEAN"},
                        "setup_name": {"type": "STRING"},
                        "days": {"type": "INTEGER"},
                    },
                },
            },
            {
                "name": "get_mfe_mae_and_stop_hunt_stats",
                "description": "Inspect optimal MFE/MAE R percentiles, stop-hunts, and near-miss counts.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {"symbol": {"type": "STRING"}},
                },
            },
            {
                "name": "get_what_if_delta",
                "description": "Compare real PnL/R vs simulated Set-and-Forget, no-tilt, or no-news execution.",
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "set_and_forget": {"type": "BOOLEAN"},
                        "exclude_revenge_tilt": {"type": "BOOLEAN"},
                        "exclude_news_trades": {"type": "BOOLEAN"},
                        "symbol": {"type": "STRING"},
                    },
                },
            },
            {
                "name": "get_playbook_comparison",
                "description": "Compare quantitative stats across the user's Living Playbooks.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "get_discipline_and_tilt_profile",
                "description": "Return trader XP, Rank, Daily HP, Tilt Meter score, and Avg Discipline Score.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
            {
                "name": "get_ghost_trade_hesitation_cost",
                "description": "Return Ghost Trade count and Cost of Hesitation in USD & R.",
                "parameters": {"type": "OBJECT", "properties": {}},
            },
        ]

        system_inst = (
            "You are EdgePulse Institutional Quant Co-Pilot. NEVER guess statistics — ALWAYS invoke one or more "
            "deterministic Python tools first to retrieve real telemetry for this trader. Respond with a valid JSON "
            'object containing {"answer_markdown": "<concise Persian or English answer matching user language>", '
            '"chart_spec": {"type": "bar"|"line", "title": "...", "labels": [...], "values": [...]} | null}.'
        )
        contents: list[dict[str, Any]] = [
            {"role": "user", "parts": [{"text": f"{system_inst}\n\nQuestion: {question}"}]}
        ]
        model = self.settings.GEMINI_PRO_MODEL
        tool_data_used: list[dict[str, Any]] = []
        total_tokens = 0
        final_text = ""

        for _round in range(4):
            raw_resp = await self._post_generate_content(
                model,
                {
                    "contents": contents,
                    "tools": [{"functionDeclarations": tool_declarations}],
                    "generationConfig": {"temperature": 0.1},
                },
            )
            tokens = self._extract_tokens(raw_resp)
            if tokens:
                total_tokens += tokens
            text, calls = self._extract_text_and_calls(raw_resp)
            if calls:
                contents.append(
                    {
                        "role": "model",
                        "parts": [{"functionCall": c} for c in calls],
                    }
                )
                fn_responses = []
                for call in calls:
                    fn_name = str(call.get("name", ""))
                    fn_args = call.get("args") or {}
                    tool_result = await self._execute_edge_tool(db, user.id, fn_name, fn_args)
                    tool_data_used.append({"tool": fn_name, "args": fn_args, "result": tool_result})
                    fn_responses.append(
                        {
                            "functionResponse": {
                                "name": fn_name,
                                "response": tool_result,
                            }
                        }
                    )
                contents.append({"role": "user", "parts": fn_responses})
                continue

            final_text = text
            break

        parsed = _extract_json_block(final_text)
        answer_md = str(parsed.get("answer_markdown") or final_text or "No response generated.")
        chart_spec = parsed.get("chart_spec") if isinstance(parsed.get("chart_spec"), dict) else None

        result = {
            "question": question,
            "answer_markdown": answer_md,
            "tool_data_used": tool_data_used,
            "chart_spec": chart_spec,
        }
        await self._log_interaction(
            db=db,
            user_id=user.id,
            interaction_type="EDGE_CHAT",
            channel=channel,
            prompt_summary=question[:1000],
            structured_response=result,
            model_used=model,
            tokens_used=total_tokens or None,
        )
        await db.commit()
        return result
