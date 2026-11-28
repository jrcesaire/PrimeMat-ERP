"""Diffusion documentaire : journal des envois + champs WhatsApp client

Revision ID: document_delivery_20261109
Revises: quote_shipping_20261108
Create Date: 2026-11-09 12:00:00.000000

Ajoute :

- ``document_deliveries`` : une ligne par tentative d'envoi (canal, mode,
  destinataire, statut, référence fournisseur, fenêtre de 24 h) ;
- sur ``partners`` : ``preferred_channel``, ``whatsapp_opt_in_at`` (consentement
  Meta) et ``last_inbound_at`` (calcul de la fenêtre de service).

Migration idempotente : table et colonnes ne sont créées que si absentes.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "document_delivery_20261109"
down_revision: Union[str, None] = "quote_shipping_20261108"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table: str) -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    if not inspector.has_table("document_deliveries"):
        op.create_table(
            "document_deliveries",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "company_id",
                sa.Integer(),
                sa.ForeignKey("companies.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("doc_type", sa.String(length=20), nullable=False),
            sa.Column("doc_id", sa.Integer(), nullable=False),
            sa.Column("channel", sa.String(length=20), nullable=False),
            sa.Column("mode", sa.String(length=20)),
            sa.Column("recipient", sa.String(length=200)),
            sa.Column("subject", sa.String(length=300)),
            sa.Column("message", sa.String(length=2000)),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
            sa.Column("provider", sa.String(length=30)),
            sa.Column("provider_ref", sa.String(length=120)),
            sa.Column("error", sa.String(length=500)),
            sa.Column("window_state", sa.String(length=20)),
            sa.Column("template_name", sa.String(length=100)),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column(
                "created_by",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
            ),
            sa.Column(
                "updated_by",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
            ),
        )
        op.create_index(
            "ix_document_deliveries_company_id", "document_deliveries", ["company_id"]
        )
        op.create_index(
            "ix_document_deliveries_doc_type", "document_deliveries", ["doc_type"]
        )
        op.create_index("ix_document_deliveries_doc_id", "document_deliveries", ["doc_id"])

    partner_columns = _columns("partners")
    if "preferred_channel" not in partner_columns:
        op.add_column("partners", sa.Column("preferred_channel", sa.String(length=20)))
    if "whatsapp_opt_in_at" not in partner_columns:
        op.add_column("partners", sa.Column("whatsapp_opt_in_at", sa.DateTime()))
    if "last_inbound_at" not in partner_columns:
        op.add_column("partners", sa.Column("last_inbound_at", sa.DateTime()))


def downgrade() -> None:
    partner_columns = _columns("partners")
    for name in ("last_inbound_at", "whatsapp_opt_in_at", "preferred_channel"):
        if name in partner_columns:
            with op.batch_alter_table("partners") as batch:
                batch.drop_column(name)

    if sa.inspect(op.get_bind()).has_table("document_deliveries"):
        op.drop_table("document_deliveries")
