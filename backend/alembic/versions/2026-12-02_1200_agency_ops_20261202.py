"""Multi-établissement : périmètre opérationnel (ventes, achats, stock, livraison)

Revision ID: agency_ops_20261202
Revises: agency_rbac_20261202
Create Date: 2026-12-02 12:00:00.000000

Phase 2 de l'isolation progressive (**D-05**) : l'axe ``agency_id`` s'étend des
pièces comptables aux documents opérationnels.

Tables isolées par établissement :

- Ventes : ``quotes``, ``quote_lines``, ``sales_orders``, ``sales_order_lines``,
  ``pos_sessions``, ``pos_fund_movements`` ;
- Achats : ``purchase_requests``, ``purchase_request_lines``, ``purchase_orders``,
  ``purchase_order_lines``, ``purchase_receptions``, ``purchase_reception_lines``,
  ``supplier_invoices``, ``supplier_invoice_lines`` ;
- Livraison : ``delivery_notes``, ``delivery_lines`` ;
- Stock : ``stock_movements``, ``stock_reservations``.

**Restent au socle de l'entreprise** (pas de colonne) : ``warehouses`` et
``stock_levels``. Un dépôt physique est partagé par les sites : dupliquer le
niveau de stock par établissement décrirait un stock qui n'existe pas. La
traçabilité par site est portée par les **mouvements**.

Les données existantes sont rattachées au siège de leur entreprise.
Migration idempotente.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "agency_ops_20261202"
down_revision: Union[str, None] = "agency_rbac_20261202"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: Tables recevant l'axe d'isolation opérationnel.
AGENCY_TABLES: tuple[str, ...] = (
    "quotes",
    "quote_lines",
    "sales_orders",
    "sales_order_lines",
    "pos_sessions",
    "pos_fund_movements",
    "purchase_requests",
    "purchase_request_lines",
    "purchase_orders",
    "purchase_order_lines",
    "purchase_receptions",
    "purchase_reception_lines",
    "supplier_invoices",
    "supplier_invoice_lines",
    "delivery_notes",
    "delivery_lines",
    "stock_movements",
    "stock_reservations",
)


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return False
    return any(col["name"] == column for col in inspector.get_columns(table))


def _has_index(table: str, index: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return False
    return any(idx["name"] == index for idx in inspector.get_indexes(table))


def _add_agency_column(table: str) -> None:
    """Ajoute ``agency_id`` (nullable, indexée) — sans FK sur SQLite."""
    if not _has_table(table):
        return
    index_name = f"ix_{table}_agency_id"
    if not _has_column(table, "agency_id"):
        if op.get_bind().dialect.name == "sqlite":
            # ALTER TABLE SQLite n'accepte pas d'ajouter une contrainte.
            column = sa.Column("agency_id", sa.Integer(), nullable=True)
        else:
            column = sa.Column(
                "agency_id",
                sa.Integer(),
                sa.ForeignKey("agencies.id", ondelete="SET NULL"),
                nullable=True,
            )
        op.add_column(table, column)
    if not _has_index(table, index_name):
        op.create_index(index_name, table, ["agency_id"])


def _backfill(bind) -> None:  # noqa: ANN001
    """Rattache les pièces existantes au siège de leur entreprise."""
    rows = bind.execute(
        sa.text("SELECT id, company_id FROM agencies ORDER BY id")
    ).fetchall()
    headquarters: dict[int, int] = {}
    for agency_id, company_id in rows:
        headquarters.setdefault(company_id, agency_id)

    for company_id, agency_id in headquarters.items():
        for table in AGENCY_TABLES:
            if not _has_table(table):
                continue
            bind.execute(
                sa.text(
                    f"UPDATE {table} SET agency_id = :a "
                    "WHERE company_id = :c AND agency_id IS NULL"
                ),
                {"a": agency_id, "c": company_id},
            )


def upgrade() -> None:
    for table in AGENCY_TABLES:
        _add_agency_column(table)
    _backfill(op.get_bind())


def downgrade() -> None:
    for table in AGENCY_TABLES:
        if not _has_table(table):
            continue
        index_name = f"ix_{table}_agency_id"
        if _has_index(table, index_name):
            op.drop_index(index_name, table_name=table)
        if _has_column(table, "agency_id"):
            op.drop_column(table, "agency_id")
