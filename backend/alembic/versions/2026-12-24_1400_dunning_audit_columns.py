"""Colonnes de traçabilité des relances, oubliées à la création de la table.

Le modèle ``DunningEvent`` les attend : sans elles, enregistrer ou lire une
relance échoue. La migration ne touche pas une base qui les possède déjà.

Revision ID: dunning_audit_20261224
Revises: document_sections_20261224
Create Date: 2026-12-24 14:00:00
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "dunning_audit_20261224"
down_revision = "document_sections_20261224"
branch_labels = None
depends_on = None

COLUMNS = ("created_by", "updated_by")


def _existing() -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns("dunning_events")}


def upgrade() -> None:
    missing = [name for name in COLUMNS if name not in _existing()]
    if not missing:
        return
    with op.batch_alter_table("dunning_events") as batch:
        for name in missing:
            batch.add_column(sa.Column(name, sa.Integer(), nullable=True))
            batch.create_foreign_key(
                f"fk_dunning_events_{name}", "users", [name], ["id"], ondelete="SET NULL"
            )


def downgrade() -> None:
    with op.batch_alter_table("dunning_events") as batch:
        for name in reversed(COLUMNS):
            batch.drop_constraint(f"fk_dunning_events_{name}", type_="foreignkey")
            batch.drop_column(name)
