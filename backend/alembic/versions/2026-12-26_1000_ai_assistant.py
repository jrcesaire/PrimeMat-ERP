"""Assistant IA — demandes de devis analysées et vocabulaire produit appris.

Revision ID: ai_assistant_20261226
Revises: employee_lifecycle_20261216
Create Date: 2026-12-26 10:00:00
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "ai_assistant_20261226"
down_revision = "employee_lifecycle_20261216"
branch_labels = None
depends_on = None


def _tenant_columns() -> list:
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.Integer(),
                  sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by", sa.Integer(),
                  sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "ai_quote_requests",
        *_tenant_columns(),
        sa.Column("agency_id", sa.Integer(),
                  sa.ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("source_name", sa.String(length=255), nullable=True),
        sa.Column("client_hint", sa.String(length=200), nullable=True),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("partner_id", sa.Integer(),
                  sa.ForeignKey("partners.id", ondelete="SET NULL"), nullable=True),
        sa.Column("quote_id", sa.Integer(),
                  sa.ForeignKey("quotes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("quote_fingerprint", sa.String(length=64), nullable=True),
        sa.Column("lines", sa.JSON(), nullable=False),
        sa.Column("messages", sa.JSON(), nullable=False),
        sa.Column("undo_stack", sa.JSON(), nullable=False),
        sa.Column("tax_percent", sa.Numeric(6, 2), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    for column in ("company_id", "agency_id", "partner_id", "quote_id"):
        op.create_index(f"ix_ai_quote_requests_{column}", "ai_quote_requests", [column])

    op.create_table(
        "ai_product_alias",
        *_tenant_columns(),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("product_id", sa.Integer(),
                  sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("company_id", "label", name="uq_ai_alias_label"),
    )
    for column in ("company_id", "label", "product_id"):
        op.create_index(f"ix_ai_product_alias_{column}", "ai_product_alias", [column])


def downgrade() -> None:
    op.drop_table("ai_product_alias")
    op.drop_table("ai_quote_requests")
