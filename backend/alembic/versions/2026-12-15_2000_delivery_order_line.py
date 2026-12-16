"""Traçabilité ligne de commande sur les lignes de BL.

Revision ID: delivery_order_line_20261215
Revises: payroll_decl_lines_20261215
Create Date: 2026-12-15 20:00:00
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "delivery_order_line_20261215"
down_revision = "payroll_decl_lines_20261215"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("delivery_lines") as batch:
        batch.add_column(sa.Column("order_line_id", sa.Integer(), nullable=True))
        batch.create_index(
            "ix_delivery_lines_order_line_id", ["order_line_id"], unique=False
        )
        batch.create_foreign_key(
            "fk_delivery_lines_order_line_id",
            "sales_order_lines",
            ["order_line_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("delivery_lines") as batch:
        batch.drop_constraint("fk_delivery_lines_order_line_id", type_="foreignkey")
        batch.drop_index("ix_delivery_lines_order_line_id")
        batch.drop_column("order_line_id")
