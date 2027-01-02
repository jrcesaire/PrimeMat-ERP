"""Postes relais : identifiants déjà donnés, pour ne jamais les redonner.

Revision ID: relay_counters_20270102
Revises: relay_sales_20270102
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "relay_counters_20270102"
down_revision = "relay_sales_20270102"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "relay_counters",
        sa.Column("table_name", sa.String(60), primary_key=True),
        sa.Column("reserved", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("relay_counters")
