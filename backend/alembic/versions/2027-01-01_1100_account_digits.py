"""Nombre de chiffres des comptes, réglable par entreprise.

Revision ID: account_digits_20270101
Revises: expense_accounts_20270101
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "account_digits_20270101"
down_revision = "expense_accounts_20270101"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Les valeurs actuelles : aucun compte existant n'est renuméroté ici.
    with op.batch_alter_table("companies") as batch:
        batch.add_column(
            sa.Column("account_digits", sa.Integer(), nullable=False, server_default="6")
        )
        batch.add_column(
            sa.Column(
                "partner_account_digits", sa.Integer(), nullable=False, server_default="7"
            )
        )


def downgrade() -> None:
    # L'ancienne version ne connaît que 6 et 7 chiffres.
    changed = op.get_bind().execute(
        sa.text(
            "SELECT COUNT(*) FROM companies "
            "WHERE account_digits <> 6 OR partner_account_digits <> 7"
        )
    ).scalar_one()
    if changed:
        raise RuntimeError(
            "Remettez d'abord les comptes à 6 chiffres et les tiers à 7 dans les "
            "paramètres comptables."
        )
    with op.batch_alter_table("companies") as batch:
        batch.drop_column("partner_account_digits")
        batch.drop_column("account_digits")
