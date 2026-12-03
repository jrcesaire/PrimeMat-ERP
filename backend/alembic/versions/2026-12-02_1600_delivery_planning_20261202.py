"""Livraisons planifiées par l'encaissement (tableau de bord)

Revision ID: delivery_planning_20261202
Revises: agency_settings_20261202
Create Date: 2026-12-02 16:00:00.000000

Un bon de livraison peut désormais être **créé automatiquement** dès qu'une
facture est encaissée (acompte ou solde) : la livraison est planifiée 72 h après
le paiement (paramètre ``delivery_planning_delay_hours``) et apparaît dans la
tuile « Livraisons prévues » du tableau de bord.

Colonnes ajoutées à ``delivery_notes`` :

- ``is_planned``                 — bon généré par un encaissement ;
- ``planned_at``                 — horodatage du paiement déclencheur ;
- ``source_invoice_id``          — facture d'origine (traçabilité, idempotence) ;
- ``source_invoice_reference``   — référence figée de cette facture.

``order_id`` devient **nullable** : une facture de vente directe n'a pas de
commande, sa livraison planifiée n'en a donc pas non plus. SQLite ne sait pas
modifier une colonne en place : la table est recréée par ``batch_alter_table``.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "delivery_planning_20261202"
down_revision: Union[str, None] = "agency_settings_20261202"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "delivery_notes"


def _inspector():  # noqa: ANN202
    return sa.inspect(op.get_bind())


def _has_table(table: str) -> bool:
    return _inspector().has_table(table)


def _column(table: str, name: str):  # noqa: ANN202
    if not _has_table(table):
        return None
    for column in _inspector().get_columns(table):
        if column["name"] == name:
            return column
    return None


def _has_index(table: str, index: str) -> bool:
    if not _has_table(table):
        return False
    return any(idx["name"] == index for idx in _inspector().get_indexes(table))


def upgrade() -> None:
    if not _has_table(TABLE):
        return

    if _column(TABLE, "is_planned") is None:
        op.add_column(
            TABLE,
            sa.Column(
                "is_planned",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            ),
        )
    if _column(TABLE, "planned_at") is None:
        op.add_column(TABLE, sa.Column("planned_at", sa.DateTime(), nullable=True))
    if _column(TABLE, "source_invoice_id") is None:
        if op.get_bind().dialect.name == "sqlite":
            column = sa.Column("source_invoice_id", sa.Integer(), nullable=True)
        else:
            column = sa.Column(
                "source_invoice_id",
                sa.Integer(),
                sa.ForeignKey("invoices.id", ondelete="SET NULL"),
                nullable=True,
            )
        op.add_column(TABLE, column)
    if _column(TABLE, "source_invoice_reference") is None:
        op.add_column(
            TABLE, sa.Column("source_invoice_reference", sa.String(length=30), nullable=True)
        )

    for index, columns in (
        ("ix_delivery_notes_is_planned", ["is_planned"]),
        ("ix_delivery_notes_source_invoice_id", ["source_invoice_id"]),
    ):
        if not _has_index(TABLE, index):
            op.create_index(index, TABLE, columns)

    # Une livraison planifiée depuis une facture directe n'a pas de commande.
    order_id = _column(TABLE, "order_id")
    if order_id is not None and not order_id.get("nullable", True):
        if op.get_bind().dialect.name == "sqlite":
            with op.batch_alter_table(TABLE) as batch:
                batch.alter_column(
                    "order_id", existing_type=sa.Integer(), nullable=True
                )
        else:
            op.alter_column(TABLE, "order_id", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    if not _has_table(TABLE):
        return
    order_id = _column(TABLE, "order_id")
    if order_id is not None and order_id.get("nullable", True):
        if op.get_bind().dialect.name == "sqlite":
            with op.batch_alter_table(TABLE) as batch:
                batch.alter_column(
                    "order_id", existing_type=sa.Integer(), nullable=False
                )
        else:
            op.alter_column(TABLE, "order_id", existing_type=sa.Integer(), nullable=False)
    for index in ("ix_delivery_notes_is_planned", "ix_delivery_notes_source_invoice_id"):
        if _has_index(TABLE, index):
            op.drop_index(index, table_name=TABLE)
    for column in (
        "source_invoice_reference",
        "source_invoice_id",
        "planned_at",
        "is_planned",
    ):
        if _column(TABLE, column) is not None:
            op.drop_column(TABLE, column)
