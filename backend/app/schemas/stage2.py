from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class PlaybookChecklistItemIn(BaseModel):
    id: str | None = None
    label: str = Field(..., min_length=1, max_length=240)
    weight: float = Field(default=1.0, gt=0, le=100)


class PlaybookCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    style_category: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=4000)
    entry_rules: dict[str, Any] | list[Any] | None = None
    exit_rules: dict[str, Any] | list[Any] | None = None
    invalidation_rules: dict[str, Any] | list[Any] | None = None
    checklist_items: list[dict[str, Any] | str] | None = None
    preferred_sessions: list[str] | None = None
    preferred_symbols: list[str] | None = None
    allowed_htf_tfs: list[str] | None = None


class PlaybookUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    style_category: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=4000)
    entry_rules: dict[str, Any] | list[Any] | None = None
    exit_rules: dict[str, Any] | list[Any] | None = None
    invalidation_rules: dict[str, Any] | list[Any] | None = None
    checklist_items: list[dict[str, Any] | str] | None = None
    preferred_sessions: list[str] | None = None
    preferred_symbols: list[str] | None = None
    allowed_htf_tfs: list[str] | None = None
    is_active: bool | None = None


class GhostTradeCreateRequest(BaseModel):
    account_id: UUID | None = None
    setup_id: UUID | None = None
    symbol: str = Field(..., min_length=1, max_length=32)
    direction: Literal["BUY", "SELL"]
    planned_entry: Decimal = Field(..., gt=0)
    planned_sl: Decimal = Field(..., gt=0)
    planned_tp: Decimal = Field(..., gt=0)
    hesitation_reason: str | None = Field(default=None, max_length=2000)
    emotion_tag: str | None = Field(default=None, max_length=64)


class GhostTradeUpdateRequest(BaseModel):
    symbol: str | None = Field(default=None, min_length=1, max_length=32)
    direction: Literal["BUY", "SELL"] | None = None
    setup_id: UUID | None = None
    planned_entry: Decimal | None = Field(default=None, gt=0)
    planned_sl: Decimal | None = Field(default=None, gt=0)
    planned_tp: Decimal | None = Field(default=None, gt=0)
    hesitation_reason: str | None = Field(default=None, max_length=2000)
    emotion_tag: str | None = Field(default=None, max_length=64)
    status: Literal["TRACKING", "WON", "LOST", "EXPIRED", "CANCELLED"] | None = None
    hypothetical_r: Decimal | None = None
    cost_of_hesitation_usd: Decimal | None = None


class GhostTradeResolveRequest(BaseModel):
    status: Literal["WON", "LOST", "EXPIRED"] = "WON"
    hypothetical_r: Decimal | None = None
    exit_price: Decimal | None = None
    risk_usd_override: Decimal | None = Field(default=None, gt=0)


class WhatIfSimulateRequest(BaseModel):
    account_id: UUID | None = None
    symbol: str | None = None
    from_date: datetime | None = None
    to_date: datetime | None = None
    mode: str | None = None
    set_and_forget: bool = False
    exclude_revenge_tilt: bool = False
    exclude_symbols: list[str] = Field(default_factory=list)
    exclude_sessions: list[str] = Field(default_factory=list)
    exclude_news_trades: bool = False
    exclude_setup_ids: list[str] = Field(default_factory=list)
    fixed_risk_pct: float | None = Field(default=None, gt=0, le=20)
    starting_balance: float | None = Field(default=None, gt=0)
    source_scope: Literal["WEIGHTED", "LIVE_ONLY", "HISTORY_ONLY", "ALL_UNWEIGHTED"] = "WEIGHTED"


class TelegramGhostCreateRequest(BaseModel):
    telegram_id: int
    symbol: str = Field(..., min_length=1, max_length=32)
    direction: Literal["BUY", "SELL"]
    planned_entry: Decimal = Field(..., gt=0)
    planned_sl: Decimal = Field(..., gt=0)
    planned_tp: Decimal = Field(..., gt=0)
    hesitation_reason: str | None = Field(default=None, max_length=2000)
    emotion_tag: str | None = Field(default=None, max_length=64)
