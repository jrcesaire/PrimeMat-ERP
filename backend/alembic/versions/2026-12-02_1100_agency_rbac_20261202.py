"""Multi-établissement : RBAC inter-sites, invalidation des jetons, code court

Revision ID: agency_rbac_20261202
Revises: agency_tenant_20261202
Create Date: 2026-12-02 11:00:00.000000

Traduit les décisions d'arbitrage :

- **D-02 (RBAC)** : ``users.can_admin_all_agencies`` est supprimé. Le droit
  d'administrer tous les établissements devient la permission
  ``agency:admin_all``, portée par le rôle système ``group_admin`` ;
- **D-09 (auditeur groupe)** : permission ``agency:view_all`` + rôle
  ``group_auditor`` (lecture seule) ;
- **D-10 (invalidation forcée)** : ``users.token_version`` ; les jetons portent
  la claim ``tv`` et un jeton sans elle (donc antérieur à cette version) est
  refusé ;
- **D-03 (numérotation)** : ``agencies.short_code`` — code établissement de
  3 caractères, unique par entreprise, préfixe des numéros de documents.

Les **permissions et rôles** ne sont pas insérés ici : ``sync_system_permissions``
(``app.core.services.seed_service``) s'exécute à chaque démarrage et crée de
façon *add-only* les permissions et rôles manquants, pour toutes les
entreprises. Cette migration ne fait que le schéma et le backfill.

Migration idempotente (rejouable après un échec partiel).
"""
from __future__ import annotations

import re
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "agency_rbac_20261202"
down_revision: Union[str, None] = "agency_tenant_20261202"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_table(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return False
    return any(col["name"] == column for col in inspector.get_columns(table))


def _has_index(table: str, index: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table):
        return False
    return any(idx["name"] == index for idx in inspector.get_indexes(table))


def _short_code_base(value: str | None, name: str | None = None) -> str:
    """Trois caractères alphabétiques majuscules tirés du code, sinon du nom.

    Un code technique comme ``AG-01`` ne contient que deux lettres : on préfère
    alors les trois premières lettres du nom (``AGE`` pour « Agence
    principale ») plutôt que ``AG0``, illisible sur un document.
    """
    letters = re.sub(r"[^A-Za-z]", "", value or "").upper()
    if len(letters) >= 3:
        return letters[:3]

    fallback = re.sub(r"[^A-Za-z]", "", name or "").upper()
    if fallback:
        return (fallback + "AG")[:3]

    alnum = re.sub(r"[^A-Za-z0-9]", "", value or "").upper()
    return (alnum + "ETA")[:3]


def _backfill_short_codes(bind) -> None:  # noqa: ANN001
    """Attribue un code court unique à chaque établissement existant."""
    rows = bind.execute(
        sa.text(
            "SELECT id, company_id, code, name, short_code FROM agencies "
            "ORDER BY id"
        )
    ).fetchall()

    used: dict[int, set[str]] = {}
    for _, company_id, _, _, short_code in rows:
        if short_code:
            used.setdefault(company_id, set()).add(short_code)

    for agency_id, company_id, code, name, short_code in rows:
        if short_code:
            continue
        taken = used.setdefault(company_id, set())
        candidate = _short_code_base(code, name)
        suffix = 1
        while candidate in taken:
            candidate = f"A{suffix:02d}"[:3]
            suffix += 1
        bind.execute(
            sa.text("UPDATE agencies SET short_code = :s WHERE id = :i"),
            {"s": candidate, "i": agency_id},
        )
        taken.add(candidate)


def upgrade() -> None:
    # 1. D-10 — version de jeton (les sessions existantes sont invalidées).
    if _has_table("users") and not _has_column("users", "token_version"):
        op.add_column(
            "users",
            sa.Column(
                "token_version", sa.Integer(), nullable=False, server_default="1"
            ),
        )

    # 2. D-02 — le droit passe au RBAC : plus de booléen sur l'utilisateur.
    if _has_table("users") and _has_column("users", "can_admin_all_agencies"):
        op.drop_column("users", "can_admin_all_agencies")

    # 3. D-03 — code établissement de 3 caractères (préfixe de numérotation).
    if _has_table("agencies"):
        if not _has_column("agencies", "short_code"):
            op.add_column(
                "agencies", sa.Column("short_code", sa.String(length=3), nullable=True)
            )
        if not _has_index("agencies", "ix_agencies_short_code"):
            op.create_index("ix_agencies_short_code", "agencies", ["short_code"])
        _backfill_short_codes(op.get_bind())


def downgrade() -> None:
    if _has_table("agencies"):
        if _has_index("agencies", "ix_agencies_short_code"):
            op.drop_index("ix_agencies_short_code", table_name="agencies")
        if _has_column("agencies", "short_code"):
            op.drop_column("agencies", "short_code")

    if _has_table("users"):
        if not _has_column("users", "can_admin_all_agencies"):
            op.add_column(
                "users",
                sa.Column(
                    "can_admin_all_agencies",
                    sa.Boolean(),
                    nullable=False,
                    server_default=sa.false(),
                ),
            )
        if _has_column("users", "token_version"):
            op.drop_column("users", "token_version")
