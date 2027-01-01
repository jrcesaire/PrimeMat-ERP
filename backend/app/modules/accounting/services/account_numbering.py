"""Nombre de chiffres des comptes : réglage de l'entreprise et renumérotation.

Un compte du plan gagne ou perd des zéros à la fin (``411000`` → ``4110000``) ; un
compte de tiers en gagne ou en perd devant son numéro (``4111001`` → ``41110001``).
Aucun montant ne change.
"""
from __future__ import annotations

from sqlalchemy import Table, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.company import Company
from app.core.services.audit_service import AuditService
from app.modules.accounting.data import (
    auxiliary_roots,
    other_partner_roots,
    to_digits,
)
from app.modules.accounting.models.account import Account
from app.modules.accounting.models.fixed_asset import FixedAsset
from app.modules.accounting.models.journal_entry import JournalEntryLine
from app.modules.accounting.models.vat_return import VATLine, VATReturn
from app.modules.accounting.services.account_service import AccountService
from app.modules.crm.models.partner import Partner
from app.modules.crm.services.auxiliary_account_service import (
    compose_account,
    max_number,
)
from app.modules.finance.models.expense import Expense, ExpenseCategory
from app.modules.finance.models.treasury import TreasuryAccount
from app.modules.payroll.models.contribution import ContributionRegister
from app.modules.payroll.models.payslip import PayslipLine
from app.modules.payroll.models.structure import PayrollRule
from app.modules.purchases.models import SupplierPayment

#: Colonnes portant un compte du plan, le plan lui-même en tête. Une nouvelle
#: colonne de ce type doit y figurer (contrôlé par les tests).
ACCOUNT_COLUMNS: tuple[tuple[Table, str], ...] = tuple(
    (model.__table__, column)
    for model, column in (
        (Account, "code"),
        (JournalEntryLine, "account_code"),
        (TreasuryAccount, "account_code"),
        (FixedAsset, "asset_account"),
        (FixedAsset, "depreciation_account"),
        (FixedAsset, "expense_account"),
        (VATReturn, "counterpart_account"),
        (VATReturn, "payment_account"),
        (VATLine, "account_code"),
        (ContributionRegister, "account_code"),
        (PayrollRule, "account_debit"),
        (PayrollRule, "account_credit"),
        (PayslipLine, "account_debit"),
        (PayslipLine, "account_credit"),
        (ExpenseCategory, "account_code"),
        (Expense, "charge_account"),
        (Expense, "treasury_account"),
        (SupplierPayment, "treasury_account"),
    )
)

PARTNER_COLUMNS = {
    "customer": "customer_account",
    "supplier": "supplier_account",
    "other": "other_account",
}


def _examples(codes: list[str]) -> str:
    return ", ".join(codes[:5]) + ("…" if len(codes) > 5 else "")


class AccountNumberingService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def change(
        self,
        company_id: int,
        account_digits: int,
        partner_digits: int,
        *,
        user_id: int | None = None,
    ) -> None:
        """Applique les nombres de chiffres demandés, sans commit.

        ``ValueError`` si deux comptes se confondraient ; rien n'est alors modifié.
        """
        # Les écritures en cours se terminent d'abord (cf. ``create_entry``).
        company = (
            await self.session.execute(
                select(Company)
                .where(Company.id == company_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
        old = (company.account_digits, company.partner_account_digits)
        new = (account_digits, partner_digits)
        if old == new:
            return
        # Requêtes sur les tables et non sur les modèles : tous les
        # établissements sont concernés, pas seulement celui de l'utilisateur.
        general = await self._general_moves(company_id, old[0], new[0])
        partners = await self._partner_moves(company_id, old[1], new[1])

        for table, column, before, after in general:
            await self.session.execute(
                update(table)
                .where(table.c.company_id == company_id, table.c[column] == before)
                .values({column: after})
            )
        table = Partner.__table__
        for partner_id, column, after in partners:
            await self.session.execute(
                update(table).where(table.c.id == partner_id).values({column: after})
            )
        company.account_digits, company.partner_account_digits = new
        await self.session.flush()
        keys = ("account_digits", "partner_account_digits")
        await AuditService(self.session).log(
            "account.renumbered", "company", company_id,
            company_id=company_id, user_id=user_id,
            old_values=dict(zip(keys, old)),
            new_values=dict(zip(keys, new)),
        )

    async def _general_moves(
        self, company_id: int, old: int, new: int
    ) -> list[tuple[Table, str, str, str]]:
        """Comptes à renuméroter. Ceux d'une autre longueur restent tels quels."""
        if old == new:
            return []
        moves: list[tuple[Table, str, str, str]] = []
        refused: set[str] = set()
        for table, column in ACCOUNT_COLUMNS:
            code = table.c[column]
            codes = await self.session.scalars(
                select(code)
                .where(table.c.company_id == company_id, func.length(code) == old)
                .distinct()
            )
            for before in codes:
                after = to_digits(before, new)
                if after == before:
                    refused.add(before)
                else:
                    moves.append((table, column, before, after))
        if refused:
            raise ValueError(
                f"Impossible de passer les comptes à {new} chiffres : des comptes ne se "
                f"terminent pas par assez de zéros ({_examples(sorted(refused))})."
            )
        targets = {after for _, _, _, after in moves}
        existing = await self.session.scalars(
            select(Account.__table__.c.code).where(
                Account.__table__.c.company_id == company_id,
                func.length(Account.__table__.c.code) == new,
            )
        )
        if clashes := sorted(targets.intersection(existing)):
            raise ValueError(
                f"Impossible de passer les comptes à {new} chiffres : ces numéros "
                f"existent déjà dans le plan ({_examples(clashes)})."
            )
        return moves

    async def _partner_moves(
        self, company_id: int, old: int, new: int
    ) -> list[tuple[int, str, str]]:
        if old == new:
            return []
        template = await AccountService(self.session).company_template(company_id)
        table = Partner.__table__
        moves: list[tuple[int, str, str]] = []
        refused: set[str] = set()
        for kind, column in PARTNER_COLUMNS.items():
            roots = (
                other_partner_roots(template)
                if kind == "other"
                else auxiliary_roots(template, kind)
            )
            rows = await self.session.execute(
                select(table.c.id, table.c[column]).where(
                    table.c.company_id == company_id,
                    func.length(table.c[column]) == old,
                )
            )
            for partner_id, account in rows.all():
                root = next((code for code in roots if account.startswith(code)), None)
                number = account[len(root):] if root else ""
                if not number.isdigit() or int(number) > max_number(root, new):
                    refused.add(account)
                    continue
                moves.append((partner_id, column, compose_account(root, int(number), new)))
        if refused:
            raise ValueError(
                f"Impossible de passer les comptes de tiers à {new} chiffres : des "
                f"numéros n'y tiennent pas ({_examples(sorted(refused))})."
            )
        return moves


__all__ = ["ACCOUNT_COLUMNS", "AccountNumberingService"]
