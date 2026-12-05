"""Disponibilité produit × établissement — table `product_agencies`

Revision ID: product_agencies_20261205
Revises: admin_console_20261205
Create Date: 2026-12-05 12:00:00.000000

Phase 6 du backoffice d'administration
(``docs/admin-backoffice/PLAN-IMPLEMENTATION-BACKOFFICE-ADMIN.md``) : un produit
est vendable **partout par défaut**. Cette table ne stocke que les **exceptions**
(Q-07) — les couples (établissement, produit) explicitement désactivés — donc
aucun remplissage n'est nécessaire sur une base existante.

Le filtre de vente est un ``NOT EXISTS`` sur cette table, appliqué par les
services de catalogue et de ventes (``is_active = false`` pour l'établissement
courant). Il ne passe **pas** par le listener ORM : ajouter une jointure à
*toutes* les requêtes pour un cas minoritaire coûterait plus qu'il ne rapporte.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "product_agencies_20261205"
down_revision: Union[str, None] = "admin_console_20261205"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspector():  # noqa: ANN202
    return sa.inspect(op.get_bind())


def _has_table(table: str) -> bool:
    return _inspector().has_table(table)


def _has_index(table: str, name: str) -> bool:
    return any(idx["name"] == name for idx in _inspector().get_indexes(table))


def upgrade() -> None:
    if _has_table("product_agencies"):
        return

    op.create_table(
        "product_agencies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("agency_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "agency_id", "product_id", name="uq_product_agencies_agency_product"
        ),
    )

    for name, columns in (
        ("ix_product_agencies_company_id", ["company_id"]),
        ("ix_product_agencies_agency_id", ["agency_id"]),
        ("ix_product_agencies_product_id", ["product_id"]),
        ("ix_product_agencies_company_agency", ["company_id", "agency_id"]),
        ("ix_product_agencies_agency_active", ["agency_id", "is_active"]),
    ):
        if not _has_index("product_agencies", name):
            op.create_index(name, "product_agencies", columns, unique=False)


def downgrade() -> None:
    if _has_table("product_agencies"):
        op.drop_table("product_agencies")
