"""Cycle de vie des salariés — demandes de suppression à trois validations.

Revision ID: employee_lifecycle_20261216
Revises: delivery_order_line_20261215
Create Date: 2026-12-16 13:30:00
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "employee_lifecycle_20261216"
down_revision = "delivery_order_line_20261215"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employee_deletion_requests",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("employee_id", sa.Integer(), nullable=True),
        sa.Column("employee_reference", sa.String(length=30), nullable=False),
        sa.Column("employee_name", sa.String(length=200), nullable=False),
        sa.Column("reason", sa.String(length=1000), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("requested_by", sa.Integer(), nullable=True),
        sa.Column("requested_by_name", sa.String(length=200), nullable=True),
        sa.Column("requested_at", sa.DateTime(), nullable=False),
        sa.Column("admin_approved_by", sa.Integer(), nullable=True),
        sa.Column("admin_approved_by_name", sa.String(length=200), nullable=True),
        sa.Column("admin_approved_at", sa.DateTime(), nullable=True),
        sa.Column("manager_approved_by", sa.Integer(), nullable=True),
        sa.Column("manager_approved_by_name", sa.String(length=200), nullable=True),
        sa.Column("manager_approved_at", sa.DateTime(), nullable=True),
        sa.Column("superadmin_approved_by", sa.Integer(), nullable=True),
        sa.Column("superadmin_approved_by_name", sa.String(length=200), nullable=True),
        sa.Column("superadmin_approved_at", sa.DateTime(), nullable=True),
        sa.Column("rejected_by", sa.Integer(), nullable=True),
        sa.Column("rejected_by_name", sa.String(length=200), nullable=True),
        sa.Column("rejected_at", sa.DateTime(), nullable=True),
        sa.Column("rejection_reason", sa.String(length=1000), nullable=True),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["admin_approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["manager_approved_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["superadmin_approved_by"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["rejected_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_employee_deletion_requests_employee_id",
        "employee_deletion_requests",
        ["employee_id"],
    )
    op.create_index(
        "ix_employee_deletion_requests_status",
        "employee_deletion_requests",
        ["status"],
    )
    op.create_index(
        "ix_employee_deletion_requests_company_id",
        "employee_deletion_requests",
        ["company_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_employee_deletion_requests_company_id",
        table_name="employee_deletion_requests",
    )
    op.drop_index(
        "ix_employee_deletion_requests_status",
        table_name="employee_deletion_requests",
    )
    op.drop_index(
        "ix_employee_deletion_requests_employee_id",
        table_name="employee_deletion_requests",
    )
    op.drop_table("employee_deletion_requests")
