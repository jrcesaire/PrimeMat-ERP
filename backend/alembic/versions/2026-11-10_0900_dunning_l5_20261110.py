"""Relances impayés (lot L5) : journal des relances + index d'encours

Revision ID: dunning_l5_20261110
Revises: document_delivery_20261109
Create Date: 2026-11-10 09:00:00.000000

Ajoute :

- ``dunning_events`` : une ligne par relance adressée (facture, palier, date,
  canal, envoi correspondant), avec contrainte unique
  ``(invoice_id, level, sent_on)`` pour rendre la tâche quotidienne rejouable ;
- ``ix_invoices_company_status_due`` sur ``invoices (company_id, status,
  due_date)`` : l'écran Impayés et la tâche de relance filtrent tous deux sur
  ces trois colonnes.

Migration idempotente : table et index ne sont créés que si absents, ce qui
permet de la rejouer sur une base partiellement migrée.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "dunning_l5_20261110"
down_revision: Union[str, None] = "document_delivery_20261109"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX_NAME = "ix_invoices_company_status_due"


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    if not inspector.has_table("dunning_events"):
        op.create_table(
            "dunning_events",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "company_id",
                sa.Integer(),
                sa.ForeignKey("companies.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "invoice_id",
                sa.Integer(),
                sa.ForeignKey("invoices.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("level", sa.Integer(), nullable=False),
            sa.Column("sent_on", sa.Date(), nullable=False),
            sa.Column(
                "channel", sa.String(length=20), nullable=False, server_default="queue"
            ),
            sa.Column(
                "delivery_id",
                sa.Integer(),
                sa.ForeignKey("document_deliveries.id", ondelete="SET NULL"),
            ),
            sa.Column("note", sa.String(length=255)),
            sa.Column(
                "created_by_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column("updated_at", sa.DateTime(timezone=True)),
            sa.UniqueConstraint("invoice_id", "level", "sent_on", name="uq_dunning_event"),
        )
        op.create_index(
            "ix_dunning_events_invoice_id", "dunning_events", ["invoice_id"]
        )
        op.create_index(
            "ix_dunning_events_sent_on", "dunning_events", ["sent_on"]
        )

    existing = {index["name"] for index in inspector.get_indexes("invoices")}
    if INDEX_NAME not in existing:
        op.create_index(
            INDEX_NAME, "invoices", ["company_id", "status", "due_date"]
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    existing = {index["name"] for index in inspector.get_indexes("invoices")}
    if INDEX_NAME in existing:
        op.drop_index(INDEX_NAME, table_name="invoices")

    if inspector.has_table("dunning_events"):
        op.drop_table("dunning_events")
