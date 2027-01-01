"""Dépenses : bon compte, écriture équilibrée, corrections sans effacement."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.core.models.company import Company
from app.core.services import document_history
from app.core.services.setting_service import _CACHE
from app.core.storage.local import LocalStorage
from app.modules.accounting.models.fiscal_year import FiscalYear
from app.modules.accounting.models.journal_entry import JournalEntry
from app.modules.accounting.services.account_service import AccountService
from app.modules.accounting.services.posting_service import PostingService
from app.modules.finance.data import DEFAULT_CATEGORIES, reserved_module
from app.modules.finance.models.expense import Expense
from app.modules.finance.models.treasury import TreasuryAccount
from app.modules.finance.schemas import (
    ExpenseCategoryWrite,
    ExpenseSettle,
    ExpenseWrite,
)
from app.modules.finance.services import expense_service as module
from app.modules.finance.services.expense_category_service import (
    ExpenseCategoryService,
)
from app.modules.finance.services.expense_service import ExpenseService
from app.modules.reporting.services.analytics import AnalyticsService
from tests.test_lots_1_2 import _ctx, _run


@asynccontextmanager
async def _expenses():
    _CACHE.clear()
    async with _ctx() as c:
        c.categories = ExpenseCategoryService(c.s, c.company_id)
        c.expenses = ExpenseService(c.s, c.company_id)
        c.ids = {row.name: row.id for row in await c.categories.categories()}

        def write(category="Carburant", amount=1000, **extra):
            return ExpenseWrite(
                label="Plein", category_id=c.ids[category], amount=amount, **extra
            )

        c.write = write
        yield c
    _CACHE.clear()


async def _balances(c) -> dict[str, float]:
    """Solde débiteur de chaque compte ; lève si une écriture est déséquilibrée."""
    totals: dict[str, float] = {}
    for entry in (await c.s.execute(select(JournalEntry))).scalars().unique():
        assert round(sum(float(li.debit) - float(li.credit) for li in entry.lines), 2) == 0
        for line in entry.lines:
            totals[line.account_code] = round(
                totals.get(line.account_code, 0) + float(line.debit) - float(line.credit), 2
            )
    return {code: value for code, value in totals.items() if value}


@pytest.mark.parametrize("chart", ["SYSCOHADA", "SYCEBNL"])
def test_chaque_categorie_a_un_compte_admis(chart):
    async def scenario():
        _CACHE.clear()
        async with _ctx() as c:
            company = await c.s.get(Company, c.company_id)
            company.chart_of_accounts = chart
            await c.s.commit()
            service = ExpenseCategoryService(c.s, c.company_id)
            rows = await service.categories()
            allowed = {row.code for row in await service.charge_accounts()}
            assert all(row.account_code in allowed for row in rows)
            if chart == "SYSCOHADA":
                assert [(r.group_name, r.name, r.account_code) for r in rows] == (
                    DEFAULT_CATEGORIES
                )
            else:
                assert len(rows) > 20
            # Chaque catégorie débite exactement son compte.
            for row in rows:
                expense = await ExpenseService(c.s, c.company_id).create_expense(
                    ExpenseWrite(label=row.name, category_id=row.id, amount=100)
                )
                entry = await PostingService(c.s).find_by_source(
                    c.company_id, "expense", expense.id
                )
                assert entry.lines[0].account_code == row.account_code
                assert float(entry.total_debit) == float(entry.total_credit) == 100
    _run(scenario())


def test_comptes_refuses_pour_une_categorie():
    async def scenario():
        async with _expenses() as c:
            for code in ("661100", "601100", "521000", "999999", "605000"):
                with pytest.raises(ValueError):
                    await c.categories.create(
                        ExpenseCategoryWrite(name="Essai", account_code=code)
                    )
            with pytest.raises(ValueError, match="déjà ce nom"):
                await c.categories.create(
                    ExpenseCategoryWrite(name="Carburant", account_code="605300")
                )
            assert reserved_module("661100") == "Paie"
    _run(scenario())


def test_changer_une_categorie_ne_change_pas_le_passe():
    async def scenario():
        async with _expenses() as c:
            expense = await c.expenses.create_expense(c.write())
            category = await c.categories.get(c.ids["Carburant"])
            await c.categories.update(
                category,
                ExpenseCategoryWrite(name="Essence", account_code="605600", is_active=True),
            )
            loaded = await c.expenses.get_expense(expense.id)
            assert (loaded.category, loaded.charge_account) == ("Carburant", "605300")
            assert loaded.account_mismatch
            assert (await _balances(c))["605300"] == 1000
            with pytest.raises(ValueError, match="déjà servi"):
                await c.categories.delete(category)
            unused = await c.categories.get(c.ids["Dons"])
            await c.categories.delete(unused)
            assert await c.categories.get(c.ids["Dons"]) is None
    _run(scenario())


def test_compte_payeur_reel():
    async def scenario():
        async with _expenses() as c:
            accounts = [
                TreasuryAccount(
                    company_id=c.company_id, code=code, name=code, account_code=account
                )
                for code, account in (("CAI2", "571100"), ("BQ", "521100"), ("OM", "552000"))
            ]
            c.s.add_all(accounts)
            await c.s.commit()
            till, bank, _ = (row.id for row in accounts)
            await c.expenses.create_expense(c.write(treasury_account_id=till))
            await c.expenses.create_expense(
                c.write(payment_method="bank", treasury_account_id=bank)
            )
            await c.expenses.create_expense(c.write(payment_method="mobile_money"))
            assert await _balances(c) == {
                "605300": 3000, "571100": -1000, "521100": -1000, "552000": -1000,
            }
            with pytest.raises(ValueError, match="ne correspond pas"):
                await c.expenses.create_expense(c.write(treasury_account_id=bank))
    _run(scenario())


def test_depense_a_credit_puis_reglee():
    async def scenario():
        async with _expenses() as c:
            with pytest.raises(ValueError, match="fournisseur"):
                await c.expenses.create_expense(c.write(payment_method="credit"))
            expense = await c.expenses.create_expense(
                c.write(payment_method="credit", supplier_id=c.partner_id)
            )
            # Un refus annule la transaction : la dépense est ensuite relue.
            expense_id = expense.id
            assert await _balances(c) == {"605300": 1000, "401000": -1000}
            await c.expenses.settle(expense, ExpenseSettle(payment_method="mobile_money"))
            assert await _balances(c) == {"605300": 1000, "552000": -1000}
            with pytest.raises(ValueError, match="rien à régler"):
                await c.expenses.settle(expense, ExpenseSettle())
            expense = await c.expenses.get_expense(expense_id)
            with pytest.raises(ValueError, match="règlement"):
                await c.expenses.update_expense(expense, c.write(amount=5))
            expense = await c.expenses.get_expense(expense_id)
            await c.expenses.cancel_settlement(expense)
            assert await _balances(c) == {"605300": 1000, "401000": -1000}
            await c.expenses.settle(expense, ExpenseSettle())
            await c.expenses.cancel(expense, "Doublon")
            assert await _balances(c) == {}
    _run(scenario())


def test_correction_et_annulation_sans_effacement():
    async def scenario():
        async with _expenses() as c:
            expense = await c.expenses.create_expense(c.write())
            await c.expenses.update_expense(expense, c.write("Téléphone", 2500))
            assert await _balances(c) == {"628100": 2500, "571000": -2500}
            assert len(await c.expenses.entries(expense)) == 3
            # Une note ne touche pas à la comptabilité.
            await c.expenses.update_expense(
                expense, c.write("Téléphone", 2500, notes="Ligne du dépôt")
            )
            assert len(await c.expenses.entries(expense)) == 3
            await c.expenses.cancel(expense, "Saisie en double")
            assert await _balances(c) == {}
            assert await c.s.get(Expense, expense.id) is not None
            assert await PostingService(c.s).post_expense(expense) is None
            history = await document_history.read_history(c.s, "expense", expense)
            assert [entry["event"] for entry in history["entries"]] == [
                "cancelled", "updated", "created",
            ]
            changed = {change["label"] for change in history["entries"][1]["changes"]}
            assert changed >= {"Catégorie", "Compte de charge", "Total", "Notes internes"}
            with pytest.raises(ValueError, match="annulée"):
                await c.expenses.update_expense(expense, c.write())
    _run(scenario())


def test_tva_selon_le_regime():
    async def scenario():
        async with _expenses() as c:
            company = await c.s.get(Company, c.company_id)
            company.tax_regime = "TEE"
            await c.s.commit()
            assert not await c.expenses.vat_allowed()
            with pytest.raises(ValueError, match="régime fiscal"):
                await c.expenses.create_expense(c.write(amount=1180, tax_amount=180))
            company = await c.s.get(Company, c.company_id)
            company.tax_regime = "RNI"
            await c.s.commit()
            await c.expenses.create_expense(c.write(amount=1180, tax_amount=180))
            assert await _balances(c) == {
                "605300": 1000, "445200": 180, "571000": -1180,
            }
    _run(scenario())


def test_accord_d_un_responsable_desactive_par_defaut():
    async def scenario():
        async with _expenses() as c:
            expense = await c.expenses.create_expense(
                c.write(amount=9_000_000), can_approve=False
            )
            assert expense.status == "posted"
            await c.expenses.cancel(expense)

            await c.expenses.set_approval_threshold(50_000)
            small = await c.expenses.create_expense(c.write(amount=50_000), can_approve=False)
            boss = await c.expenses.create_expense(c.write(amount=60_000), can_approve=True)
            waiting = await c.expenses.create_expense(c.write(amount=70_000), can_approve=False)
            assert [small.status, boss.status, waiting.status] == [
                "posted", "posted", "pending",
            ]
            assert (await _balances(c))["605300"] == 110_000
            spent = await AnalyticsService(c.s).expenses_by_category()
            assert spent == [{"category": "Carburant", "amount": 110_000.0, "count": 2}]
            await c.expenses.approve(waiting, user_id=None)
            assert (await _balances(c))["605300"] == 180_000
            # Une correction au-delà du seuil attend de nouveau un accord.
            await c.expenses.update_expense(
                small, c.write(amount=80_000), can_approve=False
            )
            assert small.status == "pending"
            assert (await _balances(c))["605300"] == 130_000
    _run(scenario())


def test_exercice_cloture():
    async def scenario():
        async with _expenses() as c:
            last_year = date.today().year - 1
            day = date(last_year, 6, 1)
            expense = await c.expenses.create_expense(c.write(expense_date=day))
            c.s.add(FiscalYear(
                company_id=c.company_id, name=str(last_year), status="closed",
                start_date=date(last_year, 1, 1), end_date=date(last_year, 12, 31),
            ))
            await c.s.commit()
            expense_id = expense.id
            with pytest.raises(ValueError):
                await c.expenses.create_expense(c.write(expense_date=day))
            count = len((await c.s.execute(select(Expense.id))).all())
            assert count == 1
            # La correction s'inscrit dans la période ouverte.
            expense = await c.expenses.get_expense(expense_id)
            await c.expenses.cancel(expense)
            entries = await c.expenses.entries(expense)
            assert entries[-1]["entry_date"] > date(last_year, 12, 31)
            assert await _balances(c) == {}
    _run(scenario())


def test_apercu_fidele_et_sans_trace():
    async def scenario():
        async with _expenses() as c:
            data = c.write("Loyer de bâtiment", 300_000)
            preview = await c.expenses.preview(data)
            assert (await c.s.execute(select(Expense.id))).all() == []
            expense = await c.expenses.create_expense(data)
            entry = (await c.expenses.entries(expense))[0]
            assert preview["journal_code"] == entry["journal_code"] == "CAI"
            keys = ("account_code", "account_name", "debit", "credit")
            assert [[li[k] for k in keys] for li in preview["lines"]] == [
                [li[k] for k in keys] for li in entry["lines"]
            ]
    _run(scenario())


def test_justificatif(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "storage", LocalStorage(str(tmp_path)))

    def files():
        return [path for path in tmp_path.rglob("*") if path.is_file()]

    async def scenario():
        async with _expenses() as c:
            expense = await c.expenses.create_expense(c.write())
            for raw in (b"", b"<svg onload=alert(1)>", b"MZ\x90"):
                with pytest.raises(ValueError):
                    await c.expenses.attach(expense, raw, "recu.pdf")
            await c.expenses.attach(expense, b"%PDF-1.7 a", "../../recu.pdf")
            assert expense.attachment_name == "recu.pdf"
            assert await c.expenses.read_attachment(expense) == (
                b"%PDF-1.7 a", "application/pdf",
            )
            await c.expenses.attach(expense, b"\xff\xd8\xff b", "photo.jpg")
            assert len(files()) == 1
            await c.expenses.detach(expense)
            assert files() == [] and expense.attachment_name is None
    _run(scenario())


def test_reglement_anterieur_refuse():
    async def scenario():
        async with _expenses() as c:
            today = date.today()
            expense = await c.expenses.create_expense(
                c.write(payment_method="credit", supplier_id=c.partner_id, expense_date=today)
            )
            with pytest.raises(ValueError, match="précéder"):
                await c.expenses.settle(
                    expense, ExpenseSettle(paid_on=today - timedelta(days=1))
                )
    _run(scenario())


def test_cloisonnement_entre_entreprises():
    async def scenario():
        async with _expenses() as c:
            expense = await c.expenses.create_expense(c.write())
            other = ExpenseService(c.s, c.company_id + 1)
            assert await other.get_expense(expense.id) is None
            assert await ExpenseCategoryService(c.s, c.company_id + 1).get(
                c.ids["Carburant"]
            ) is None
            await AccountService(c.s).ensure_seeded(c.company_id)
    _run(scenario())
