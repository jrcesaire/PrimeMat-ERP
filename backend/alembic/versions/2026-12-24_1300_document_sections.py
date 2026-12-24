"""Sections de devis, reprises sur la commande et la facture.

Revision ID: document_sections_20261224
Revises: po_from_quote_20261224
Create Date: 2026-12-24 13:00:00
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "document_sections_20261224"
down_revision = "po_from_quote_20261224"
branch_labels = None
depends_on = None

TABLES = ("quote_lines", "sales_order_lines", "invoice_lines")


def upgrade() -> None:
    for table in TABLES:
        op.add_column(table, sa.Column("section_name", sa.String(200), nullable=True))


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_column(table, "section_name")
