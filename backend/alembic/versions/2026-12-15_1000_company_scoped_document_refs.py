"""Références documentaires uniques par entreprise (F-01, suite)

Revision ID: company_scoped_refs_20261215
Revises: p0_corrections_20261214
Create Date: 2026-12-15 10:00:00.000000

Les séquences sont déjà isolées par entreprise, mais les colonnes
``reference`` / ``number`` portaient encore une contrainte globale
``unique=True``. Deux sociétés pouvaient donc générer chacune ``FAC-000001``
puis la seconde échouait à l'insertion. La contrainte devient
``(company_id, reference)`` — même périmètre que la séquence.

La migration remplace les contraintes existantes sans toucher aux données :
la contrainte globale était plus stricte, elle garantissait déjà l'unicité
des couples.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "company_scoped_refs_20261215"
down_revision: Union[str, None] = "p0_corrections_20261214"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


#: (table, colonne, nom de la contrainte composite)
TARGETS: tuple[tuple[str, str, str], ...] = (
    ("credit_notes", "reference", "uq_credit_note_company_reference"),
    ("delivery_notes", "reference", "uq_delivery_company_reference"),
    ("expenses", "reference", "uq_expense_company_reference"),
    ("invoices", "reference", "uq_invoice_company_reference"),
    ("payments", "reference", "uq_payment_company_reference"),
    ("pos_sessions", "reference", "uq_pos_session_company_reference"),
    ("purchase_orders", "number", "uq_purchase_order_company_number"),
    ("purchase_receptions", "number", "uq_purchase_reception_company_number"),
    ("purchase_requests", "number", "uq_purchase_request_company_number"),
    ("quotes", "reference", "uq_quote_company_reference"),
    ("sales_orders", "reference", "uq_sales_order_company_reference"),
    ("supplier_invoices", "reference", "uq_supplier_invoice_company_reference"),
)


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def _has_unique(table: str, name: str) -> bool:
    if not _has_table(table):
        return False
    return any(
        uc.get("name") == name
        for uc in sa.inspect(op.get_bind()).get_unique_constraints(table)
    )



def _has_column(table: str, name: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return False
    return any(col.get("name") == name for col in inspector.get_columns(table))


def _ensure_delivery_return_column() -> None:
    """Régularise une base où ``p0_corrections`` a été appliquée avant l'ajout
    de ``delivery_notes.stock_returned_at`` (migration déjà marquée appliquée)."""
    if not _has_table("delivery_notes"):
        return
    if not _has_column("delivery_notes", "stock_consumed_at"):
        op.add_column(
            "delivery_notes",
            sa.Column("stock_consumed_at", sa.DateTime(), nullable=True),
        )
    if not _has_column("delivery_notes", "stock_returned_at"):
        op.add_column(
            "delivery_notes",
            sa.Column("stock_returned_at", sa.DateTime(), nullable=True),
        )


def _drop_single_column_unique(table: str, column: str) -> None:
    """Retire l'ancienne contrainte d'unicité portant sur la seule colonne."""
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        # SQLite ne sait pas supprimer un index d'unicité créé par un
        # ``UNIQUE`` de colonne : on reconstruit la table via ``copy_from``
        # en retirant la contrainte de la métadonnée reflétée.
        from sqlalchemy import MetaData, Table, UniqueConstraint

        metadata = sa.MetaData()
        reflected = Table(table, metadata, autoload_with=bind)
        for constraint in list(reflected.constraints):
            if (
                isinstance(constraint, UniqueConstraint)
                and [col.name for col in constraint.columns] == [column]
            ):
                reflected.constraints.discard(constraint)
        for index in list(reflected.indexes):
            if index.unique and [col.name for col in index.columns] == [column]:
                reflected.indexes.discard(index)
        with op.batch_alter_table(
            table, copy_from=reflected, recreate="always"
        ):
            # La reconstruction suffit : la nouvelle contrainte composite est
            # ajoutée dans un second batch (voir ``_add_composite_unique``).
            pass
        return

    inspector = sa.inspect(bind)
    for constraint in inspector.get_unique_constraints(table):
        if constraint.get("column_names") == [column]:
            op.drop_constraint(constraint["name"], table, type_="unique")
            return
    for index in inspector.get_indexes(table):
        if index.get("unique") and index.get("column_names") == [column]:
            op.drop_index(index["name"], table_name=table)
            return


def _add_composite_unique(table: str, column: str, name: str) -> None:
    if _has_unique(table, name):
        return
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        from sqlalchemy import MetaData, Table

        metadata = sa.MetaData()
        reflected = Table(table, metadata, autoload_with=bind)
        with op.batch_alter_table(table, copy_from=reflected) as batch:
            batch.create_unique_constraint(name, ["company_id", column])
    else:
        op.create_unique_constraint(name, table, ["company_id", column])


def _drop_composite_unique(table: str, name: str) -> None:
    if not _has_unique(table, name):
        return
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        from sqlalchemy import MetaData, Table, UniqueConstraint

        metadata = sa.MetaData()
        reflected = Table(table, metadata, autoload_with=bind)
        for constraint in list(reflected.constraints):
            if isinstance(constraint, UniqueConstraint) and constraint.name == name:
                reflected.constraints.discard(constraint)
        with op.batch_alter_table(
            table, copy_from=reflected, recreate="always"
        ):
            pass
    else:
        op.drop_constraint(name, table, type_="unique")


def _add_single_column_unique(table: str, column: str) -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        from sqlalchemy import MetaData, Table

        metadata = sa.MetaData()
        reflected = Table(table, metadata, autoload_with=bind)
        with op.batch_alter_table(table, copy_from=reflected) as batch:
            batch.create_unique_constraint(
                f"uq_{table}_{column}_legacy", [column]
            )
    else:
        op.create_unique_constraint(
            f"uq_{table}_{column}_legacy", table, [column]
        )


def upgrade() -> None:
    _ensure_delivery_return_column()
    for table, column, name in TARGETS:
        if not _has_table(table):
            continue
        _drop_single_column_unique(table, column)
        _add_composite_unique(table, column, name)


def downgrade() -> None:
    for table, column, name in reversed(TARGETS):
        if not _has_table(table):
            continue
        _drop_composite_unique(table, name)
        _add_single_column_unique(table, column)
