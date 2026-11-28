"""Image principale des produits (miniature du catalogue)

Revision ID: product_images_20261113
Revises: product_attributes_20261110
Create Date: 2026-11-13 10:00:00.000000

Ajoute la référence de l'image produit servie dans les tuiles du catalogue :

- ``image_key`` : clé de l'objet dans le stockage configuré (local ou S3) ;
- ``image_content_type`` : type MIME du fichier normalisé (WebP).

Migration idempotente : les colonnes ne sont ajoutées que si absentes.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "product_images_20261113"
down_revision: Union[str, None] = "product_attributes_20261110"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


COLUMNS: dict[str, sa.types.TypeEngine] = {
    "image_key": sa.String(255),
    "image_content_type": sa.String(50),
}


def _existing_columns() -> set[str]:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("products"):
        return set()
    return {column["name"] for column in inspector.get_columns("products")}


def upgrade() -> None:
    existing = _existing_columns()
    if not existing:
        return
    for name, column_type in COLUMNS.items():
        if name not in existing:
            op.add_column("products", sa.Column(name, column_type, nullable=True))


def downgrade() -> None:
    existing = _existing_columns()
    for name in COLUMNS:
        if name in existing:
            op.drop_column("products", name)
