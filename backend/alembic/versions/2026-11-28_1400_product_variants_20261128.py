"""Tables des variantes de produit

Revision ID: product_variants_20261128
Revises: invoice_edit_20261127
Create Date: 2026-11-28 14:00:00.000000

Sur la base de production, ``product_variants`` et
``product_variant_properties`` n'existaient pas : ces tables provenaient de
``Base.metadata.create_all`` en développement. Conséquence observable côté
application :

- ``GET /catalogue/products`` → 500 ``relation "product_variants" does not
  exist`` (``Product.variants`` est chargé en ``selectin``) ;
- ``POST /catalogue/products`` → 500 pour la même raison, la création d'un
  produit étant suivie du chargement des variantes.

Migration idempotente : les tables et index ne sont créés que s'ils sont absents.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "product_variants_20261128"
down_revision: Union[str, None] = "invoice_edit_20261127"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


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


def _ensure_variant_tables() -> None:
    inspector = sa.inspect(op.get_bind())

    if not inspector.has_table("product_variants"):
        op.create_table(
            "product_variants",
            *_audit_columns(),
            sa.Column(
                "product_id",
                sa.Integer(),
                sa.ForeignKey("products.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("reference", sa.String(50), nullable=True),
            sa.Column("name_suffix", sa.String(300), nullable=False),
            sa.Column("selling_price", sa.Numeric(12, 4), nullable=True),
            sa.Column("purchase_price", sa.Numeric(12, 4), nullable=True),
            sa.Column("price_per_meter", sa.Numeric(10, 4), nullable=True),
            sa.Column(
                "is_default",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column(
                "is_active",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            ),
            sa.UniqueConstraint(
                "company_id",
                "product_id",
                "name_suffix",
                name="uq_variant_product_suffix",
            ),
        )
        op.create_index(
            "ix_product_variants_product_id", "product_variants", ["product_id"]
        )
        op.create_index(
            "ix_product_variants_reference", "product_variants", ["reference"]
        )
        op.create_index(
            "ix_product_variants_company_id", "product_variants", ["company_id"]
        )

    if not inspector.has_table("product_variant_properties"):
        op.create_table(
            "product_variant_properties",
            *_audit_columns(),
            sa.Column(
                "variant_id",
                sa.Integer(),
                sa.ForeignKey("product_variants.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "property_id",
                sa.Integer(),
                sa.ForeignKey("product_properties.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "value_id",
                sa.Integer(),
                sa.ForeignKey("product_property_values.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.UniqueConstraint(
                "variant_id", "property_id", name="uq_variant_property"
            ),
        )
        op.create_index(
            "ix_product_variant_properties_variant_id",
            "product_variant_properties",
            ["variant_id"],
        )
        op.create_index(
            "ix_product_variant_properties_company_id",
            "product_variant_properties",
            ["company_id"],
        )


def upgrade() -> None:
    _ensure_variant_tables()


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if inspector.has_table("product_variant_properties"):
        op.drop_table("product_variant_properties")
    if inspector.has_table("product_variants"):
        op.drop_table("product_variants")
