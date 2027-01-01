"""Dépenses liées aux comptes, et retrait des anciens comptes courts.

1. Les écritures passées sur les comptes de 2 à 4 chiffres de l'ancien plan
   rejoignent le compte à six chiffres **de même sens** ; les comptes courts
   sont ensuite supprimés. Un compte utilisé dont l'équivalent n'est pas sûr est
   conservé et signalé : il n'est jamais renuméroté au hasard.
2. Les dépenses portent leur compte de charge, leur compte payeur et leur état.

Revision ID: expense_accounts_20270101
Revises: document_history_20261228
"""
from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "expense_accounts_20270101"
down_revision = "document_history_20261228"
branch_labels = None
depends_on = None

logger = logging.getLogger("alembic.runtime.migration")

#: Comptes qu'employait l'ancienne version → compte actuel de même sens. Le
#: numéro complété par des zéros serait parfois faux : 531 était la caisse, 621
#: les locations, 623 l'entretien…
RENUMBERED = {
    "401": "401000", "411": "411000", "4431": "443100", "4452": "445200",
    "511": "521000", "521": "521000", "531": "571000",
    "601": "601000", "6021": "602000", "6042": "604200", "6051": "605100",
    "6052": "605200", "6053": "605300", "6055": "605500",
    "612": "612000", "621": "622000", "623": "624000", "6233": "624300",
    "624": "625000", "625": "626000", "626": "627000", "6271": "628100",
    "6288": "631800", "6293": "632400", "6298": "658800", "6318": "641800",
    "6411": "661100", "701": "701000", "709": "701900",
}

#: Colonnes qui portent un compte.
ACCOUNT_COLUMNS = (
    ("journal_entry_lines", "account_code"),
    ("treasury_accounts", "account_code"),
    ("fixed_assets", "asset_account"),
    ("fixed_assets", "depreciation_account"),
    ("fixed_assets", "expense_account"),
    ("vat_returns", "counterpart_account"),
    ("vat_returns", "payment_account"),
    ("vat_lines", "account_code"),
    ("supplier_payments", "treasury_account"),
    ("contribution_registers", "account_code"),
    ("payroll_rules", "account_debit"),
    ("payroll_rules", "account_credit"),
    ("payslip_lines", "account_debit"),
    ("payslip_lines", "account_credit"),
)

#: Anciennes catégories sans équivalent sûr : seul leur nom devient lisible.
CATEGORY_NAMES = {
    "utilities": "Eau / Électricité",
    "salaires": "Salaires",
    "achats": "Achats",
}


def _plain(text: str) -> str:
    """Libellé comparable : sans accent, casse ni ponctuation."""
    ascii_text = unicodedata.normalize("NFD", text or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", ascii_text.lower()).strip()


def _columns(connection: sa.Connection) -> list[tuple[str, str]]:
    """Colonnes présentes : certains modules peuvent manquer à la base."""
    inspector = sa.inspect(connection)
    tables = set(inspector.get_table_names())
    return [
        (table, column)
        for table, column in ACCOUNT_COLUMNS
        if table in tables
        and {column, "company_id"} <= {c["name"] for c in inspector.get_columns(table)}
    ]


def _retire_short_accounts(connection: sa.Connection) -> None:
    columns = _columns(connection)
    companies = connection.execute(
        sa.text("SELECT DISTINCT company_id FROM accounts WHERE LENGTH(code) < 6")
    ).scalars().all()
    for company_id in companies:
        scope = {"company": company_id}
        names = {
            code: name
            for code, name in connection.execute(
                sa.text("SELECT code, name FROM accounts WHERE company_id = :company"), scope
            ).all()
        }
        used: set[str] = set()
        for table, column in columns:
            used.update(
                connection.execute(
                    sa.text(
                        f"SELECT DISTINCT {column} FROM {table} "  # noqa: S608
                        f"WHERE company_id = :company AND LENGTH({column}) BETWEEN 1 AND 5"
                    ),
                    scope,
                ).scalars()
            )
        moved: dict[str, str] = {}
        kept: list[str] = []
        for code in sorted(used):
            target = RENUMBERED.get(code)
            padded = code.ljust(6, "0")
            if (
                target is None
                and code in names
                and _plain(names[code]) == _plain(names.get(padded, ""))
            ):
                target = padded
            if target in names:
                moved[code] = target
            else:
                kept.append(code)

        lines = 0
        for old, new in moved.items():
            for table, column in columns:
                result = connection.execute(
                    sa.text(
                        f"UPDATE {table} SET {column} = :new "  # noqa: S608
                        f"WHERE company_id = :company AND {column} = :old"
                    ),
                    {**scope, "new": new, "old": old},
                )
                if table == "journal_entry_lines":
                    lines += result.rowcount

        accounts = sa.table(
            "accounts", sa.column("company_id", sa.Integer), sa.column("code", sa.String)
        )
        target = sa.and_(
            accounts.c.company_id == company_id, sa.func.length(accounts.c.code) < 6
        )
        if kept:
            target = sa.and_(target, accounts.c.code.not_in(kept))
            logger.warning(
                "Entreprise %s : comptes courts utilisés et conservés, à reclasser "
                "par un comptable : %s", company_id, ", ".join(kept),
            )
        removed = connection.execute(sa.delete(accounts).where(target)).rowcount
        logger.info(
            "Entreprise %s : %s comptes courts supprimés, %s lignes d'écriture "
            "renumérotées (%s)", company_id, removed, lines,
            ", ".join(f"{old} → {new}" for old, new in moved.items()) or "aucune",
        )
        if not moved and not removed:
            continue
        # Le journal d'audit garde la correspondance appliquée aux écritures.
        audit = sa.table(
            "audit_logs",
            sa.column("company_id", sa.Integer), sa.column("user_name", sa.String),
            sa.column("action", sa.String), sa.column("entity_type", sa.String),
            sa.column("new_values", sa.JSON), sa.column("created_at", sa.DateTime),
        )
        connection.execute(
            sa.insert(audit).values(
                company_id=company_id, user_name="Mise à jour du logiciel",
                action="account.renumbered", entity_type="account",
                new_values={
                    "moved": moved, "kept": kept, "lines": lines, "removed": removed,
                },
                created_at=datetime.utcnow(),
            )
        )


def _complete_expenses(connection: sa.Connection) -> None:
    """Reprend les comptes réellement utilisés par chaque écriture de dépense."""
    for name, condition in (
        ("charge_account", "l.debit > 0"), ("treasury_account", "l.credit > 0")
    ):
        connection.execute(
            sa.text(
                f"UPDATE expenses SET {name} = ("  # noqa: S608
                "SELECT MIN(l.account_code) FROM journal_entry_lines l "
                "JOIN journal_entries e ON e.id = l.entry_id "
                "WHERE e.source_type = 'expense' AND e.source_id = expenses.id "
                f"AND e.company_id = expenses.company_id AND {condition} "
                "AND e.reversal_of_id IS NULL "
                "AND NOT EXISTS (SELECT 1 FROM journal_entries r WHERE r.reversal_of_id = e.id))"
            )
        )
    connection.execute(sa.text("UPDATE expenses SET paid_on = expense_date"))
    for old, new in CATEGORY_NAMES.items():
        connection.execute(
            sa.text("UPDATE expenses SET category = :new WHERE category = :old"),
            {"new": new, "old": old},
        )


def upgrade() -> None:
    connection = op.get_bind()
    _retire_short_accounts(connection)

    op.create_table(
        "expense_categories",
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("group_name", sa.String(80), nullable=False),
        sa.Column("account_code", sa.String(10), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("company_id", "name", name="uq_expense_category_company_name"),
    )
    op.create_index(
        "ix_expense_categories_company_id", "expense_categories", ["company_id"]
    )

    with op.batch_alter_table("expenses") as batch:
        batch.alter_column(
            "category", existing_type=sa.String(50), type_=sa.String(80),
            existing_nullable=False,
        )
        batch.add_column(
            sa.Column("status", sa.String(20), nullable=False, server_default="posted")
        )
        batch.add_column(sa.Column("category_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("charge_account", sa.String(10), nullable=True))
        batch.add_column(
            sa.Column("tax_amount", sa.Numeric(14, 4), nullable=False, server_default="0")
        )
        batch.add_column(
            sa.Column("on_credit", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch.add_column(sa.Column("paid_on", sa.Date(), nullable=True))
        batch.add_column(sa.Column("treasury_account", sa.String(10), nullable=True))
        batch.add_column(sa.Column("piece_number", sa.String(60), nullable=True))
        batch.add_column(sa.Column("attachment_key", sa.String(200), nullable=True))
        batch.add_column(sa.Column("attachment_name", sa.String(200), nullable=True))
        batch.add_column(sa.Column("approved_by_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("approved_at", sa.DateTime(), nullable=True))
        batch.create_foreign_key(
            "fk_expenses_category", "expense_categories", ["category_id"], ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_expenses_approved_by", "users", ["approved_by_id"], ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_expenses_status", ["status"])
    _complete_expenses(connection)


def downgrade() -> None:
    """Retire les colonnes de dépenses.

    Les comptes courts ne reviennent pas : leurs écritures sont au bon compte. La
    correspondance appliquée reste dans le journal d'audit.
    """
    with op.batch_alter_table("expenses") as batch:
        batch.drop_index("ix_expenses_status")
        batch.drop_constraint("fk_expenses_approved_by", type_="foreignkey")
        batch.drop_constraint("fk_expenses_category", type_="foreignkey")
        for column in (
            "approved_at", "approved_by_id", "attachment_name", "attachment_key",
            "piece_number", "treasury_account", "paid_on", "on_credit", "tax_amount",
            "charge_account", "category_id", "status",
        ):
            batch.drop_column(column)
        batch.alter_column(
            "category", existing_type=sa.String(80), type_=sa.String(50),
            existing_nullable=False,
        )
    op.drop_index("ix_expense_categories_company_id", table_name="expense_categories")
    op.drop_table("expense_categories")
