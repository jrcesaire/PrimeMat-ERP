"""Retours de marchandise partiels et avoirs clients

Revision ID: delivery_returns_20261215
Revises: company_scoped_refs_20261215
Create Date: 2026-12-15 12:00:00.000000

Ajoute le suivi des retours ligne à ligne (``delivery_returns`` /
``delivery_return_lines``), la quantité déjà retournée sur chaque ligne du BL
et le lien vers l'avoir client généré. La régularisation comptable utilise
l'avoir existant (``credit_notes``), sans réécrire la facture d'origine.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "delivery_returns_20261215"
down_revision: Union[str, None] = "company_scoped_refs_20261215"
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


def _has_index(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return any(
        index.get("name") == name
        for index in sa.inspect(op.get_bind()).get_indexes(table)
    )


def upgrade() -> None:
    if _has_table("delivery_lines") and not _has_column(
        "delivery_lines", "quantity_returned"
    ):
        op.add_column(
            "delivery_lines",
            sa.Column(
                "quantity_returned",
                sa.Numeric(14, 4),
                nullable=False,
                server_default="0",
            ),
        )

    if not _has_table("delivery_returns"):
        op.create_table(
            "delivery_returns",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("company_id", sa.Integer(), nullable=False),
            sa.Column("agency_id", sa.Integer(), nullable=True),
            sa.Column("delivery_id", sa.Integer(), nullable=False),
            sa.Column("credit_note_id", sa.Integer(), nullable=True),
            sa.Column("reason", sa.String(length=1000), nullable=True),
            sa.Column("returned_at", sa.DateTime(), nullable=False),
            sa.Column("amount_untaxed", sa.Numeric(14, 4), nullable=False),
            sa.Column("tax_amount", sa.Numeric(14, 4), nullable=False),
            sa.Column("amount_total", sa.Numeric(14, 4), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.ForeignKeyConstraint(
                ["company_id"], ["companies.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["agency_id"], ["agencies.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(
                ["delivery_id"], ["delivery_notes.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["credit_note_id"], ["credit_notes.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(
                ["created_by"], ["users.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(
                ["updated_by"], ["users.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
        )
    for name, columns in (
        ("ix_delivery_returns_company_id", ["company_id"]),
        ("ix_delivery_returns_agency_id", ["agency_id"]),
        ("ix_delivery_returns_delivery_id", ["delivery_id"]),
        ("ix_delivery_returns_credit_note_id", ["credit_note_id"]),
    ):
        if not _has_index("delivery_returns", name):
            op.create_index(name, "delivery_returns", columns)

    if _has_table("delivery_return_lines"):
        return

    op.create_table(
        "delivery_return_lines",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("agency_id", sa.Integer(), nullable=True),
        sa.Column("return_id", sa.Integer(), nullable=False),
        sa.Column("delivery_line_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 4), nullable=False),
        sa.Column("unit_price", sa.Numeric(14, 4), nullable=False),
        sa.Column("tax_rate", sa.Numeric(6, 4), nullable=False),
        sa.Column("amount_untaxed", sa.Numeric(14, 4), nullable=False),
        sa.Column("tax_amount", sa.Numeric(14, 4), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["return_id"], ["delivery_returns.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["delivery_line_id"], ["delivery_lines.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for name, columns in (
        ("ix_delivery_return_lines_company_id", ["company_id"]),
        ("ix_delivery_return_lines_agency_id", ["agency_id"]),
        ("ix_delivery_return_lines_return_id", ["return_id"]),
        ("ix_delivery_return_lines_delivery_line_id", ["delivery_line_id"]),
    ):
        if not _has_index("delivery_return_lines", name):
            op.create_index(name, "delivery_return_lines", columns)


def downgrade() -> None:
    if _has_table("delivery_return_lines"):
        op.drop_table("delivery_return_lines")
    if _has_table("delivery_returns"):
        op.drop_table("delivery_returns")
    if _has_column("delivery_lines", "quantity_returned"):
        op.drop_column("delivery_lines", "quantity_returned")

