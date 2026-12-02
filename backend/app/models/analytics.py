from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, JSONBType, TextArrayType, utc_now


class Playbook(Base):
    __tablename__ = "playbooks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    style_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    entry_rules: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONBType, nullable=True)
    exit_rules: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONBType, nullable=True)
    invalidation_rules: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONBType, nullable=True)
    checklist_items: Mapped[list[Any] | None] = mapped_column(JSONBType, nullable=True)
    preferred_sessions: Mapped[list[str] | None] = mapped_column(TextArrayType, nullable=True)
    preferred_symbols: Mapped[list[str] | None] = mapped_column(TextArrayType, nullable=True)
    allowed_htf_tfs: Mapped[list[str] | None] = mapped_column(TextArrayType, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now, server_default=func.now()
    )


class DailyReadiness(Base):
    __tablename__ = "daily_readiness"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    sleep_score: Mapped[int] = mapped_column(Integer, nullable=False)
    stress_score: Mapped[int] = mapped_column(Integer, nullable=False)
    focus_score: Mapped[int] = mapped_column(Integer, nullable=False)
    readiness_index: Mapped[int] = mapped_column(Integer, nullable=False)
    daily_focus_rule: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    checked_in_via: Mapped[str | None] = mapped_column(String(24), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, server_default=func.now()
    )

    __table_args__ = (UniqueConstraint("user_id", "trade_date", name="uq_daily_readiness_user_date"),)


class EconomicEvent(Base):
    __tablename__ = "economic_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    impact: Mapped[str] = mapped_column(String(12), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    forecast: Mapped[str | None] = mapped_column(String(64), nullable=True)
    previous: Mapped[str | None] = mapped_column(String(64), nullable=True)
    actual: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="forexfactory")

    __table_args__ = (
        Index("ix_economic_events_time_ccy_impact", "event_time", "currency", "impact"),
        UniqueConstraint("event_time", "currency", "title", name="uq_economic_events_time_ccy_title"),
    )
