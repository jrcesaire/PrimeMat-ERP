"""Tiers ni clients ni fournisseurs : type libre et compte auxiliaire.

Revision ID: other_partners_20261224
Revises: chart_auxiliary_20261224
Create Date: 2026-12-24 11:00:00
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "other_partners_20261224"
down_revision = "chart_auxiliary_20261224"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("partners", sa.Column("other_type", sa.String(60), nullable=True))
    op.add_column("partners", sa.Column("other_account", sa.String(20), nullable=True))
    op.create_index(
        "uq_partners_other_account", "partners", ["company_id", "other_account"],
        unique=True,
        sqlite_where=sa.text("override_of_id IS NULL"),
        postgresql_where=sa.text("override_of_id IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_partners_other_account", table_name="partners")
    op.drop_column("partners", "other_account")
    op.drop_column("partners", "other_type")
