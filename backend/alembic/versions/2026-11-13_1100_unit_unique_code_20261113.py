"""Unicité du code d'unité de mesure par entreprise

Revision ID: unit_unique_code_20261113
Revises: product_images_20261113
Create Date: 2026-11-13 11:00:00.000000

Deux serveurs démarrés simultanément pouvaient semer deux fois les unités par
défaut (course entre processus) : le sélecteur « Unité » du formulaire produit
affichait alors « Sac (SAC) » plusieurs fois.

Cette migration :

1. normalise les codes en majuscules sans espaces ;
2. fusionne les doublons en **repointant** les produits et conversions vers
   l'unité conservée (la plus ancienne), puis supprime les doublons ;
3. crée un index unique ``(company_id, code)`` qui empêche la récidive.

La descente ne peut pas recréer les doublons supprimés : elle retire seulement
la contrainte.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "unit_unique_code_20261113"
down_revision: Union[str, None] = "product_images_20261113"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX_NAME = "uq_product_unit_company_code"
REFERENCE_COLUMNS = (
    ("products", "sale_unit_id"),
    ("products", "purchase_unit_id"),
    ("unit_conversions", "from_unit_id"),
    ("unit_conversions", "to_unit_id"),
)


def _index_exists(inspector: sa.Inspector, table: str, name: str) -> bool:
    indexes = {index["name"] for index in inspector.get_indexes(table)}
    indexes |= {
        constraint["name"] for constraint in inspector.get_unique_constraints(table)
    }
    return name in indexes


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("product_units"):
        return

    bind = op.get_bind()
    bind.execute(sa.text("UPDATE product_units SET code = UPPER(TRIM(code))"))

    rows = bind.execute(
        sa.text("SELECT id, company_id, code FROM product_units ORDER BY id")
    ).fetchall()
    kept: dict[tuple[int, str], int] = {}
    for unit_id, company_id, code in rows:
        key = (company_id, code)
        if key not in kept:
            kept[key] = unit_id
            continue
        target = kept[key]
        for table, column in REFERENCE_COLUMNS:
            if inspector.has_table(table):
                bind.execute(
                    sa.text(
                        f"UPDATE {table} SET {column} = :target "
                        f"WHERE {column} = :duplicate"
                    ),
                    {"target": target, "duplicate": unit_id},
                )
        bind.execute(
            sa.text("DELETE FROM product_units WHERE id = :duplicate"),
            {"duplicate": unit_id},
        )

    inspector = sa.inspect(op.get_bind())
    if not _index_exists(inspector, "product_units", INDEX_NAME):
        op.create_index(INDEX_NAME, "product_units", ["company_id", "code"], unique=True)


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("product_units") and _index_exists(
        inspector, "product_units", INDEX_NAME
    ):
        op.drop_index(INDEX_NAME, table_name="product_units")
