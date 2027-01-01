"""Nombre de chiffres des comptes : réglable, sans perte ni montant modifié."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import func, select, update

import app.main  # noqa: F401 — enregistre tous les modèles
from app.core.database import Base
from app.core.models.audit_log import AuditLog
from app.core.models.company import Company
from app.modules.accounting.models.account import Account
from app.modules.accounting.models.journal_entry import JournalEntry, JournalEntryLine
from app.modules.accounting.schemas import JournalEntryCreate, JournalEntryLineCreate
from app.modules.accounting.schemas.fixed_asset import FixedAssetCreate
from app.modules.accounting.services.account_numbering import (
    ACCOUNT_COLUMNS,
    AccountNumberingService,
)
from app.modules.accounting.services.account_service import AccountService
from app.modules.accounting.services.depreciation_service import DepreciationService
from app.modules.accounting.services.financial_service import FinancialService
from app.modules.accounting.services.journal_service import LedgerService
from app.modules.accounting.services.posting_service import PostingService
from app.modules.crm.models.partner import Partner
from app.modules.crm.schemas import PartnerCreate
from app.modules.crm.services.auxiliary_account_service import AuxiliaryAccountService
from app.modules.crm.services.crm_service import CrmService
from app.modules.finance.models.expense import ExpenseCategory
from tests.test_expense_accounting import _balances, _expenses
from tests.test_lots_1_2 import _ctx, _posted_invoice, _run


async def _change(c, general, partner):
    await AccountNumberingService(c.s).change(c.company_id, general, partner)
    await c.s.commit()
    c.s.expunge_all()


async def _codes(c, column) -> set[str]:
    return set((await c.s.scalars(select(column).distinct())).all()) - {None}


def test_toutes_les_colonnes_de_compte_sont_couvertes() -> None:
    """Une colonne oubliée garderait d'anciens numéros."""
    names = {
        "account_code", "account_debit", "account_credit", "charge_account",
        "treasury_account", "asset_account", "depreciation_account",
        "expense_account", "counterpart_account", "payment_account",
    }
    found = {
        (table.name, column.name)
        for table in Base.metadata.tables.values()
        for column in table.columns
        if column.name in names
    }
    assert found | {("accounts", "code")} == {(t.name, c) for t, c in ACCOUNT_COLUMNS}


@pytest.mark.parametrize("digits", [7, 10])
def test_aller_retour_sans_changer_un_montant(digits) -> None:
    async def scenario():
        async with _expenses() as c:
            await _posted_invoice(c, date.today())
            await c.expenses.create_expense(c.write(tax_amount=100))
            await CrmService(c.s).create_partner(
                PartnerCreate(name="Régulier", customer_account="4111012"),
                company_id=c.company_id,
            )
            before = await _balances(c)
            codes = await _codes(c, Account.code)

            await _change(c, digits, 8)
            zeros = "0" * (digits - 6)
            assert await _balances(c) == {k + zeros: v for k, v in before.items()}
            assert await _codes(c, Account.code) == {code + zeros for code in codes}
            assert {len(x) for x in await _codes(c, ExpenseCategory.account_code)} == {digits}
            assert await _codes(c, Partner.customer_account) == {"41110012"}
            # Le plan n'est pas chargé une seconde fois.
            assert await AccountService(c.s).ensure_seeded(c.company_id) == 0
            assert await AccountService(c.s).seed_ohada_chart(c.company_id) == 0
            assert await c.s.scalar(
                select(func.count()).select_from(AuditLog)
                .where(AuditLog.action == "account.renumbered")) == 1

            await _change(c, 6, 7)
            assert await _balances(c) == before
            assert await _codes(c, Account.code) == codes
            assert await _codes(c, Partner.customer_account) == {"4111012"}
    _run(scenario())


def test_les_nouvelles_pieces_suivent_le_reglage() -> None:
    async def scenario():
        async with _expenses() as c:
            await _change(c, 8, 8)
            await _posted_invoice(c, date.today())
            await c.expenses.create_expense(c.write(tax_amount=100))
            assert {len(x) for x in await _codes(c, JournalEntryLine.account_code)} == {8}
            assert len(await c.categories.charge_accounts()) > 50
            proposal = await AuxiliaryAccountService(c.s).suggest(c.company_id, "customer")
            assert (proposal["length"], proposal["account"]) == (8, "41110001")
            await AccountService(c.s).seed_default_journals(c.company_id)
            asset = await DepreciationService(c.s).create_asset(c.company_id, FixedAssetCreate(
                code="V1", name="Camion", asset_account="245", expense_account="681000",
                acquisition_date=date(2026, 1, 1), acquisition_cost=1000, useful_life_years=5))
            assert (asset.asset_account, asset.depreciation_account, asset.expense_account) == (
                "24500000", "28400000", "68100000")
            book = await FinancialService(c.s).general_ledger(c.company_id, "411000")
            assert book["account_code"] == "41100000" and book["movements"]
    _run(scenario())


def test_ecriture_annulee_apres_le_changement() -> None:
    async def scenario():
        async with _expenses() as c:
            await c.expenses.create_expense(c.write())
            await _change(c, 7, 7)
            entry = (await c.s.scalars(select(JournalEntry))).unique().one()
            await c.s.refresh(entry, ["lines"])
            await LedgerService(c.s).reverse_entry(entry)
            assert await _balances(c) == {}
    _run(scenario())


def test_saisie_a_l_ancien_format_completee() -> None:
    async def scenario():
        async with _ctx() as c:
            await AccountService(c.s).seed_ohada_chart(c.company_id)
            await _change(c, 7, 7)
            data = JournalEntryCreate(
                entry_date=date(2026, 5, 1), journal_code="OD", description="x",
                lines=[JournalEntryLineCreate(account_code="571000", debit=5, credit=0),
                       JournalEntryLineCreate(account_code="521", debit=0, credit=5)])
            entry = await LedgerService(c.s).create_entry(c.company_id, data)
            assert [line.account_code for line in entry.lines] == ["5710000", "5210000"]
            data.lines[0].account_code = "999999"
            with pytest.raises(ValueError, match="Compte inconnu : 999999"):
                await LedgerService(c.s).create_entry(c.company_id, data)
            assert await PostingService(c.s).account_code(c.company_id, "cash") == "5710000"
    _run(scenario())


def test_refus_sans_rien_modifier() -> None:
    async def scenario():
        async with _ctx() as c:
            accounts = AccountService(c.s)
            await accounts.seed_ohada_chart(c.company_id)
            await _change(c, 7, 8)
            await CrmService(c.s).create_partner(
                PartnerCreate(name="N° 1000", customer_account="41111000"),
                company_id=c.company_id)
            with pytest.raises(ValueError, match="41111000"):
                await _change(c, 7, 7)
            await c.s.rollback()
            # Un compte subdivisé jusqu'au dernier chiffre ne se raccourcit pas.
            await c.s.execute(update(Account).where(Account.code == "6053000")
                              .values(code="6053001"))
            await c.s.commit()
            with pytest.raises(ValueError, match="6053001"):
                await _change(c, 6, 8)
            await c.s.rollback()
            assert await accounts.digits(c.company_id) == (7, 8)
            assert {len(x) for x in await _codes(c, Account.code)} == {7}
    _run(scenario())


def test_numero_deja_pris_et_autre_entreprise_intacte() -> None:
    async def scenario():
        async with _ctx() as c:
            accounts = AccountService(c.s)
            await accounts.seed_ohada_chart(c.company_id)
            other = Company(name="B", code="B", currency_code="XOF")
            c.s.add(other)
            await c.s.flush()
            other_id = other.id
            for company_id, code in ((other_id, "411000"), (c.company_id, "4110000")):
                c.s.add(Account(company_id=company_id, code=code, name="x", class_no="4",
                                account_type="asset"))
            await c.s.commit()
            with pytest.raises(ValueError, match="4110000"):
                await _change(c, 7, 7)
            await c.s.rollback()
            await _change(c, 8, 7)
            table = Account.__table__
            assert (await c.s.scalars(
                select(table.c.code).where(table.c.company_id == other_id))).all() == ["411000"]
    _run(scenario())
