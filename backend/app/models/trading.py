from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, JSONBType, TextArrayType, utc_now


class TradingAccount(Base):
    __tablename__ = "trading_accounts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    broker_name: Mapped[str] = mapped_column(String(120), nullable=False, default="MetaTrader")
    server_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    account_number: Mapped[str] = mapped_column(String(64), nullable=False, default="PENDING")
    platform: Mapped[str] = mapped_column(String(10), nullable=False, default="MT5")
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="USD")
    account_type: Mapped[str] = mapped_column(String(24), nullable=False, default="personal")
    ea_api_token_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    ea_api_token_prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    initial_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    current_balance: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    current_equity: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_hard_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    hard_lock_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    hard_lock_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="trading_accounts")
    trades: Mapped[list["Trade"]] = relationship(back_populates="account", cascade="all, delete-orphan")


class Trade(Base):
    __tablename__ = "trades"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("trading_accounts.id", ondelete="CASCADE"), nullable=False
    )
    broker_ticket: Mapped[int] = mapped_column(BigInteger, nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    order_type: Mapped[str] = mapped_column(String(16), nullable=False, default="MARKET")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    entry_tf: Mapped[str | None] = mapped_column(String(10), nullable=True)
    analysis_tf: Mapped[str | None] = mapped_column(String(10), nullable=True)
    analysis_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    open_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    close_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    session: Mapped[str | None] = mapped_column(String(16), nullable=True)
    volume_lots: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False, default=Decimal("0.0100"))
    planned_entry_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    actual_entry_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    exit_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    initial_sl: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    final_sl: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    initial_tp: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    final_tp: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    slippage_points: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    spread_at_entry: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    commission: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=Decimal("0.0000"))
    swap: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False, default=Decimal("0.0000"))
    gross_pnl: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    net_pnl: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    risk_amount_usd: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    risk_percent: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    rr_planned: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    rr_realized: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    rr_max_potential: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    mfe_pips: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    mfe_r: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    mae_pips: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    mae_r: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    entry_efficiency_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    exit_efficiency_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    holding_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    atr_entry: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    atr_exit: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    atr_avg: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    volatility_percentile: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    stop_to_atr_ratio: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    market_regime: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    news_proximity: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    prev_trade_outcome: Mapped[str | None] = mapped_column(String(8), nullable=True)
    discipline_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    xp_awarded: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_imported_history: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    data_source: Mapped[str] = mapped_column(
        String(24), nullable=False, default="LIVE_EA", server_default=text("'LIVE_EA'")
    )
    mfe_precision: Mapped[str] = mapped_column(
        String(24), nullable=False, default="TICK_EXACT", server_default=text("'TICK_EXACT'")
    )
    analytics_weight: Mapped[Decimal] = mapped_column(
        Numeric(5, 4), nullable=False, default=Decimal("1.0000"), server_default=text("1.0000")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    account: Mapped["TradingAccount"] = relationship(back_populates="trades")
    journal_entry: Mapped["TradeJournalEntry | None"] = relationship(
        back_populates="trade", uselist=False, cascade="all, delete-orphan"
    )
    interventions: Mapped[list["TradeIntervention"]] = relationship(
        back_populates="trade", cascade="all, delete-orphan"
    )
    media: Mapped[list["TradeMedia"]] = relationship(back_populates="trade", cascade="all, delete-orphan")
    candles: Mapped[list["TradeCandle"]] = relationship(back_populates="trade", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("account_id", "broker_ticket", name="uq_trades_account_ticket"),
        Index("ix_trades_user_status_open", "user_id", "status", "open_time"),
        Index("ix_trades_user_updated", "user_id", "updated_at"),
        Index("ix_trades_account_symbol", "account_id", "symbol"),
    )


class TradeJournalEntry(Base):
    __tablename__ = "trade_journal_entries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    trade_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    setup_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("playbooks.id", ondelete="SET NULL"), nullable=True
    )
    setup_grade: Mapped[str | None] = mapped_column(String(4), nullable=True)
    htf_bias: Mapped[str | None] = mapped_column(String(16), nullable=True)
    htf_aligned: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    sl_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    tp_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    exit_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    exit_reason_custom: Mapped[str | None] = mapped_column(String(280), nullable=True)
    confidence_pct: Mapped[int | None] = mapped_column(Integer, nullable=True)
    emotion_before: Mapped[list[str] | None] = mapped_column(TextArrayType, nullable=True)
    emotion_during: Mapped[list[str] | None] = mapped_column(TextArrayType, nullable=True)
    emotion_after: Mapped[list[str] | None] = mapped_column(TextArrayType, nullable=True)
    error_category: Mapped[str] = mapped_column(
        String(24), nullable=False, default="NONE", server_default=text("'NONE'")
    )
    error_tags: Mapped[list[str] | None] = mapped_column(TextArrayType, nullable=True)
    notes_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    voice_transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    voice_storage_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    checklist_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    ai_vision_audit: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    completed_via: Mapped[str | None] = mapped_column(String(16), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )

    trade: Mapped["Trade"] = relationship(back_populates="journal_entry")


class TradeIntervention(Base):
    __tablename__ = "trade_interventions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    trade_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    intervention_type: Mapped[str] = mapped_column(String(32), nullable=False)
    old_sl: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    new_sl: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    old_tp: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    new_tp: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    closed_volume: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    price_at_event: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    r_at_event: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    user_justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    ai_alert_sent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))

    trade: Mapped["Trade"] = relationship(back_populates="interventions")

    __table_args__ = (Index("ix_trade_interventions_trade_time", "trade_id", "event_time"),)


class TradeMedia(Base):
    __tablename__ = "trade_media"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    trade_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), nullable=False, index=True
    )
    media_type: Mapped[str] = mapped_column(String(32), nullable=False)
    timeframe: Mapped[str | None] = mapped_column(String(10), nullable=True)
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    public_signed_meta: Mapped[dict[str, Any] | None] = mapped_column(JSONBType, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    trade: Mapped["Trade"] = relationship(back_populates="media")


class TradeCandle(Base):
    __tablename__ = "trade_candles"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    trade_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), nullable=False
    )
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    bar_phase: Mapped[str] = mapped_column(String(24), nullable=False)
    bar_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    open: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    tick_volume: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    trade: Mapped["Trade"] = relationship(back_populates="candles")

    __table_args__ = (
        UniqueConstraint("trade_id", "timeframe", "bar_phase", "bar_time", name="uq_trade_candles_unique_bar"),
        Index("ix_trade_candles_trade_tf_time", "trade_id", "timeframe", "bar_time"),
    )


class PostExitAnalysis(Base):
    __tablename__ = "post_exit_analyses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    trade_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), nullable=False, index=True
    )
    window_type: Mapped[str] = mapped_column(String(24), nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    bars_evaluated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    hit_tp_after_sl: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    max_favorable_after_exit_r: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    left_on_table_r: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    stop_hunt_distance_atr: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    ai_micro_report: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("trade_id", "window_type", name="ix_post_exit_trade_window"),
    )


class PendingNearMiss(Base):
    __tablename__ = "pending_near_misses"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    trade_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("trades.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    requested_entry: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    closest_market_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 8), nullable=True)
    distance_points: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    distance_to_atr_ratio: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    spread_at_closest: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)
    would_have_hit_tp: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    hypothetical_rr: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    tag: Mapped[str | None] = mapped_column(String(32), nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )


class GhostTrade(Base):
    __tablename__ = "ghost_trades"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("trading_accounts.id", ondelete="CASCADE"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    setup_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("playbooks.id", ondelete="SET NULL"), nullable=True
    )
    planned_entry: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    planned_sl: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    planned_tp: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    hesitation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    emotion_tag: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="TRACKING")
    hypothetical_r: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    cost_of_hesitation_usd: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_ghost_trades_user_status", "user_id", "status", "created_at"),
    )
