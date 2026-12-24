"""Contre-passation des écritures comptables.

Revision ID: journal_reversal_20261223
Revises: employee_lifecycle_20261216
Create Date: 2026-12-23 10:00:00
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "journal_reversal_20261223"
down_revision = "employee_lifecycle_20261216"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("journal_entries") as batch:
        batch.add_column(sa.Column("reversal_of_id", sa.Integer(), nullable=True))
        batch.create_unique_constraint(
            "uq_journal_entries_reversal_of_id", ["reversal_of_id"]
        )
        batch.create_foreign_key(
            "fk_journal_entries_reversal_of_id",
            "journal_entries",
            ["reversal_of_id"],
            ["id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("journal_entries") as batch:
        batch.drop_constraint(
            "fk_journal_entries_reversal_of_id", type_="foreignkey"
        )
        batch.drop_constraint("uq_journal_entries_reversal_of_id", type_="unique")
        batch.drop_column("reversal_of_id")
