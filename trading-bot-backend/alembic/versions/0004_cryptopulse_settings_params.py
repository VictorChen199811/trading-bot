"""Add runtime params columns to cryptopulse_settings.

Revision ID: 0004
Revises: 0003
Create Date: 2026-04-21 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "cryptopulse_settings",
        sa.Column("symbol", sa.String(40), nullable=True),
    )
    op.add_column(
        "cryptopulse_settings",
        sa.Column("margin_usdt", sa.Float(), nullable=True),
    )
    op.add_column(
        "cryptopulse_settings",
        sa.Column("leverage", sa.Integer(), nullable=True),
    )
    op.add_column(
        "cryptopulse_settings",
        sa.Column("stop_pct", sa.Float(), nullable=True),
    )
    op.add_column(
        "cryptopulse_settings",
        sa.Column("take_pct", sa.Float(), nullable=True),
    )
    op.add_column(
        "cryptopulse_settings",
        sa.Column("poll_sec", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("cryptopulse_settings", "poll_sec")
    op.drop_column("cryptopulse_settings", "take_pct")
    op.drop_column("cryptopulse_settings", "stop_pct")
    op.drop_column("cryptopulse_settings", "leverage")
    op.drop_column("cryptopulse_settings", "margin_usdt")
    op.drop_column("cryptopulse_settings", "symbol")
