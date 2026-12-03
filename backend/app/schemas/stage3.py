from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class OnboardingQuizRequest(BaseModel):
    trading_style: Literal["SCALPING", "DAY_TRADING", "SWING"] = "DAY_TRADING"
    timeframes: list[str] = Field(default_factory=lambda: ["M15", "H1"])
    markets: list[str] = Field(default_factory=lambda: ["EURUSD", "XAUUSD"])
    declared_max_risk_pct: float = Field(default=1.0, ge=0.1, le=10.0)
    preferred_sessions: list[str] = Field(default_factory=lambda: ["LONDON", "NY"])
    account_type: Literal["personal", "prop_challenge", "prop_funded", "demo"] = "personal"
    tone_preference: Literal["strict", "balanced", "supportive"] = "balanced"
    q1: int = Field(default=4, ge=1, le=5)
    q2: int = Field(default=4, ge=1, le=5)
    q3: int = Field(default=4, ge=1, le=5)
    q4: int = Field(default=4, ge=1, le=5)
    q5: int = Field(default=4, ge=1, le=5)
    q6: int = Field(default=4, ge=1, le=5)
    q7: int = Field(default=4, ge=1, le=5)
    q8: int = Field(default=4, ge=1, le=5)
    complete_onboarding: bool = False


class HistoryConsentRequest(BaseModel):
    consent: Literal["ACCEPTED", "DECLINED"]
    account_id: UUID | None = None


class DailyReadinessRequest(BaseModel):
    sleep_score: int = Field(..., ge=1, le=10)
    stress_score: int = Field(..., ge=1, le=10)
    focus_score: int = Field(..., ge=1, le=10)
    notes: str | None = Field(default=None, max_length=1000)
    checked_in_via: Literal["WEB", "TELEGRAM", "MINIAPP", "ANDROID"] = "WEB"


class FlightCheckRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=32)
    direction: Literal["BUY", "SELL"]
    setup_id: UUID | None = None
    entry_price: float | None = Field(default=None, gt=0)
    sl_price: float | None = Field(default=None, gt=0)
    tp_price: float | None = Field(default=None, gt=0)
    risk_pct: float | None = Field(default=None, gt=0, le=50)
    idea_text: str | None = Field(default=None, max_length=2000)


class DebriefRequest(BaseModel):
    period_days: int = Field(default=7, ge=1, le=30)


class EdgeChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)


class RiskPropProfilePutRequest(BaseModel):
    daily_loss_limit_pct: float = Field(default=5.0, gt=0, le=50)
    daily_profit_target_pct: float | None = Field(default=None, gt=0, le=100)
    weekly_loss_limit_pct: float | None = Field(default=None, gt=0, le=100)
    monthly_loss_limit_pct: float | None = Field(default=None, gt=0, le=100)
    max_total_dd_pct: float = Field(default=10.0, gt=0, le=100)
    max_risk_per_trade_pct: float = Field(default=1.0, gt=0, le=20)
    prop_firm_name: str | None = Field(default=None, max_length=100)
    dd_calculation_basis: Literal["balance", "equity", "higher_of_both", "trailing_eod"] = "higher_of_both"
    reset_timezone: str = Field(default="UTC", max_length=64)
    phase_target_pct: float | None = Field(default=None, gt=0, le=100)
    consistency_rule_pct: float | None = Field(default=None, gt=0, le=100)
    news_restriction_mins: int = Field(default=2, ge=0, le=120)
    enforcement_mode: Literal["SOFT_ALERT", "HARD_LOCK"] = "SOFT_ALERT"
    cooldown_minutes_default: int = Field(default=30, ge=5, le=1440)
    allowed_trading_hours: dict[str, Any] | None = None


class CooldownLockRequest(BaseModel):
    duration_minutes: int = Field(default=30, ge=5, le=1440)
    reason: str = Field(default="MANUAL_COOLDOWN", max_length=200)


class MentorShareCreateRequest(BaseModel):
    scope: Literal["FULL_JOURNAL", "PLAYBOOK_ONLY", "VERIFIED_CARD"] = "FULL_JOURNAL"
    hide_balance: bool = True
    expires_days: int | None = Field(default=30, ge=1, le=365)


class MentorPublicCommentRequest(BaseModel):
    mentor_name: str = Field(..., min_length=1, max_length=120)
    trade_id: UUID
    comment_text: str = Field(..., min_length=1, max_length=2000)


class TelegramEdgeChatRequest(BaseModel):
    telegram_id: int
    question: str = Field(..., min_length=2, max_length=2000)


class TelegramCheckInRequest(BaseModel):
    telegram_id: int
    sleep_score: int = Field(..., ge=1, le=10)
    stress_score: int = Field(..., ge=1, le=10)
    focus_score: int = Field(..., ge=1, le=10)
    notes: str | None = Field(default=None, max_length=1000)


class TelegramLockRequest(BaseModel):
    telegram_id: int
    action: Literal["LOCK", "UNLOCK"] = "LOCK"
    duration_minutes: int = Field(default=30, ge=5, le=1440)
    reason: str = Field(default="TELEGRAM_COMMAND", max_length=200)
