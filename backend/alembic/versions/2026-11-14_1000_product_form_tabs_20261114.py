"""Formulaire produit par onglets — champs et tables de liaison

Revision ID: product_form_tabs_20261114
Revises: unit_unique_code_20261113
Create Date: 2026-11-14 10:00:00.000000

Ajoute au produit les champs des six onglets ainsi que les tables de liaison
(taxes, produits liés, lignes de prix) et étend les fournisseurs.

Migration idempotente : chaque colonne/table n'est créée que si absente.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "product_form_tabs_20261114"
down_revision: Union[str, None] = "unit_unique_code_20261113"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns() -> list[tuple]:
    """(nom, type, nullable, server_default) pour la table products."""
    return [
        ("product_type", sa.String(10), False, "goods"),
        ("billing_policy", sa.String(10), False, "ordered"),
        ("track_inventory", sa.Boolean(), False, sa.false()),
        ("enable_sales", sa.Boolean(), False, sa.true()),
        ("enable_pos", sa.Boolean(), False, sa.false()),
        ("enable_subscriptions", sa.Boolean(), False, sa.false()),
        ("enable_purchases", sa.Boolean(), False, sa.true()),
        ("is_shared", sa.Boolean(), False, sa.true()),
        ("internal_notes", sa.Text(), True, None),
        ("quote_description", sa.Text(), True, None),
        ("ecommerce_description", sa.Text(), True, None),
        ("purchase_description", sa.Text(), True, None),
        ("receipt_description", sa.Text(), True, None),
        ("delivery_description", sa.Text(), True, None),
        ("packaging", sa.String(100), True, None),
        ("tags", sa.JSON(), True, sa.text("'[]'")),
        ("ecommerce_category_ids", sa.JSON(), True, sa.text("'[]'")),
        ("is_published", sa.Boolean(), False, sa.false()),
        ("website_sequence", sa.Integer(), True, None),
        ("ribbon", sa.String(100), True, None),
        ("purchase_control_policy", sa.String(10), False, "received"),
        ("weight", sa.Numeric(12, 4), True, None),
        ("volume", sa.Numeric(12, 4), True, None),
        ("customer_lead_time_days", sa.Integer(), True, None),
        ("production_warehouse_id", sa.Integer(), True, None),
        ("inventory_warehouse_id", sa.Integer(), True, None),
        ("inventory_responsible_id", sa.Integer(), True, None),
    ]


def _existing_columns(inspector: sa.Inspector, table: str) -> set[str]:
    if not inspector.has_table(table):
        return set()
    return {column["name"] for column in inspector.get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    is_sqlite = bind.dialect.name == "sqlite"

    # --- 1. Colonnes du produit -----------------------------------------
    existing = _existing_columns(inspector, "products")
    if existing:
        for name, column_type, nullable, default in _columns():
            if name in existing:
                continue
            foreign_key = None
            if not is_sqlite:
                if name in ("production_warehouse_id", "inventory_warehouse_id"):
                    foreign_key = sa.ForeignKey("warehouses.id")
                elif name == "inventory_responsible_id":
                    foreign_key = sa.ForeignKey("users.id")
            column = sa.Column(
                name,
                column_type,
                nullable=nullable,
                server_default=default,
            )
            if foreign_key is not None:
                column.append_foreign_key(foreign_key)
            op.add_column("products", column)

    # --- 2. Extension des fournisseurs ----------------------------------
    supplier_columns = _existing_columns(inspector, "product_suppliers")
    if supplier_columns:
        if "quantity" not in supplier_columns:
            op.add_column(
                "product_suppliers", sa.Column("quantity", sa.Numeric(12, 4))
            )
        if "unit_id" not in supplier_columns:
            unit_column = sa.Column("unit_id", sa.Integer())
            if not is_sqlite:
                unit_column.append_foreign_key(sa.ForeignKey("product_units.id"))
            op.add_column("product_suppliers", unit_column)

    # --- 3. Tables de liaison -------------------------------------------
    if inspector.has_table("products"):
        _create_product_taxes(inspector)
        _create_product_related(inspector)
        _create_product_price_lines(inspector)


def _audit_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
    ]


def _create_product_taxes(inspector: sa.Inspector) -> None:
    if inspector.has_table("product_taxes"):
        return
    op.create_table(
        "product_taxes",
        *_audit_columns(),
        sa.Column(
            "product_id",
            sa.Integer(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "tax_id",
            sa.Integer(),
            sa.ForeignKey("taxes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tax_type", sa.String(10), nullable=False, server_default="sale"),
        sa.UniqueConstraint("product_id", "tax_id", "tax_type", name="uq_product_tax"),
    )
    op.create_index("ix_product_taxes_product_id", "product_taxes", ["product_id"])
    op.create_index("ix_product_taxes_tax_id", "product_taxes", ["tax_id"])


def _create_product_related(inspector: sa.Inspector) -> None:
    if inspector.has_table("product_related"):
        return
    op.create_table(
        "product_related",
        *_audit_columns(),
        sa.Column(
            "product_id",
            sa.Integer(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "related_product_id",
            sa.Integer(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "relation_type", sa.String(20), nullable=False, server_default="optional"
        ),
        sa.UniqueConstraint(
            "product_id",
            "related_product_id",
            "relation_type",
            name="uq_product_related",
        ),
    )
    op.create_index(
        "ix_product_related_product_id", "product_related", ["product_id"]
    )
    op.create_index(
        "ix_product_related_related_id", "product_related", ["related_product_id"]
    )


def _create_product_price_lines(inspector: sa.Inspector) -> None:
    if inspector.has_table("product_price_lines"):
        return
    op.create_table(
        "product_price_lines",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "product_id",
            sa.Integer(),
            sa.ForeignKey("products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("price", sa.Numeric(12, 4), nullable=False, server_default="0"),
        sa.Column(
            "min_quantity", sa.Numeric(12, 4), nullable=False, server_default="1"
        ),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_product_price_lines_product_id",
        "product_price_lines",
        ["product_id"],
    )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table in ("product_price_lines", "product_related", "product_taxes"):
        if inspector.has_table(table):
            op.drop_table(table)

    supplier_columns = _existing_columns(inspector, "product_suppliers")
    if "unit_id" in supplier_columns:
        op.drop_column("product_suppliers", "unit_id")
    if "quantity" in supplier_columns:
        op.drop_column("product_suppliers", "quantity")

    existing = _existing_columns(inspector, "products")
    for name, _type, _nullable, _default in _columns():
        if name in existing:
            op.drop_column("products", name)
