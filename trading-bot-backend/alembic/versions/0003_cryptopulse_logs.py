"""cryptopulse_logs structured event table

Revision ID: 0003
Revises: 0002
Create Date: 2026-04-21

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("cryptopulse_logs"):
        op.create_table(
            "cryptopulse_logs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("event_type", sa.String(20), nullable=False),
            sa.Column("symbol", sa.String(40), nullable=True),
            sa.Column("dry_run", sa.Boolean(), nullable=True),
            sa.Column("signal_detected", sa.Boolean(), nullable=True),
            sa.Column("reason", sa.String(60), nullable=True),
            sa.Column("close_price", sa.Float(), nullable=True),
            sa.Column("ema20", sa.Float(), nullable=True),
            sa.Column("ema50", sa.Float(), nullable=True),
            sa.Column("rsi14", sa.Float(), nullable=True),
            sa.Column("trade_ok", sa.Boolean(), nullable=True),
            sa.Column("avg_entry", sa.Float(), nullable=True),
            sa.Column("amount", sa.Float(), nullable=True),
            sa.Column("bumped_min_notional", sa.Boolean(), nullable=True),
            sa.Column("message", sa.Text(), nullable=False, server_default=""),
        )

    inspector = sa.inspect(bind)
    existing = {ix["name"] for ix in inspector.get_indexes("cryptopulse_logs")}
    if "ix_cryptopulse_logs_created_at" not in existing:
        op.create_index(
            "ix_cryptopulse_logs_created_at",
            "cryptopulse_logs",
            ["created_at"],
        )
    if "ix_cryptopulse_logs_event_type" not in existing:
        op.create_index(
            "ix_cryptopulse_logs_event_type",
            "cryptopulse_logs",
            ["event_type"],
        )


def downgrade() -> None:
    op.drop_index("ix_cryptopulse_logs_event_type", table_name="cryptopulse_logs", if_exists=True)
    op.drop_index("ix_cryptopulse_logs_created_at", table_name="cryptopulse_logs", if_exists=True)
    op.drop_table("cryptopulse_logs", if_exists=True)
