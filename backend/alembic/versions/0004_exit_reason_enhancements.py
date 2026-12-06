from __future__ import annotations

"""Add structured exit reasons without changing journal notes or RLS policies."""

from alembic import op
import sqlalchemy as sa

revision = "0004_exit_reason_enhancements"
down_revision = "0003_enterprise_admin_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trade_journal_entries", sa.Column("exit_reason", sa.String(32), nullable=True))
    op.add_column("trade_journal_entries", sa.Column("exit_reason_custom", sa.String(280), nullable=True))


def downgrade() -> None:
    op.drop_column("trade_journal_entries", "exit_reason_custom")
    op.drop_column("trade_journal_entries", "exit_reason")
