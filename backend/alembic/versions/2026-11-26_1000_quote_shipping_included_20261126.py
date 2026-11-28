"""Devis : expédition « incluse » (booléen)

Revision ID: quote_shipping_included_20261126
Revises: product_form_tabs_20261114
Create Date: 2026-11-26 10:00:00.000000

Ajoute ``quotes.shipping_included`` : choix binaire saisi dans la fenêtre
« Expédition » du devis.

- ``True``  → port offert : ``shipping_amount`` est forcé à 0 et le document
  imprime « Expédition : Incluse » ;
- ``False`` → le montant saisi (``shipping_amount``) est ajouté au total et
  imprimé ; à 0, le document imprime « Expédition : Non incluse ».

Migration idempotente : la colonne n'est ajoutée que si elle est absente.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "quote_shipping_included_20261126"
down_revision: Union[str, None] = "product_form_tabs_20261114"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _quote_columns() -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("quotes"):
        return set()
    return {column["name"] for column in inspector.get_columns("quotes")}


def upgrade() -> None:
    if "shipping_included" in _quote_columns():
        return
    op.add_column(
        "quotes",
        sa.Column(
            "shipping_included",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    if "shipping_included" not in _quote_columns():
        return
    with op.batch_alter_table("quotes") as batch:
        batch.drop_column("shipping_included")
