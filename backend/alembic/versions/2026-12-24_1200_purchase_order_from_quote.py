"""Bon de commande issu d'un devis : référence interne et fournisseur facultatif.

Un bon tiré d'un devis peut être réparti entre plusieurs fournisseurs : il n'en
porte alors aucun, le fournisseur étant choisi à chaque PDF.

Revision ID: po_from_quote_20261224
Revises: other_partners_20261224
Create Date: 2026-12-24 12:00:00
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "po_from_quote_20261224"
down_revision = "other_partners_20261224"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("purchase_orders") as batch:
        batch.add_column(sa.Column("origin_quote_id", sa.Integer(), nullable=True))
        batch.alter_column("supplier_id", existing_type=sa.Integer(), nullable=True)
        batch.create_foreign_key(
            "fk_purchase_orders_origin_quote", "quotes",
            ["origin_quote_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_index("ix_purchase_orders_origin_quote_id", ["origin_quote_id"])


def downgrade() -> None:
    orphans = op.get_bind().scalar(
        sa.text("SELECT COUNT(*) FROM purchase_orders WHERE supplier_id IS NULL")
    )
    if orphans:
        raise RuntimeError(
            f"{orphans} bon(s) de commande sans fournisseur : "
            "attribuez-leur un fournisseur avant de revenir en arrière."
        )
    with op.batch_alter_table("purchase_orders") as batch:
        batch.drop_index("ix_purchase_orders_origin_quote_id")
        batch.drop_constraint("fk_purchase_orders_origin_quote", type_="foreignkey")
        batch.alter_column("supplier_id", existing_type=sa.Integer(), nullable=False)
        batch.drop_column("origin_quote_id")
