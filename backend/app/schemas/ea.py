from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


def _zero_to_none(v: Decimal | None) -> Decimal | None:
    if v is None or v <= 0:
        return None
    return v


class CandleBarIn(BaseModel):
    timeframe: str = Field(..., min_length=2, max_length=10)
    bar_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    tick_volume: int = Field(default=0, ge=0)


class EaHeartbeatRequest(BaseModel):
    broker_name: str | None = Field(default=None, max_length=120)
    server_name: str | None = Field(default=None, max_length=120)
    account_number: str | None = Field(default=None, max_length=64)
    platform: Literal["MT4", "MT5"] | None = None
    currency: str | None = Field(default=None, max_length=10)
    balance: Decimal
    equity: Decimal
    margin: Decimal | None = None
    floating_pnl: Decimal | None = None
    open_tickets: list[int] = Field(default_factory=list)
    chart_symbol: str | None = None
    chart_spread: Decimal | None = None


class EaPendingEventRequest(BaseModel):
    broker_ticket: int
    event_action: Literal[
        "PENDING_PLACED",
        "PENDING_MODIFIED",
        "PENDING_CANCELLED",
        "PENDING_EXPIRED",
    ]
    symbol: str = Field(..., min_length=1, max_length=32)
    direction: Literal["BUY", "SELL"]
    order_type: Literal["BUY_LIMIT", "SELL_LIMIT", "BUY_STOP", "SELL_STOP"]
    entry_price: Decimal
    sl: Decimal | None = None
    tp: Decimal | None = None
    volume_lots: Decimal = Field(..., gt=0)
    closest_market_price: Decimal | None = None
    spread_at_event: Decimal | None = None
    atr_entry: Decimal | None = None
    entry_tf: str | None = Field(default=None, max_length=10)
    event_time: datetime

    @field_validator("sl", "tp", mode="after")
    @classmethod
    def _normalize_sl_tp(cls, v: Decimal | None) -> Decimal | None:
        return _zero_to_none(v)


class EaTradeOpenedRequest(BaseModel):
    broker_ticket: int
    symbol: str = Field(..., min_length=1, max_length=32)
    direction: Literal["BUY", "SELL"]
    order_type: Literal["MARKET", "BUY_LIMIT", "SELL_LIMIT", "BUY_STOP", "SELL_STOP"] = "MARKET"
    entry_tf: str | None = Field(default="M15", max_length=10)
    analysis_tf: str | None = Field(default="H1", max_length=10)
    open_time: datetime
    volume_lots: Decimal = Field(..., gt=0)
    planned_entry_price: Decimal | None = None
    actual_entry_price: Decimal
    initial_sl: Decimal | None = None
    initial_tp: Decimal | None = None
    slippage_points: Decimal | None = None
    spread_at_entry: Decimal | None = None
    atr_entry: Decimal | None = None
    risk_amount_usd: Decimal | None = None
    risk_percent: Decimal | None = None
    pre_entry_candles: list[CandleBarIn] = Field(default_factory=list, max_length=200)

    @field_validator("initial_sl", "initial_tp", mode="after")
    @classmethod
    def _normalize_sl_tp(cls, v: Decimal | None) -> Decimal | None:
        return _zero_to_none(v)


class EaTradeModifiedRequest(BaseModel):
    broker_ticket: int
    event_time: datetime
    old_sl: Decimal | None = None
    new_sl: Decimal | None = None
    old_tp: Decimal | None = None
    new_tp: Decimal | None = None
    closed_volume: Decimal | None = Field(default=None, ge=0)
    price_at_event: Decimal | None = None
    intervention_hint: str | None = None

    @field_validator("old_sl", "new_sl", "old_tp", "new_tp", mode="after")
    @classmethod
    def _normalize_sl_tp(cls, v: Decimal | None) -> Decimal | None:
        return _zero_to_none(v)


class EaTradeClosedRequest(BaseModel):
    broker_ticket: int
    close_time: datetime
    exit_price: Decimal
    gross_pnl: Decimal
    net_pnl: Decimal
    commission: Decimal = Decimal("0.0000")
    swap: Decimal = Decimal("0.0000")
    mfe_pips: Decimal | None = None
    mae_pips: Decimal | None = None
    mfe_price_distance: Decimal | None = None
    mae_price_distance: Decimal | None = None
    atr_exit: Decimal | None = None
    final_sl: Decimal | None = None
    final_tp: Decimal | None = None
    close_reason: Literal["SL", "TP", "MANUAL", "OTHER"] | None = None
    in_trade_candles: list[CandleBarIn] = Field(default_factory=list, max_length=200)

    @field_validator("final_sl", "final_tp", mode="after")
    @classmethod
    def _normalize_sl_tp(cls, v: Decimal | None) -> Decimal | None:
        return _zero_to_none(v)


class EaHistoryTradeIn(BaseModel):
    broker_ticket: int
    symbol: str = Field(..., min_length=1, max_length=32)
    direction: Literal["BUY", "SELL"]
    order_type: Literal["MARKET", "BUY_LIMIT", "SELL_LIMIT", "BUY_STOP", "SELL_STOP"] = "MARKET"
    open_time: datetime
    close_time: datetime
    volume_lots: Decimal = Field(..., gt=0)
    actual_entry_price: Decimal
    exit_price: Decimal
    initial_sl: Decimal | None = None
    initial_tp: Decimal | None = None
    commission: Decimal = Decimal("0.0000")
    swap: Decimal = Decimal("0.0000")
    gross_pnl: Decimal
    net_pnl: Decimal
    mfe_pips: Decimal | None = None
    mae_pips: Decimal | None = None
    mfe_price_distance: Decimal | None = None
    mae_price_distance: Decimal | None = None
    atr_entry: Decimal | None = None
    data_source: Literal["LIVE_EA", "MT_HISTORY_ENRICHED", "MT_HISTORY_BASIC"] | None = None
    mfe_precision: Literal["TICK_EXACT", "BAR_OHLC", "NONE"] | None = None
    entry_tf: str | None = Field(default=None, max_length=10)
    pre_entry_bars: list[CandleBarIn] = Field(default_factory=list, max_length=60)
    in_trade_bars: list[CandleBarIn] = Field(default_factory=list, max_length=150)
    post_exit_bars: list[CandleBarIn] = Field(default_factory=list, max_length=30)

    @field_validator("initial_sl", "initial_tp", mode="after")
    @classmethod
    def _normalize_sl_tp(cls, v: Decimal | None) -> Decimal | None:
        return _zero_to_none(v)


class EaHistoryImportRequest(BaseModel):
    trades: list[EaHistoryTradeIn] = Field(..., min_length=1, max_length=100)


class EaCommandAckRequest(BaseModel):
    status: Literal["ACKED", "EXPIRED"] = "ACKED"
    result: dict[str, Any] | None = None


class EaPostExitBarsRequest(BaseModel):
    broker_ticket: int
    window_type: str = Field(..., min_length=1, max_length=24)
    command_id: UUID | None = None
    bars: list[CandleBarIn] = Field(default_factory=list, max_length=200)

    @field_validator("window_type", mode="after")
    @classmethod
    def _normalize_window_type(cls, v: str) -> str:
        return v.strip().upper()[:24]
