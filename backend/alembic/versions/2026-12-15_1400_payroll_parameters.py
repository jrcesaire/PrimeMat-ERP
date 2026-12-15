"""Jeux de paramètres de paie versionnés et champs CMU/expatrié

Revision ID: payroll_parameters_20261215
Revises: delivery_returns_20261215
Create Date: 2026-12-15 14:00:00.000000

- ``payroll_parameter_sets`` : versions datées des paramètres de paie ;
- ``payroll_parameters`` : valeurs unitaires (taux, plafonds, barèmes, seuils) ;
- ``payslips.parameter_set_id`` : reproductibilité des bulletins ;
- ``employees.is_expatriate``, ``cmu_number``, ``cmu_spouse_covered``.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "payroll_parameters_20261215"
down_revision: Union[str, None] = "delivery_returns_20261215"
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
    if not _has_table("payroll_parameter_sets"):
        op.create_table(
            "payroll_parameter_sets",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("company_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=160), nullable=False),
            sa.Column("code", sa.String(length=40), nullable=False),
            sa.Column("country", sa.String(length=2), nullable=False),
            sa.Column("version", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("effective_from", sa.Date(), nullable=False),
            sa.Column("effective_to", sa.Date(), nullable=True),
            sa.Column("source", sa.String(length=500), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("is_default", sa.Boolean(), nullable=False),
            sa.Column("activated_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "company_id", "code", "version", name="uq_payroll_parameter_set_version"
            ),
        )
        op.create_index(
            "ix_payroll_parameter_sets_company_id",
            "payroll_parameter_sets",
            ["company_id"],
        )
        op.create_index(
            "ix_payroll_parameter_sets_code", "payroll_parameter_sets", ["code"]
        )
        op.create_index(
            "ix_payroll_parameter_sets_status", "payroll_parameter_sets", ["status"]
        )

    if not _has_table("payroll_parameters"):
        op.create_table(
            "payroll_parameters",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("company_id", sa.Integer(), nullable=False),
            sa.Column("parameter_set_id", sa.Integer(), nullable=False),
            sa.Column("code", sa.String(length=80), nullable=False),
            sa.Column("label", sa.String(length=200), nullable=False),
            sa.Column("category", sa.String(length=40), nullable=False),
            sa.Column("value_type", sa.String(length=20), nullable=False),
            sa.Column("value_numeric", sa.Numeric(18, 6), nullable=True),
            sa.Column("value_text", sa.String(length=500), nullable=True),
            sa.Column("value_json", sa.JSON(), nullable=True),
            sa.Column("unit", sa.String(length=30), nullable=True),
            sa.Column("legal_reference", sa.String(length=300), nullable=True),
            sa.Column("sort_order", sa.Integer(), nullable=False),
            sa.Column("is_required", sa.Boolean(), nullable=False),
            sa.Column("is_editable", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["parameter_set_id"], ["payroll_parameter_sets.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "company_id", "parameter_set_id", "code", name="uq_payroll_parameter_code"
            ),
        )
        op.create_index(
            "ix_payroll_parameters_company_id", "payroll_parameters", ["company_id"]
        )
        op.create_index(
            "ix_payroll_parameters_parameter_set_id",
            "payroll_parameters",
            ["parameter_set_id"],
        )
        op.create_index("ix_payroll_parameters_code", "payroll_parameters", ["code"])

    if _has_table("payslips") and not _has_column("payslips", "parameter_set_id"):
        op.add_column(
            "payslips", sa.Column("parameter_set_id", sa.Integer(), nullable=True)
        )
        if op.get_bind().dialect.name != "sqlite":
            op.create_foreign_key(
                "fk_payslips_parameter_set_id",
                "payslips",
                "payroll_parameter_sets",
                ["parameter_set_id"],
                ["id"],
                ondelete="SET NULL",
            )
        op.create_index(
            "ix_payslips_parameter_set_id", "payslips", ["parameter_set_id"]
        )

    if _has_table("employees") and not _has_column("employees", "is_expatriate"):
        op.add_column(
            "employees",
            sa.Column(
                "is_expatriate",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
        )
    if _has_table("employees") and not _has_column("employees", "cmu_number"):
        op.add_column("employees", sa.Column("cmu_number", sa.String(length=50)))
    if _has_table("employees") and not _has_column("employees", "cmu_spouse_covered"):
        op.add_column(
            "employees",
            sa.Column(
                "cmu_spouse_covered",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
        )


def downgrade() -> None:
    if _has_table("employees"):
        if _has_column("employees", "cmu_spouse_covered"):
            op.drop_column("employees", "cmu_spouse_covered")
        if _has_column("employees", "cmu_number"):
            op.drop_column("employees", "cmu_number")
        if _has_column("employees", "is_expatriate"):
            op.drop_column("employees", "is_expatriate")

    if _has_table("payslips") and _has_column("payslips", "parameter_set_id"):
        op.drop_index("ix_payslips_parameter_set_id", table_name="payslips")
        if op.get_bind().dialect.name != "sqlite":
            op.drop_constraint(
                "fk_payslips_parameter_set_id", "payslips", type_="foreignkey"
            )
        op.drop_column("payslips", "parameter_set_id")

    if _has_table("payroll_parameters"):
        op.drop_table("payroll_parameters")
    if _has_table("payroll_parameter_sets"):
        op.drop_table("payroll_parameter_sets")

