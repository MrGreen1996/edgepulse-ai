import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONBType, utc_now


class TraderDnaProfile(Base):
    __tablename__ = "trader_dna_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    calibration_stage: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tracked_trades: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    calibration_progress_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("0.00")
    )
    onboarding_quiz_answers: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    declared_profile: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    observed_profile: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    archetype_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reality_gap_report: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    tone_preference: Mapped[str] = mapped_column(String(32), nullable=False, default="balanced")
    last_recalibrated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RiskAndPropProfile(Base):
    __tablename__ = "risk_and_prop_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("trading_accounts.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    daily_loss_limit_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("5.00"))
    daily_profit_target_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    weekly_loss_limit_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    monthly_loss_limit_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    max_total_dd_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("10.00"))
    max_risk_per_trade_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=Decimal("1.00"))
    prop_firm_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    dd_calculation_basis: Mapped[str] = mapped_column(String(24), nullable=False, default="higher_of_both")
    reset_timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    phase_target_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    consistency_rule_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    news_restriction_mins: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    enforcement_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="SOFT_ALERT")
    cooldown_minutes_default: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    allowed_trading_hours: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)


class GamificationProfile(Base):
    __tablename__ = "gamification_profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    total_xp: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    level_rank: Mapped[str] = mapped_column(String(24), nullable=False, default="Rookie")
    current_discipline_streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    longest_discipline_streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    current_journal_streak: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tilt_meter_score: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_hp_remaining_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, default=Decimal("100.00")
    )
    league_tier: Mapped[str] = mapped_column(String(32), nullable=False, default="Bronze")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )


class GamificationQuestBadge(Base):
    __tablename__ = "gamification_quests_badges"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_type: Mapped[str] = mapped_column(String(16), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    criteria_json: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    progress_current: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_target: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    xp_reward: Mapped[int] = mapped_column(Integer, nullable=False, default=50)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    earned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AiInteractionAndDebrief(Base):
    __tablename__ = "ai_interactions_and_debriefs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trade_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("trades.id", ondelete="SET NULL"), nullable=True
    )
    interaction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    prompt_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    structured_response: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tokens_used: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
