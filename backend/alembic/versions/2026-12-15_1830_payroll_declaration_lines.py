"""Lignes figées des déclarations de paie

Revision ID: payroll_declaration_lines_20261215
Revises: payroll_declarations_20261215
Create Date: 2026-12-15 18:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "payroll_declaration_lines_20261215"
down_revision: Union[str, None] = "payroll_declarations_20261215"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def _has_column(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return any(
        col.get("name") == name
        for col in sa.inspect(op.get_bind()).get_columns(table)
    )


def upgrade() -> None:
    if _has_table("payroll_declarations"):
        if not _has_column("payroll_declarations", "employee_count"):
            op.add_column(
                "payroll_declarations",
                sa.Column(
                    "employee_count", sa.Integer(), nullable=False, server_default="0"
                ),
            )
        if not _has_column("payroll_declarations", "generated_at"):
            op.add_column(
                "payroll_declarations",
                sa.Column("generated_at", sa.DateTime(), nullable=True),
            )
        if not _has_column("payroll_declarations", "snapshot"):
            op.add_column(
                "payroll_declarations",
                sa.Column("snapshot", sa.JSON(), nullable=True),
            )

    if not _has_table("payroll_declaration_lines"):
        op.create_table(
            "payroll_declaration_lines",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("company_id", sa.Integer(), nullable=False),
            sa.Column("declaration_id", sa.Integer(), nullable=False),
            sa.Column("employee_id", sa.Integer(), nullable=True),
            sa.Column("line_type", sa.String(length=30), nullable=False),
            sa.Column("code", sa.String(length=50), nullable=True),
            sa.Column("label", sa.String(length=200), nullable=True),
            sa.Column("category", sa.String(length=30), nullable=True),
            sa.Column("base", sa.Numeric(precision=14, scale=4), nullable=False),
            sa.Column(
                "employee_amount", sa.Numeric(precision=14, scale=4), nullable=False
            ),
            sa.Column(
                "employer_amount", sa.Numeric(precision=14, scale=4), nullable=False
            ),
            sa.Column("amount", sa.Numeric(precision=14, scale=4), nullable=False),
            sa.Column("quantity", sa.Numeric(precision=14, scale=4), nullable=False),
            sa.Column("sort_order", sa.Integer(), nullable=False),
            sa.Column("payload", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["declaration_id"], ["payroll_declarations.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["employee_id"], ["employees.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "declaration_id",
                "sort_order",
                name="uq_payroll_declaration_line_order",
            ),
        )
        op.create_index(
            "ix_payroll_declaration_lines_company_id",
            "payroll_declaration_lines",
            ["company_id"],
        )
        op.create_index(
            "ix_payroll_declaration_lines_declaration_id",
            "payroll_declaration_lines",
            ["declaration_id"],
        )
        op.create_index(
            "ix_payroll_declaration_lines_employee_id",
            "payroll_declaration_lines",
            ["employee_id"],
        )


def downgrade() -> None:
    if _has_table("payroll_declaration_lines"):
        op.drop_table("payroll_declaration_lines")
    if _has_table("payroll_declarations"):
        with op.batch_alter_table("payroll_declarations") as batch:
            if _has_column("payroll_declarations", "snapshot"):
                batch.drop_column("snapshot")
            if _has_column("payroll_declarations", "generated_at"):
                batch.drop_column("generated_at")
            if _has_column("payroll_declarations", "employee_count"):
                batch.drop_column("employee_count")
