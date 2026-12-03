"""enterprise_admin_onboarding_history

Revision ID: 0003_enterprise_admin_history
Revises: 0002_rls_and_stage2_hardening
Create Date: 2026-12-03 21:30:00.000000

"""
from __future__ import annotations

import json
import uuid
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_enterprise_admin_history"
down_revision: Union[str, Sequence[str], None] = "0002_rls_and_stage2_hardening"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_PUBLIC_TABLES: tuple[str, ...] = (
    "subscription_plans",
    "user_subscriptions",
    "admin_broadcasts",
    "user_notifications",
    "admin_audit_logs",
)

DEFAULT_PLANS: tuple[dict, ...] = (
    {
        "code": "FREE",
        "name_fa": "رایگان پایه",
        "name_en": "Free Starter",
        "description_fa": "ثبت خودکار معاملات متاتریدر، ژورنال پایه و آمار عملکرد اولیه",
        "description_en": "Automated MT4/MT5 trade sync, quick journal, and core performance dashboard.",
        "price_usd": "0.00",
        "price_irr": 0,
        "billing_cycle": "MONTHLY",
        "max_trading_accounts": 1,
        "monthly_ai_requests": 15,
        "features_json": {
            "voice_journal": True,
            "vision_audit": False,
            "edge_chat": True,
            "prop_guard_hard_lock": False,
            "mentor_portal": False,
            "what_if_simulator": True,
        },
        "sort_order": 1,
    },
    {
        "code": "PRO",
        "name_fa": "حرفه‌ای",
        "name_en": "Pro Trader",
        "description_fa": "دستیار هوشمند کامل، ممیزی تصویر، محافظ سرمایه پراپ و پورتال مربی",
        "description_en": "Full AI assistant, vision audit, Prop Guard hard lock, and Mentor Portal.",
        "price_usd": "29.00",
        "price_irr": 1850000,
        "billing_cycle": "MONTHLY",
        "max_trading_accounts": 5,
        "monthly_ai_requests": 300,
        "features_json": {
            "voice_journal": True,
            "vision_audit": True,
            "edge_chat": True,
            "prop_guard_hard_lock": True,
            "mentor_portal": True,
            "what_if_simulator": True,
        },
        "sort_order": 2,
    },
    {
        "code": "INSTITUTIONAL",
        "name_fa": "نهادی و تیمی",
        "name_en": "Institutional",
        "description_fa": "حساب‌های نامحدود، تحلیل کوانت کامل، اولویت دستیار هوشمند و پشتیبانی اختصاصی",
        "description_en": "Unlimited accounts, full quant suite, high-capacity AI assistant, and priority support.",
        "price_usd": "79.00",
        "price_irr": 4950000,
        "billing_cycle": "MONTHLY",
        "max_trading_accounts": 25,
        "monthly_ai_requests": 2000,
        "features_json": {
            "voice_journal": True,
            "vision_audit": True,
            "edge_chat": True,
            "prop_guard_hard_lock": True,
            "mentor_portal": True,
            "what_if_simulator": True,
        },
        "sort_order": 3,
    },
)


def _json_type() -> sa.JSON:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        from sqlalchemy.dialects import postgresql

        return postgresql.JSONB(astext_type=sa.Text())
    return sa.JSON()


def upgrade() -> None:
    # 1. Extend users table
    op.add_column(
        "users",
        sa.Column("onboarding_completed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("tour_completed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column(
        "users",
        sa.Column("history_import_consent", sa.String(length=16), server_default=sa.text("'PENDING'"), nullable=False),
    )
    op.add_column("users", sa.Column("blocked_reason", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=True))

    # 2. Extend trades table
    op.add_column(
        "trades",
        sa.Column("data_source", sa.String(length=24), server_default=sa.text("'LIVE_EA'"), nullable=False),
    )
    op.add_column(
        "trades",
        sa.Column("mfe_precision", sa.String(length=24), server_default=sa.text("'TICK_EXACT'"), nullable=False),
    )
    op.add_column(
        "trades",
        sa.Column("analytics_weight", sa.Numeric(precision=5, scale=4), server_default=sa.text("1.0000"), nullable=False),
    )

    # 3. Create 5 new enterprise tables
    json_col = _json_type()

    op.create_table(
        "subscription_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name_fa", sa.String(length=120), nullable=False),
        sa.Column("name_en", sa.String(length=120), nullable=False),
        sa.Column("description_fa", sa.Text(), nullable=True),
        sa.Column("description_en", sa.Text(), nullable=True),
        sa.Column("price_usd", sa.Numeric(precision=10, scale=2), server_default=sa.text("0.00"), nullable=False),
        sa.Column("price_irr", sa.BigInteger(), nullable=True),
        sa.Column("billing_cycle", sa.String(length=24), server_default=sa.text("'MONTHLY'"), nullable=False),
        sa.Column("max_trading_accounts", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("monthly_ai_requests", sa.Integer(), server_default=sa.text("30"), nullable=False),
        sa.Column("features_json", json_col, nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subscription_plans")),
        sa.UniqueConstraint("code", name=op.f("uq_subscription_plans_code")),
    )
    op.create_index(op.f("ix_subscription_plans_code"), "subscription_plans", ["code"], unique=True)

    op.create_table(
        "user_subscriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default=sa.text("'ACTIVE'"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ai_requests_used_this_month", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("quota_reset_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("assigned_by_admin_id", sa.Uuid(), nullable=True),
        sa.Column("admin_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["assigned_by_admin_id"], ["users.id"], name=op.f("fk_user_subscriptions_assigned_by_admin_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["plan_id"], ["subscription_plans.id"], name=op.f("fk_user_subscriptions_plan_id_subscription_plans")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_user_subscriptions_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_subscriptions")),
    )
    op.create_index(op.f("ix_user_subscriptions_plan_id"), "user_subscriptions", ["plan_id"], unique=False)
    op.create_index(op.f("ix_user_subscriptions_user_id"), "user_subscriptions", ["user_id"], unique=False)

    op.create_table(
        "admin_broadcasts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("admin_user_id", sa.Uuid(), nullable=True),
        sa.Column("audience_type", sa.String(length=24), nullable=False),
        sa.Column("target_user_id", sa.Uuid(), nullable=True),
        sa.Column("target_plan_code", sa.String(length=64), nullable=True),
        sa.Column("media_type", sa.String(length=24), server_default=sa.text("'TEXT'"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("media_storage_path", sa.Text(), nullable=True),
        sa.Column("media_filename", sa.String(length=255), nullable=True),
        sa.Column("media_mime_type", sa.String(length=128), nullable=True),
        sa.Column("channels", json_col, nullable=False),
        sa.Column("total_recipients", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("telegram_sent_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("telegram_failed_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["admin_user_id"], ["users.id"], name=op.f("fk_admin_broadcasts_admin_user_id_users"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["target_user_id"], ["users.id"], name=op.f("fk_admin_broadcasts_target_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_broadcasts")),
    )
    op.create_index(op.f("ix_admin_broadcasts_admin_user_id"), "admin_broadcasts", ["admin_user_id"], unique=False)

    op.create_table(
        "user_notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("broadcast_id", sa.Uuid(), nullable=True),
        sa.Column("category", sa.String(length=32), server_default=sa.text("'SYSTEM'"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("media_type", sa.String(length=24), server_default=sa.text("'TEXT'"), nullable=False),
        sa.Column("media_storage_path", sa.Text(), nullable=True),
        sa.Column("media_filename", sa.String(length=255), nullable=True),
        sa.Column("is_read", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["broadcast_id"], ["admin_broadcasts.id"], name=op.f("fk_user_notifications_broadcast_id_admin_broadcasts"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_user_notifications_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_notifications")),
    )
    op.create_index("ix_user_notifications_user_read_created", "user_notifications", ["user_id", "is_read", "created_at"], unique=False)

    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("admin_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=False),
        sa.Column("details_json", json_col, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["admin_user_id"], ["users.id"], name=op.f("fk_admin_audit_logs_admin_user_id_users"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_audit_logs")),
    )
    op.create_index(op.f("ix_admin_audit_logs_admin_user_id"), "admin_audit_logs", ["admin_user_id"], unique=False)

    # 4. Seed default plans idempotently
    bind = op.get_bind()
    for p in DEFAULT_PLANS:
        if bind.dialect.name == "postgresql":
            bind.execute(
                sa.text(
                    """
                    INSERT INTO subscription_plans
                    (id, code, name_fa, name_en, description_fa, description_en, price_usd, price_irr, billing_cycle, max_trading_accounts, monthly_ai_requests, features_json, sort_order, is_active, created_at, updated_at)
                    VALUES
                    (:id, :code, :name_fa, :name_en, :description_fa, :description_en, :price_usd, :price_irr, :billing_cycle, :max_trading_accounts, :monthly_ai_requests, CAST(:features_json AS JSONB), :sort_order, true, now(), now())
                    ON CONFLICT (code) DO NOTHING
                    """
                ),
                {
                    "id": str(uuid.uuid4()),
                    "code": p["code"],
                    "name_fa": p["name_fa"],
                    "name_en": p["name_en"],
                    "description_fa": p["description_fa"],
                    "description_en": p["description_en"],
                    "price_usd": p["price_usd"],
                    "price_irr": p["price_irr"],
                    "billing_cycle": p["billing_cycle"],
                    "max_trading_accounts": p["max_trading_accounts"],
                    "monthly_ai_requests": p["monthly_ai_requests"],
                    "features_json": json.dumps(p["features_json"]),
                    "sort_order": p["sort_order"],
                },
            )

    # 5. Mandatory Supabase PostgreSQL RLS & privilege revocation on all 5 new tables
    if bind.dialect.name == "postgresql":
        for tbl in NEW_PUBLIC_TABLES:
            op.execute(f'ALTER TABLE public."{tbl}" ENABLE ROW LEVEL SECURITY')
            op.execute(
                f"""
                DO $$
                BEGIN
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                        REVOKE ALL ON TABLE public."{tbl}" FROM anon;
                    END IF;
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                        REVOKE ALL ON TABLE public."{tbl}" FROM authenticated;
                    END IF;
                END
                $$;
                """
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for tbl in NEW_PUBLIC_TABLES:
            op.execute(f'ALTER TABLE public."{tbl}" DISABLE ROW LEVEL SECURITY')

    op.drop_index(op.f("ix_admin_audit_logs_admin_user_id"), table_name="admin_audit_logs")
    op.drop_table("admin_audit_logs")
    op.drop_index("ix_user_notifications_user_read_created", table_name="user_notifications")
    op.drop_table("user_notifications")
    op.drop_index(op.f("ix_admin_broadcasts_admin_user_id"), table_name="admin_broadcasts")
    op.drop_table("admin_broadcasts")
    op.drop_index(op.f("ix_user_subscriptions_user_id"), table_name="user_subscriptions")
    op.drop_index(op.f("ix_user_subscriptions_plan_id"), table_name="user_subscriptions")
    op.drop_table("user_subscriptions")
    op.drop_index(op.f("ix_subscription_plans_code"), table_name="subscription_plans")
    op.drop_table("subscription_plans")

    op.drop_column("trades", "analytics_weight")
    op.drop_column("trades", "mfe_precision")
    op.drop_column("trades", "data_source")

    op.drop_column("users", "last_active_at")
    op.drop_column("users", "blocked_reason")
    op.drop_column("users", "history_import_consent")
    op.drop_column("users", "tour_completed")
    op.drop_column("users", "onboarding_completed")
