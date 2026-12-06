from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class TradingAccountCreate(BaseModel):
    broker_name: str = Field(..., min_length=1, max_length=120)
    server_name: str | None = Field(default=None, max_length=120)
    account_number: str = Field(..., min_length=1, max_length=64)
    platform: Literal["MT4", "MT5"] = "MT5"
    currency: str = Field(default="USD", min_length=3, max_length=10)
    account_type: Literal["personal", "prop_challenge", "prop_funded", "demo"] = "personal"
    initial_balance: Decimal = Field(default=Decimal("0.00"), ge=0)


class TradingAccountOut(BaseModel):
    id: UUID
    broker_name: str
    server_name: str | None
    account_number: str
    platform: str
    currency: str
    account_type: str
    ea_api_token_prefix: str
    initial_balance: Decimal
    current_balance: Decimal
    current_equity: Decimal
    last_heartbeat_at: datetime | None
    is_ea_connected: bool = False
    is_hard_locked: bool
    hard_lock_until: datetime | None
    hard_lock_reason: str | None
    created_at: datetime


class RotateTokenResponse(BaseModel):
    account_id: UUID
    ea_api_token: str
    ea_api_token_prefix: str
