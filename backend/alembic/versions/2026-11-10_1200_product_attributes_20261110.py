"""Attributs de produit et tarification par écarts (lot variantes)

Revision ID: product_attributes_20261110
Revises: dunning_l5_20261110
Create Date: 2026-11-10 12:00:00.000000

Deux changements, tous deux nécessaires pour vendre une tôle déclinée :

- ``product_property_links`` : les attributs **déclarés** sur un produit. Sans
  ligne dans cette table, un produit n'expose aucun axe de variation — c'est
  la règle « pas d'attributs par défaut ». La propriété reste une donnée
  d'entreprise, réutilisable sur d'autres produits.
- ``product_property_values.price_delta`` / ``price_per_meter_delta`` /
  ``purchase_price_delta`` : l'écart de prix porté par chaque valeur, ce qui
  évite de tarifer à la main le produit cartésien (4 épaisseurs × 6 couleurs).

Migration idempotente : table et colonnes ne sont créées que si absentes.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "product_attributes_20261110"
down_revision: Union[str, None] = "dunning_l5_20261110"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DELTA_COLUMNS = ("price_delta", "price_per_meter_delta", "purchase_price_delta")


def _audit_columns() -> list[sa.Column]:
    """Colonnes communes des modèles ``TenantMixin``."""
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "created_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    ]


def _ensure_property_tables() -> None:
    """Crée les propriétés/valeurs d'attributs si elles sont absentes.

    Ces deux tables provenaient de ``Base.metadata.create_all`` en
    développement : sur une base PostgreSQL vierge, aucune migration ne les
    créait, alors que ``product_property_links`` porte une clé étrangère vers
    ``product_properties``.
    """
    inspector = sa.inspect(op.get_bind())

    if not inspector.has_table("product_properties"):
        op.create_table(
            "product_properties",
            *_audit_columns(),
            sa.Column("name", sa.String(100), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "is_active",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            ),
        )
        op.create_index("ix_product_properties_name", "product_properties", ["name"])
        op.create_index(
            "ix_product_properties_company_id", "product_properties", ["company_id"]
        )

    if not inspector.has_table("product_property_values"):
        op.create_table(
            "product_property_values",
            *_audit_columns(),
            sa.Column(
                "property_id",
                sa.Integer(),
                sa.ForeignKey("product_properties.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("value", sa.String(100), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "price_delta", sa.Numeric(12, 4), nullable=False, server_default="0"
            ),
            sa.Column(
                "price_per_meter_delta",
                sa.Numeric(12, 4),
                nullable=False,
                server_default="0",
            ),
            sa.Column(
                "purchase_price_delta",
                sa.Numeric(12, 4),
                nullable=False,
                server_default="0",
            ),
        )
        op.create_index(
            "ix_product_property_values_property_id",
            "product_property_values",
            ["property_id"],
        )
        op.create_index(
            "ix_product_property_values_company_id",
            "product_property_values",
            ["company_id"],
        )


def upgrade() -> None:
    _ensure_property_tables()
    inspector = sa.inspect(op.get_bind())

    # --- 1. Écarts de prix portés par les valeurs d'attribut ---------------
    if inspector.has_table("product_property_values"):
        existing = {
            column["name"]
            for column in inspector.get_columns("product_property_values")
        }
        for name in DELTA_COLUMNS:
            if name not in existing:
                op.add_column(
                    "product_property_values",
                    sa.Column(
                        name,
                        sa.Numeric(12, 4),
                        nullable=False,
                        server_default="0",
                    ),
                )

    # --- 2. Attributs déclarés par produit --------------------------------
    if not inspector.has_table("product_property_links"):
        op.create_table(
            "product_property_links",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "company_id",
                sa.Integer(),
                sa.ForeignKey("companies.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "product_id",
                sa.Integer(),
                sa.ForeignKey("products.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "property_id",
                sa.Integer(),
                sa.ForeignKey("product_properties.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.UniqueConstraint(
                "product_id", "property_id", name="uq_product_property"
            ),
        )
        op.create_index(
            "ix_product_property_links_product_id", "product_property_links", ["product_id"]
        )
        op.create_index(
            "ix_product_property_links_property_id", "product_property_links", ["property_id"]
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("product_property_links"):
        op.drop_table("product_property_links")
    if inspector.has_table("product_property_values"):
        existing = {
            column["name"]
            for column in inspector.get_columns("product_property_values")
        }
        for name in DELTA_COLUMNS:
            if name in existing:
                op.drop_column("product_property_values", name)
