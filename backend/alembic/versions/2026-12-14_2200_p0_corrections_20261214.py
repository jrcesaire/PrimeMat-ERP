"""Corrections P0 — stock livré, règlements fournisseurs, unicité séquences/paie

Revision ID: p0_corrections_20261214
Revises: product_agencies_20261205
Create Date: 2026-12-14 22:00:00.000000

Cette migration regroupe les corrections structurelles du diagnostic métier :

- ``delivery_notes.stock_consumed_at`` : trace la sortie de stock d'un BL
  (V-01) et rend la validation idempotente ;
- ``supplier_payments`` : un règlement fournisseur = une ligne, donc une
  écriture comptable par décaissement (C-01) ;
- unicité ``(company_id, model, agency_id)`` des séquences (F-01) ;
- unicité ``(company_id, period_id)`` des lots de paie (P-01).

Les contraintes d'unicité sont précédées d'un contrôle : si des doublons
existent déjà, la migration s'arrête avec la liste des clés à nettoyer plutôt
que d'échouer sur un index opaque.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "p0_corrections_20261214"
down_revision: Union[str, None] = "product_agencies_20261205"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspector():  # noqa: ANN202
    return sa.inspect(op.get_bind())


def _has_table(table: str) -> bool:
    return _inspector().has_table(table)


def _has_column(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return any(col["name"] == name for col in _inspector().get_columns(table))


def _has_index(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return any(idx["name"] == name for idx in _inspector().get_indexes(table))


def _has_unique(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return any(
        uc["name"] == name for uc in _inspector().get_unique_constraints(table)
    )


def _assert_no_duplicates(table: str, columns: str, label: str) -> None:
    """Refuse la migration si la contrainte d'unicité allait échouer."""
    rows = op.get_bind().execute(
        sa.text(
            f"SELECT {columns}, COUNT(*) AS n FROM {table} "
            f"GROUP BY {columns} HAVING COUNT(*) > 1"
        )
    ).fetchall()
    if rows:
        details = "; ".join(str(tuple(row)) for row in rows[:10])
        raise RuntimeError(
            f"Doublons {label} dans {table} : {details}. "
            "Nettoyez ces lignes avant de relancer la migration."
        )


def _add_delivery_stock_column() -> None:
    if _has_table("delivery_notes") and not _has_column(
        "delivery_notes", "stock_consumed_at"
    ):
        op.add_column(
            "delivery_notes",
            sa.Column("stock_consumed_at", sa.DateTime(), nullable=True),
        )
    if _has_table("delivery_notes") and not _has_column(
        "delivery_notes", "stock_returned_at"
    ):
        op.add_column(
            "delivery_notes",
            sa.Column("stock_returned_at", sa.DateTime(), nullable=True),
        )


def _create_supplier_payments() -> None:
    if _has_table("supplier_payments"):
        return
    op.create_table(
        "supplier_payments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("agency_id", sa.Integer(), nullable=True),
        sa.Column("supplier_invoice_id", sa.Integer(), nullable=False),
        sa.Column("reference", sa.String(length=40), nullable=False),
        sa.Column("amount", sa.Numeric(14, 4), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=True),
        sa.Column("treasury", sa.String(length=20), nullable=True),
        sa.Column("treasury_account", sa.String(length=20), nullable=True),
        sa.Column("journal_code", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agency_id"], ["agencies.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["supplier_invoice_id"], ["supplier_invoices.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "company_id", "reference", name="uq_supplier_payment_company_reference"
        ),
    )
    for name, columns in (
        ("ix_supplier_payments_company_id", ["company_id"]),
        ("ix_supplier_payments_agency_id", ["agency_id"]),
        ("ix_supplier_payments_supplier_invoice_id", ["supplier_invoice_id"]),
        ("ix_supplier_payments_reference", ["reference"]),
    ):
        if not _has_index("supplier_payments", name):
            op.create_index(name, "supplier_payments", columns, unique=False)



def _add_unique_constraints() -> None:
    if _has_table("sequences") and not _has_unique(
        "sequences", "uq_sequence_company_model_agency"
    ):
        _assert_no_duplicates(
            "sequences", "company_id, model, agency_id", "de séquence"
        )
        if op.get_bind().dialect.name == "sqlite":
            with op.batch_alter_table("sequences") as batch:
                batch.create_unique_constraint(
                    "uq_sequence_company_model_agency",
                    ["company_id", "model", "agency_id"],
                )
        else:
            op.create_unique_constraint(
                "uq_sequence_company_model_agency",
                "sequences",
                ["company_id", "model", "agency_id"],
            )

    if _has_table("payroll_runs") and not _has_unique(
        "payroll_runs", "uq_run_company_period"
    ):
        _assert_no_duplicates(
            "payroll_runs", "company_id, period_id", "de lot de paie"
        )
        if op.get_bind().dialect.name == "sqlite":
            with op.batch_alter_table("payroll_runs") as batch:
                batch.create_unique_constraint(
                    "uq_run_company_period", ["company_id", "period_id"]
                )
        else:
            op.create_unique_constraint(
                "uq_run_company_period", "payroll_runs",
                ["company_id", "period_id"],
            )


def upgrade() -> None:
    _add_delivery_stock_column()
    _create_supplier_payments()
    _add_unique_constraints()


def downgrade() -> None:
    if _has_table("sequences") and _has_unique(
        "sequences", "uq_sequence_company_model_agency"
    ):
        if op.get_bind().dialect.name == "sqlite":
            with op.batch_alter_table("sequences") as batch:
                batch.drop_constraint(
                    "uq_sequence_company_model_agency", type_="unique"
                )
        else:
            op.drop_constraint(
                "uq_sequence_company_model_agency", "sequences", type_="unique"
            )

    if _has_table("payroll_runs") and _has_unique(
        "payroll_runs", "uq_run_company_period"
    ):
        if op.get_bind().dialect.name == "sqlite":
            with op.batch_alter_table("payroll_runs") as batch:
                batch.drop_constraint("uq_run_company_period", type_="unique")
        else:
            op.drop_constraint(
                "uq_run_company_period", "payroll_runs", type_="unique"
            )

    if _has_table("supplier_payments"):
        op.drop_table("supplier_payments")
    if _has_column("delivery_notes", "stock_returned_at"):
        op.drop_column("delivery_notes", "stock_returned_at")
    if _has_column("delivery_notes", "stock_consumed_at"):
        op.drop_column("delivery_notes", "stock_consumed_at")

