"""Modèles de devis dessinés dans l'éditeur.

Revision ID: document_templates_20270101
Revises: account_digits_20270101
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "document_templates_20270101"
down_revision = "account_digits_20270101"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_templates",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("base", sa.String(20), nullable=False),
        sa.Column("design", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("updated_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.create_index("ix_document_templates_company_id", "document_templates", ["company_id"])


def downgrade() -> None:
    op.drop_table("document_templates")
