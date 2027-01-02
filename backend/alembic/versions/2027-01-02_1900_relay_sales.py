"""Postes relais : reste dû des clients dans les autres succursales.

Revision ID: relay_sales_20270102
Revises: relays_20270102
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "relay_sales_20270102"
down_revision = "relays_20270102"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "relay_balances",
        sa.Column("partner_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("relay_balances")
