"""rls_and_stage2_hardening

Revision ID: 0002_rls_and_stage2_hardening
Revises: 0001_initial_schema
Create Date: 2026-12-03 01:42:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op


revision: str = "0002_rls_and_stage2_hardening"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ALL_PUBLIC_TABLES: tuple[str, ...] = (
    "users",
    "auth_tokens",
    "trading_accounts",
    "trades",
    "trade_journal_entries",
    "trade_interventions",
    "trade_media",
    "trade_candles",
    "post_exit_analyses",
    "pending_near_misses",
    "ghost_trades",
    "playbooks",
    "daily_readiness",
    "trader_dna_profiles",
    "risk_and_prop_profiles",
    "gamification_profiles",
    "gamification_quests_badges",
    "ai_interactions_and_debriefs",
    "economic_events",
    "ea_command_queue",
    "notification_preferences",
    "mentor_shares_and_comments",
    "alembic_version",
)


def upgrade() -> None:
    with op.batch_alter_table("economic_events") as batch_op:
        batch_op.create_unique_constraint(
            "uq_economic_events_time_ccy_title",
            ["event_time", "currency", "title"],
        )

    with op.batch_alter_table("post_exit_analyses") as batch_op:
        batch_op.create_unique_constraint(
            "ix_post_exit_trade_window",
            ["trade_id", "window_type"],
        )

    op.create_index(
        "ix_ghost_trades_user_status",
        "ghost_trades",
        ["user_id", "status", "created_at"],
        unique=False,
    )

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table_name in ALL_PUBLIC_TABLES:
            op.execute(f'ALTER TABLE public."{table_name}" ENABLE ROW LEVEL SECURITY')

        op.execute(
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                    REVOKE ALL ON ALL TABLES IN SCHEMA public FROM anon;
                    ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon;
                END IF;
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                    REVOKE ALL ON ALL TABLES IN SCHEMA public FROM authenticated;
                    ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM authenticated;
                END IF;
            END
            $$;
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table_name in ALL_PUBLIC_TABLES:
            op.execute(f'ALTER TABLE public."{table_name}" DISABLE ROW LEVEL SECURITY')

    op.drop_index("ix_ghost_trades_user_status", table_name="ghost_trades")

    with op.batch_alter_table("post_exit_analyses") as batch_op:
        batch_op.drop_constraint("ix_post_exit_trade_window", type_="unique")

    with op.batch_alter_table("economic_events") as batch_op:
        batch_op.drop_constraint("uq_economic_events_time_ccy_title", type_="unique")
