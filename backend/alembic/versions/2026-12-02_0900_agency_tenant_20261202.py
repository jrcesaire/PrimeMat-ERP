"""Multi-établissement : second axe d'isolation

Revision ID: agency_tenant_20261202
Revises: product_variants_20261128
Create Date: 2026-12-02 09:00:00.000000

Ajoute l'axe d'isolation « établissement » (``agencies``) au-dessus de l'axe
« entreprise » déjà en place :

- ``agencies``   : identité propre (logo, slogan, mentions légales) et notion
  de siège (``is_headquarters``) ;
- ``users``      : ``can_admin_all_agencies`` (administre tous les
  établissements de son entreprise) ;
- ``user_agencies`` : affectations N-N utilisateur ↔ établissement ;
- ``agency_id``  : colonne d'isolation sur les pièces de facturation, de
  trésorerie et de comptabilité.

Convention : ``agency_id IS NULL`` = donnée du **socle hérité** de l'entreprise
(tiers, catalogue, plan comptable), partagée par tous ses établissements.

Les lignes existantes sont rattachées au **siège** de leur entreprise, jamais
laissées en ``NULL`` : aucune donnée historique ne devient invisible.

Migration idempotente (rejouable après un échec partiel) : chaque colonne,
table et index n'est créé que s'il est absent — elle s'applique donc aussi aux
bases de développement où ``Base.metadata.create_all`` les a déjà créés.
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "agency_tenant_20261202"
down_revision: Union[str, None] = "product_variants_20261128"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

#: Tables métier recevant l'axe d'isolation (facturation, trésorerie,
#: comptabilité). Les données du socle (tiers, catalogue) en sont exclues.
AGENCY_TABLES: tuple[str, ...] = (
    "invoices",
    "invoice_lines",
    "credit_notes",
    "payments",
    "expenses",
    "treasury_accounts",
    "bank_statements",
    "bank_statement_lines",
    "journal_entries",
    "journal_entry_lines",
    "fixed_assets",
    "depreciations",
    "vat_returns",
    "vat_lines",
)

#: Colonnes d'identité ajoutées à ``agencies``.
AGENCY_IDENTITY_COLUMNS: tuple[tuple[str, sa.types.TypeEngine, bool, object], ...] = (
    ("is_headquarters", sa.Boolean(), False, sa.false()),
    ("logo", sa.Text(), True, None),
    ("slogan", sa.String(length=255), True, None),
    ("ncc", sa.String(length=100), True, None),
    ("rccm", sa.String(length=100), True, None),
    ("share_capital", sa.String(length=100), True, None),
)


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


def _add_agency_column(table: str) -> None:
    """Ajoute ``agency_id`` (nullable, indexée) à une table métier.

    SQLite ne sait pas ajouter de contrainte par ``ALTER TABLE`` : la clé
    étrangère n'est donc déclarée que sur les dialectes qui le supportent
    (PostgreSQL en production). La colonne reste identique et indexée des deux
    côtés ; l'intégrité référentielle est assurée par l'application.
    """
    if not _has_table(table):
        return
    index_name = f"ix_{table}_agency_id"
    if not _has_column(table, "agency_id"):
        supports_fk = op.get_bind().dialect.name != "sqlite"
        column = sa.Column("agency_id", sa.Integer(), nullable=True)
        if supports_fk:
            column = sa.Column(
                "agency_id",
                sa.Integer(),
                sa.ForeignKey("agencies.id", ondelete="SET NULL"),
                nullable=True,
            )
        op.add_column(table, column)
    if not _has_index(table, index_name):
        op.create_index(index_name, table, ["agency_id"])


def _upgrade_agencies() -> None:
    """Identité et siège des établissements."""
    for name, column_type, nullable, server_default in AGENCY_IDENTITY_COLUMNS:
        if _has_column("agencies", name):
            continue
        kwargs = {"nullable": nullable}
        if server_default is not None:
            kwargs["server_default"] = server_default
        op.add_column("agencies", sa.Column(name, column_type, **kwargs))


def _upgrade_users() -> None:
    """Droit d'administrer tous les établissements."""
    if _has_column("users", "can_admin_all_agencies"):
        return
    op.add_column(
        "users",
        sa.Column(
            "can_admin_all_agencies",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def _upgrade_user_agencies() -> None:
    """Table d'affectation utilisateur ↔ établissement."""
    if not _has_table("user_agencies"):
        op.create_table(
            "user_agencies",
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "agency_id",
                sa.Integer(),
                sa.ForeignKey("agencies.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "is_default",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column(
                "created_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.func.now(),
            ),
        )
    for index_name, column in (
        ("ix_user_agencies_agency_id", "agency_id"),
        ("ix_user_agencies_user_id", "user_id"),
    ):
        if not _has_index("user_agencies", index_name):
            op.create_index(index_name, "user_agencies", [column])


def _backfill(bind) -> None:  # noqa: ANN001
    """Rattache l'existant au siège de chaque entreprise.

    Idempotent : ne touche jamais une ligne déjà rattachée.
    """
    rows = bind.execute(
        sa.text("SELECT id, company_id FROM agencies ORDER BY id")
    ).fetchall()
    headquarters: dict[int, int] = {}
    for agency_id, company_id in rows:
        headquarters.setdefault(company_id, agency_id)

    # 1. Un siège par entreprise.
    for company_id, agency_id in headquarters.items():
        bind.execute(
            sa.text("UPDATE agencies SET is_headquarters = :v WHERE id = :i"),
            {"v": True, "i": agency_id},
        )

    # 2. Pièces existantes rattachées au siège.
    for company_id, agency_id in headquarters.items():
        for table in AGENCY_TABLES:
            if not _has_table(table):
                continue
            bind.execute(
                sa.text(
                    f"UPDATE {table} SET agency_id = :a "
                    "WHERE company_id = :c AND agency_id IS NULL"
                ),
                {"a": agency_id, "c": company_id},
            )

    # 3. Affectations utilisateurs (établissement principal, sinon siège).
    if not _has_table("user_agencies"):
        return
    users = bind.execute(
        sa.text("SELECT id, company_id, agency_id FROM users")
    ).fetchall()
    existing = {
        (row[0], row[1])
        for row in bind.execute(
            sa.text("SELECT user_id, agency_id FROM user_agencies")
        ).fetchall()
    }
    for user_id, company_id, primary_agency in users:
        target = primary_agency or headquarters.get(company_id)
        if target is None or (user_id, target) in existing:
            continue
        bind.execute(
            sa.text(
                "INSERT INTO user_agencies (user_id, agency_id, is_default) "
                "VALUES (:u, :a, :d)"
            ),
            {"u": user_id, "a": target, "d": True},
        )


def upgrade() -> None:
    _upgrade_agencies()
    _upgrade_users()
    _upgrade_user_agencies()
    for table in AGENCY_TABLES:
        _add_agency_column(table)
    _backfill(op.get_bind())


def downgrade() -> None:
    for table in AGENCY_TABLES:
        if not _has_table(table):
            continue
        index_name = f"ix_{table}_agency_id"
        if _has_index(table, index_name):
            op.drop_index(index_name, table_name=table)
        if _has_column(table, "agency_id"):
            op.drop_column(table, "agency_id")

    if _has_table("user_agencies"):
        op.drop_table("user_agencies")

    if _has_column("users", "can_admin_all_agencies"):
        op.drop_column("users", "can_admin_all_agencies")

    for name, *_ in AGENCY_IDENTITY_COLUMNS:
        if _has_column("agencies", name):
            op.drop_column("agencies", name)
