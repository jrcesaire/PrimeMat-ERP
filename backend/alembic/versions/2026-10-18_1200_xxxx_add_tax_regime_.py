"""Add tax_regime and suggested_tax_regime columns to companies (ÉTAPE 1)

Revision ID: add_tax_regime_20261018
Revises: add_credit_note_20261018
Create Date: 2026-10-18 12:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'add_tax_regime_20261018'
down_revision: Union[str, None] = 'add_credit_note_20261018'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: Type énuméré partagé par les deux colonnes.
TAX_REGIME_ENUM = postgresql.ENUM(
    'TEE', 'RME', 'RSI', 'RNI', name='taxregime', create_type=False
)


def _ensure_enum() -> None:
    """Crée le type ``taxregime`` sur PostgreSQL (idempotent).

    ``op.add_column`` n'émet pas le ``CREATE TYPE`` : sans cette étape,
    PostgreSQL refuse l'ajout de colonne (« type taxregime does not exist »).
    Sur SQLite l'énuméré est un VARCHAR, rien à créer.
    """
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        postgresql.ENUM(
            'TEE', 'RME', 'RSI', 'RNI', name='taxregime'
        ).create(bind, checkfirst=True)


def upgrade() -> None:
    _ensure_enum()
    op.add_column('companies', sa.Column('tax_regime', TAX_REGIME_ENUM, nullable=True))
    op.add_column('companies', sa.Column('suggested_tax_regime', TAX_REGIME_ENUM, nullable=True))


def downgrade() -> None:
    op.drop_column('companies', 'suggested_tax_regime')
    op.drop_column('companies', 'tax_regime')
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        postgresql.ENUM(
            'TEE', 'RME', 'RSI', 'RNI', name='taxregime'
        ).drop(bind, checkfirst=True)
