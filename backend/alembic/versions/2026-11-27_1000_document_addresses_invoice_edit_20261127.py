"""Documents de vente : adresses libres + édition de facture brouillon

Revision ID: invoice_edit_20261127
Revises: quote_shipping_included_20261126
Create Date: 2026-11-27 10:00:00.000000

Prépare l'édition des documents de vente :

- ``quotes.billing_address`` — adresse de facturation saisie sur le devis
  (instantané, imprimé sur le PDF ; à défaut, adresse du client) ;
- ``sales_orders.billing_address`` — héritage devis → commande ;
- ``invoices.billing_address`` / ``invoices.delivery_address`` — adresses
  imprimées sur la facture, modifiables tant qu'elle est en brouillon ;
- ``invoices.tax_percent`` — taux de TVA appliqué, nécessaire pour recalculer
  la taxe quand les lignes d'une facture brouillon sont éditées.

Migration idempotente : chaque colonne n'est ajoutée que si elle est absente.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
# NB : la colonne alembic_version.version_num est un varchar(32).
revision: str = "invoice_edit_20261127"
down_revision: Union[str, None] = "quote_shipping_included_20261126"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def upgrade() -> None:
    if "billing_address" not in _columns("quotes"):
        op.add_column("quotes", sa.Column("billing_address", sa.String(500)))

    if "billing_address" not in _columns("sales_orders"):
        op.add_column("sales_orders", sa.Column("billing_address", sa.String(500)))

    invoice_columns = _columns("invoices")
    if "billing_address" not in invoice_columns:
        op.add_column("invoices", sa.Column("billing_address", sa.String(500)))
    if "delivery_address" not in invoice_columns:
        op.add_column("invoices", sa.Column("delivery_address", sa.String(500)))
    if "tax_percent" not in invoice_columns:
        op.add_column(
            "invoices",
            sa.Column(
                "tax_percent",
                sa.Numeric(precision=6, scale=2),
                nullable=False,
                server_default="0",
            ),
        )


def downgrade() -> None:
    invoice_columns = _columns("invoices")
    for name in ("tax_percent", "delivery_address", "billing_address"):
        if name in invoice_columns:
            op.drop_column("invoices", name)

    if "billing_address" in _columns("sales_orders"):
        op.drop_column("sales_orders", "billing_address")

    if "billing_address" in _columns("quotes"):
        op.drop_column("quotes", "billing_address")
