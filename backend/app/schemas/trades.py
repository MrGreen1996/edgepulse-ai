from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator


ExitReason = Literal[
    "TAKE_PROFIT", "STOP_LOSS", "MANUAL_EXIT", "BREAK_EVEN", "TRAILING_STOP",
    "SIGNAL_EXIT", "SL", "TP", "MANUAL", "OTHER", "NOT_FOLLOWING_PLAN", "CUSTOM",
]


class TradeJournalPatchRequest(BaseModel):
    setup_id: UUID | None = None
    setup_grade: Literal["A+", "A", "B", "C"] | None = None
    htf_bias: Literal["BULLISH", "BEARISH", "NEUTRAL"] | None = None
    sl_reason: str | None = Field(default=None, max_length=1000)
    tp_reason: str | None = Field(default=None, max_length=1000)
    exit_reason: ExitReason | None = None
    exit_reason_custom: str | None = Field(default=None, max_length=280)
    confidence_pct: int | None = Field(default=None, ge=0, le=100)
    emotion_before: list[str] | None = None
    emotion_during: list[str] | None = None
    emotion_after: list[str] | None = None
    error_category: Literal["NONE", "SYSTEMIC_STOP", "HUMAN_ERROR"] | None = None
    error_tags: list[str] | None = None
    notes_text: str | None = Field(default=None, max_length=4000)
    checklist_snapshot: dict[str, Any] | None = None
    completed_via: Literal["WEB", "TELEGRAM", "MT_PANEL", "ANDROID"] = "WEB"

    @model_validator(mode="before")
    @classmethod
    def clear_non_custom_reason(cls, values: Any) -> Any:
        if isinstance(values, dict) and "exit_reason" in values and values["exit_reason"] != "CUSTOM":
            return {**values, "exit_reason_custom": None}
        return values

    @field_validator("exit_reason_custom", mode="before")
    @classmethod
    def trim_custom_reason(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_exit_reason(self) -> TradeJournalPatchRequest:
        if self.exit_reason == "CUSTOM" and not self.exit_reason_custom:
            raise ValueError("A non-empty custom exit reason is required")
        return self


class TradeJournalOut(BaseModel):
    id: UUID
    trade_id: UUID
    setup_id: UUID | None
    setup_grade: str | None
    htf_bias: str | None
    htf_aligned: bool | None
    sl_reason: str | None
    tp_reason: str | None
    exit_reason: str | None = None
    exit_reason_custom: str | None = None
    confidence_pct: int | None
    emotion_before: list[str] | None
    emotion_during: list[str] | None
    emotion_after: list[str] | None
    error_category: str
    error_tags: list[str] | None
    notes_text: str | None
    voice_transcript: str | None = None
    voice_storage_path: str | None = None
    ai_vision_audit: dict[str, Any] | None = None
    checklist_snapshot: dict[str, Any] | None = None
    is_completed: bool
    completed_via: str | None
    updated_at: datetime


class TradeInterventionOut(BaseModel):
    id: UUID
    event_time: datetime
    intervention_type: str
    old_sl: Decimal | None
    new_sl: Decimal | None
    old_tp: Decimal | None
    new_tp: Decimal | None
    closed_volume: Decimal | None
    price_at_event: Decimal | None
    r_at_event: Decimal | None
    user_justification: str | None


class TradeMediaOut(BaseModel):
    id: UUID
    media_type: str
    timeframe: str | None
    storage_path: str
    signed_url: str | None
    captured_at: datetime


class TradeSummaryOut(BaseModel):
    id: UUID
    account_id: UUID
    broker_ticket: int
    symbol: str
    direction: str
    order_type: str
    status: str
    entry_tf: str | None
    analysis_tf: str | None
    session: str | None
    open_time: datetime | None
    close_time: datetime | None
    volume_lots: Decimal
    actual_entry_price: Decimal | None
    exit_price: Decimal | None
    initial_sl: Decimal | None
    final_sl: Decimal | None
    initial_tp: Decimal | None
    final_tp: Decimal | None
    net_pnl: Decimal | None
    rr_planned: Decimal | None
    rr_realized: Decimal | None
    rr_max_potential: Decimal | None
    mfe_pips: Decimal | None
    mae_pips: Decimal | None
    mfe_r: Decimal | None
    mae_r: Decimal | None
    discipline_score: int | None
    is_imported_history: bool
    journal_completed: bool
    updated_at: datetime


class TradeDetailOut(TradeSummaryOut):
    planned_entry_price: Decimal | None
    slippage_points: Decimal | None
    spread_at_entry: Decimal | None
    commission: Decimal
    swap: Decimal
    gross_pnl: Decimal | None
    risk_amount_usd: Decimal | None
    risk_percent: Decimal | None
    entry_efficiency_pct: Decimal | None
    exit_efficiency_pct: Decimal | None
    holding_seconds: int | None
    atr_entry: Decimal | None
    atr_exit: Decimal | None
    stop_to_atr_ratio: Decimal | None
    market_regime: dict[str, Any] | None = None
    news_proximity: dict[str, Any] | None = None
    potential_gap: dict[str, Any] | None = None
    post_exit_analyses: list[dict[str, Any]] = Field(default_factory=list)
    mentor_comments: list[dict[str, Any]] = Field(default_factory=list)
    journal_entry: TradeJournalOut | None
    interventions: list[TradeInterventionOut]
    media: list[TradeMediaOut]
    candle_counts: dict[str, int]
