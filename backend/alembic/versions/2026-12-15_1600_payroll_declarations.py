"""Suivi des statuts de déclarations de paie

Revision ID: payroll_declarations_20261215
Revises: payroll_parameters_20261215
Create Date: 2026-12-15 16:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "payroll_declarations_20261215"
down_revision: Union[str, None] = "payroll_parameters_20261215"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def upgrade() -> None:
    if not _has_table("payroll_declarations"):
        op.create_table(
            "payroll_declarations",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("company_id", sa.Integer(), nullable=False),
            sa.Column("declaration_type", sa.String(length=20), nullable=False),
            sa.Column("period_id", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("reference", sa.String(length=60), nullable=True),
            sa.Column("amount", sa.Numeric(precision=14, scale=4), nullable=False),
            sa.Column("filed_at", sa.DateTime(), nullable=True),
            sa.Column("paid_at", sa.DateTime(), nullable=True),
            sa.Column("notes", sa.String(length=500), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["period_id"], ["payroll_periods.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "company_id",
                "declaration_type",
                "period_id",
                name="uq_payroll_declaration_company_type_period",
            ),
        )
        op.create_index(
            "ix_payroll_declarations_company_id",
            "payroll_declarations",
            ["company_id"],
        )
        op.create_index(
            "ix_payroll_declarations_period_id",
            "payroll_declarations",
            ["period_id"],
        )
        op.create_index(
            "ix_payroll_declarations_status",
            "payroll_declarations",
            ["status"],
        )


def downgrade() -> None:
    if _has_table("payroll_declarations"):
        op.drop_table("payroll_declarations")
