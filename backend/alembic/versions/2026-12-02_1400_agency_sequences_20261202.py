"""Multi-établissement : séquences de numérotation par établissement (D-03)

Revision ID: agency_sequences_20261202
Revises: agency_socle_20261202
Create Date: 2026-12-02 14:00:00.000000

Chaque établissement possède désormais **sa propre série** de numéros : la
table ``sequences`` reçoit l'axe ``agency_id`` et les compteurs existants sont
rattachés au siège de leur entreprise (les numéros déjà émis restent valables,
aucun document n'est renuméroté).

La composition du numéro reprend le code court de l'établissement —
``DEV-YOP-000123`` — appliqué par ``SequenceService`` ; la nomenclature
(préfixe, longueur, réinitialisation, suffixe) reste commune à l'entreprise et
sert de modèle au compteur créé par un nouveau site.

Migration idempotente : le SQLite d'alembic ne sait pas ajouter de contrainte
sur une table existante, la clé étrangère n'est donc posée que sur PostgreSQL.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "agency_sequences_20261202"
down_revision: Union[str, None] = "agency_socle_20261202"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "sequences"
INDEX = "ix_sequences_agency_id"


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
    names = {idx["name"] for idx in inspector.get_indexes(table)}
    names |= {idx["name"] for idx in inspector.get_unique_constraints(table)}
    return index in names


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

    # Les compteurs existants reviennent au siège de leur entreprise : c'est lui
    # qui a émis les numéros historiques. Les autres sites ouvriront leur propre
    # série au premier document.
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, company_id FROM agencies ORDER BY id")
    ).fetchall()
    headquarters: dict[int, int] = {}
    for agency_id, company_id in rows:
        headquarters.setdefault(company_id, agency_id)
    for company_id, agency_id in headquarters.items():
        bind.execute(
            sa.text(
                "UPDATE sequences SET agency_id = :a "
                "WHERE company_id = :c AND agency_id IS NULL"
            ),
            {"a": agency_id, "c": company_id},
        )


def downgrade() -> None:
    if not _has_table(TABLE):
        return
    if _has_index(TABLE, INDEX):
        op.drop_index(INDEX, table_name=TABLE)
    if _has_column(TABLE, "agency_id"):
        op.drop_column(TABLE, "agency_id")
