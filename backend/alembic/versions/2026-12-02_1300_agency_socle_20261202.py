"""Multi-établissement : socle surchargeable (tiers, catalogue)

Revision ID: agency_socle_20261202
Revises: agency_ops_20261202
Create Date: 2026-12-02 13:00:00.000000

Phase 3 (**D-06 — copy-on-write**) : les données du socle restent partagées par
tous les établissements (``agency_id IS NULL``) mais deviennent **surchargeables
localement**.

- ``agency_id``      : établissement propriétaire d'une surcharge ;
- ``override_of_id`` : ligne socle d'origine (``NULL`` pour la version groupe).

**Aucun backfill** : les lignes existantes restent ``agency_id = NULL``. Les
rattacher au siège les rendrait invisibles aux autres établissements, ce qui
contredirait l'héritage (R-06).

Tables concernées : ``partners`` (tiers) et ``products`` (catalogue).
Les tables filles (contacts, adresses, propriétés, variantes…) restent au socle
dans cette itération.

Migration idempotente.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "agency_socle_20261202"
down_revision: Union[str, None] = "agency_ops_20261202"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: Tables du socle rendues surchargeables.
SOCLE_TABLES: tuple[str, ...] = ("partners", "products")


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return False
    return any(col["name"] == column for col in inspector.get_columns(table))


def _has_index(table: str, index: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return False
    return any(idx["name"] == index for idx in inspector.get_indexes(table))


def upgrade() -> None:
    sqlite = op.get_bind().dialect.name == "sqlite"
    for table in SOCLE_TABLES:
        if not _has_table(table):
            continue

        # 1. Axe d'isolation (NULL = version groupe partagée).
        if not _has_column(table, "agency_id"):
            column = sa.Column("agency_id", sa.Integer(), nullable=True)
            if not sqlite:
                column = sa.Column(
                    "agency_id",
                    sa.Integer(),
                    sa.ForeignKey("agencies.id", ondelete="SET NULL"),
                    nullable=True,
                )
            op.add_column(table, column)
        if not _has_index(table, f"ix_{table}_agency_id"):
            op.create_index(f"ix_{table}_agency_id", table, ["agency_id"])

        # 2. Lien vers la ligne socle surchargée.
        if not _has_column(table, "override_of_id"):
            column = sa.Column(
                "override_of_id", sa.Integer(), nullable=True
            )
            if not sqlite:
                column = sa.Column(
                    "override_of_id",
                    sa.Integer(),
                    sa.ForeignKey(f"{table}.id", ondelete="CASCADE"),
                    nullable=True,
                )
            op.add_column(table, column)
        if not _has_index(table, f"ix_{table}_override_of_id"):
            op.create_index(
                f"ix_{table}_override_of_id", table, ["override_of_id"]
            )


def downgrade() -> None:
    for table in SOCLE_TABLES:
        if not _has_table(table):
            continue
        for column in ("override_of_id", "agency_id"):
            index_name = f"ix_{table}_{column}"
            if _has_index(table, index_name):
                op.drop_index(index_name, table_name=table)
            if _has_column(table, column):
                op.drop_column(table, column)
