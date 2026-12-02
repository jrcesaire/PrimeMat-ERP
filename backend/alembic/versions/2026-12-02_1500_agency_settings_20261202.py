"""Multi-établissement : paramètres hiérarchiques (D-07)

Revision ID: agency_settings_20261202
Revises: agency_sequences_20261202
Create Date: 2026-12-02 15:00:00.000000

Les paramètres deviennent résolubles à trois niveaux, du plus général au plus
spécifique — **global** (``company_id`` et ``agency_id`` nuls), **entreprise**
(``company_id`` renseigné) puis **établissement** (``agency_id`` renseigné). La
valeur la plus spécifique disponible l'emporte (``SettingService.get``).

Les lignes existantes gardent leur portée : ``agency_id`` reste nul, donc
aucune valeur n'est déplacée ni dupliquée.

L'unicité passe de ``(company_id, key)`` à ``(company_id, agency_id, key)``,
sans quoi une surcharge d'établissement entrerait en conflit avec la valeur de
l'entreprise. SQLite ne sait pas modifier une contrainte en place : la table est
recréée par ``batch_alter_table``.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "agency_settings_20261202"
down_revision: Union[str, None] = "agency_sequences_20261202"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "settings"
INDEX = "ix_settings_agency_id"
OLD_UNIQUE = "uq_settings_company_key"
NEW_UNIQUE = "uq_settings_scope_key"


def _inspector():  # noqa: ANN202
    return sa.inspect(op.get_bind())


def _has_table(table: str) -> bool:
    return _inspector().has_table(table)


def _has_column(table: str, column: str) -> bool:
    if not _has_table(table):
        return False
    return any(col["name"] == column for col in _inspector().get_columns(table))


def _has_index(table: str, index: str) -> bool:
    if not _has_table(table):
        return False
    return any(idx["name"] == index for idx in _inspector().get_indexes(table))


def _unique_names(table: str) -> set[str]:
    if not _has_table(table):
        return set()
    return {uc["name"] for uc in _inspector().get_unique_constraints(table)}


def upgrade() -> None:
    if not _has_table(TABLE):
        return

    if not _has_column(TABLE, "agency_id"):
        if op.get_bind().dialect.name == "sqlite":
            column = sa.Column("agency_id", sa.Integer(), nullable=True)
        else:
            column = sa.Column(
                "agency_id",
                sa.Integer(),
                sa.ForeignKey("agencies.id", ondelete="SET NULL"),
                nullable=True,
            )
        op.add_column(TABLE, column)
    if not _has_index(TABLE, INDEX):
        op.create_index(INDEX, TABLE, ["agency_id"])

    names = _unique_names(TABLE)
    if NEW_UNIQUE in names:
        return

    columns = ["company_id", "agency_id", "key"]
    if op.get_bind().dialect.name == "sqlite":
        # Recréation de la table : SQLite n'accepte pas DROP CONSTRAINT.
        with op.batch_alter_table(TABLE) as batch:
            if OLD_UNIQUE in names:
                batch.drop_constraint(OLD_UNIQUE, type_="unique")
            batch.create_unique_constraint(NEW_UNIQUE, columns)
    else:
        if OLD_UNIQUE in names:
            op.drop_constraint(OLD_UNIQUE, TABLE, type_="unique")
        op.create_unique_constraint(NEW_UNIQUE, TABLE, columns)


def downgrade() -> None:
    if not _has_table(TABLE):
        return
    names = _unique_names(TABLE)
    columns = ["company_id", "key"]
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table(TABLE) as batch:
            if NEW_UNIQUE in names:
                batch.drop_constraint(NEW_UNIQUE, type_="unique")
            batch.create_unique_constraint(OLD_UNIQUE, columns)
    else:
        if NEW_UNIQUE in names:
            op.drop_constraint(NEW_UNIQUE, TABLE, type_="unique")
        op.create_unique_constraint(OLD_UNIQUE, TABLE, columns)
    if _has_index(TABLE, INDEX):
        op.drop_index(INDEX, table_name=TABLE)
    if _has_column(TABLE, "agency_id"):
        op.drop_column(TABLE, "agency_id")
