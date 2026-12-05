"""Console d'administration — archivage des établissements, suivi des comptes

Revision ID: admin_console_20261205
Revises: delivery_planning_20261202
Create Date: 2026-12-05 10:00:00.000000

Prépare le backoffice d'administration (frontend séparé — cf.
``docs/admin-backoffice/PLAN-IMPLEMENTATION-BACKOFFICE-ADMIN.md``, phase 1) :

- ``agencies.is_archived`` / ``archived_at`` : **archivage logique** d'un
  établissement (Q-08). Il disparaît de l'écran de sélection et des listes
  courantes, mais reste référencé par les pièces existantes : un ERP ne perd
  pas son historique comptable ;
- ``users.last_login_at`` : colonne « dernière connexion » de la liste des
  comptes (absente de l'identification d'origine) ;
- ``users.must_change_password`` : mot de passe initial communiqué par un
  administrateur, changement **imposé** à la première connexion (Q-14).

Les permissions ``admin:view`` / ``branding:*`` et le rôle système
``platform_admin`` ne sont **pas** créés ici : ils appartiennent au référentiel
Python (``app/core/services/seed_service.py``) et sont appliqués par
``sync_system_permissions`` (add-only, idempotent, multi-entreprises).

Aucun backfill : ``is_archived`` et ``must_change_password`` valent ``false``
pour les lignes existantes, ``last_login_at`` reste ``NULL`` (inconnu, jamais
inventé).
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "admin_console_20261205"
down_revision: Union[str, None] = "delivery_planning_20261202"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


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


def upgrade() -> None:
    # -- Établissements : archivage logique (Q-08) ---------------------- #
    if _has_table("agencies"):
        if _column("agencies", "is_archived") is None:
            op.add_column(
                "agencies",
                sa.Column(
                    "is_archived",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                ),
            )
        if _column("agencies", "archived_at") is None:
            op.add_column(
                "agencies", sa.Column("archived_at", sa.DateTime(), nullable=True)
            )

    # -- Comptes : dernière connexion et changement forcé (Q-14) -------- #
    if _has_table("users"):
        if _column("users", "last_login_at") is None:
            op.add_column(
                "users", sa.Column("last_login_at", sa.DateTime(), nullable=True)
            )
        if _column("users", "must_change_password") is None:
            op.add_column(
                "users",
                sa.Column(
                    "must_change_password",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                ),
            )


def downgrade() -> None:
    for table, column in (
        ("users", "must_change_password"),
        ("users", "last_login_at"),
        ("agencies", "archived_at"),
        ("agencies", "is_archived"),
    ):
        if _column(table, column) is not None:
            op.drop_column(table, column)
