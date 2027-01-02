"""Informations de paiement de l'entreprise : RIB, mobile money et QR.

Revision ID: company_payment_info_20270101
Revises: document_templates_20270101
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "company_payment_info_20270101"
down_revision = "document_templates_20270101"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("companies", sa.Column("payment_info", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("companies", "payment_info")
