"""Lot 3 — listes complètes et rapides, rapports calculés par la base."""
from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import event

import app.main
from app.core.models.company import Company
from app.core.tenant import set_current_company
from app.modules.crm.models.partner import Partner
from app.modules.finance.models.expense import Expense
from app.modules.invoicing.models.invoice import Invoice, InvoiceLine
from app.modules.invoicing.services.invoice_service import InvoiceService
from app.modules.payments.models.payment import Payment
from app.modules.reporting.services.analytics import AnalyticsService
from app.modules.sales.services.order_service import OrderService
from app.modules.sales.services.quote_service import QuoteService
from tests.test_lots_1_2 import _ctx, _order, _quote, _run


def test_toutes_les_limites_sont_bornees() -> None:
    """Aucune liste n'accepte ``limit=1000000`` ni un décalage négatif."""
    unbounded = []
    for path, operations in app.main.app.openapi()["paths"].items():
        for method, operation in operations.items():
            for parameter in operation.get("parameters", []):
                schema = parameter["schema"]
                if parameter["name"] in ("limit", "page_size") and "maximum" not in schema:
                    unbounded.append(f"{method} {path} {parameter['name']}")
                if parameter["name"] == "skip" and schema.get("minimum") != 0:
                    unbounded.append(f"{method} {path} skip")
    assert unbounded == []


def test_devis_filtres_et_comptes_par_le_serveur() -> None:
    async def scenario():
        async with _ctx() as c:
            other = Partner(
                company_id=c.company_id, name="Béton Ivoire", phone="0709",
                role="client", entity_type="entreprise",
            )
            c.s.add(other)
            await c.s.commit()
            quotes = [await _quote(c, 1) for _ in range(3)]
            quotes[0].partner_id = other.id
            quotes[1].status = "confirmed"
            await c.s.commit()
            ids = [q.id for q in quotes]
            service = QuoteService(c.s)

            async def found(**filters):
                rows = await service.list_quotes(**filters)
                assert await service.count_quotes(**filters) == len(rows)
                return [q.id for q in rows]

            assert await found() == ids[::-1]
            assert await found(q="ivoire") == [ids[0]]
            assert await found(q="0709") == [ids[0]]
            assert await found(q=quotes[2].reference) == [ids[2]]
            assert await found(status="confirmed") == [ids[1]]
            page = await service.list_quotes(skip=1, limit=1)
            assert [q.id for q in page] == [ids[1]]
            assert await service.count_quotes() == 3
    _run(scenario())


def test_commandes_filtrees_avec_montant_deja_facture() -> None:
    async def scenario():
        async with _ctx() as c:
            first = (await QuoteService(c.s).confirm_quote((await _quote(c, 1)).id)).id
            second = (await _order(c, 2)).id
            invoices = InvoiceService(c.s)
            await invoices.create_from_order(first, mode="down_payment_percent", value=50)
            cancelled = await invoices.create_from_order(first, post=True)
            await invoices.cancel(cancelled.id)

            service = OrderService(c.s)
            order = (await service.list_orders(status="confirmed"))[0]
            assert order.id == first
            assert await service.count_orders(status="confirmed") == 1
            assert [o.id for o in await service.list_orders(quote_id=order.quote_id)] == [first]
            assert await service.invoiced_totals([first, second]) == {first: 590.0}
    _run(scenario())


def test_factures_d_une_commande_retrouvees_au_dela_de_la_page() -> None:
    async def scenario():
        async with _ctx() as c:
            order_id = (await QuoteService(c.s).confirm_quote((await _quote(c, 1)).id)).id
            service = InvoiceService(c.s)
            target = (await service.create_from_order(order_id)).id
            c.s.add_all([
                Invoice(
                    company_id=c.company_id, reference=f"LIBRE-{i}",
                    partner_id=c.partner_id, status="posted",
                    invoice_date=date.today(), amount_total=10, paid_amount=10,
                )
                for i in range(5)
            ])
            await c.s.commit()
            rows = await service.list_invoices(limit=2, order_id=order_id)
            assert [i.id for i in rows] == [target]
            assert await service.count_invoices(order_id=order_id) == 1
            assert await service.count_invoices(unpaid=True) == 1
            assert [i.id for i in await service.list_invoices(unpaid=True)] == [target]
    _run(scenario())


def test_rapports_en_sql_cloisonnes_et_sans_charger_les_documents() -> None:
    async def scenario():
        async with _ctx() as c:
            rival = Company(name="Autre", code="AUTRE", currency_code="XOF")
            c.s.add(rival)
            await c.s.flush()
            stranger = Partner(
                company_id=rival.id, name="Client rival", role="client",
                entity_type="entreprise",
            )
            c.s.add(stranger)
            await c.s.flush()
            today = date.today()

            def invoice(ref, total, paid, status, company_id, partner_id):
                return Invoice(
                    company_id=company_id, reference=ref, partner_id=partner_id,
                    status=status, invoice_date=today, amount_total=total,
                    paid_amount=paid,
                    lines=[InvoiceLine(
                        company_id=company_id, description=ref, quantity=2,
                        unit_price=total / 2, subtotal=total)],
                )

            own = (c.company_id, c.partner_id)
            c.s.add_all([
                invoice("A", 100, 0, "posted", *own),
                invoice("B", 60, 20, "partially_paid", *own),
                invoice("C", 40, 40, "paid", *own),
                invoice("D", 500, 0, "draft", *own),
                invoice("Z", 9000, 0, "posted", rival.id, stranger.id),
                Payment(company_id=c.company_id, reference="P1", direction="in",
                        amount=60, payment_date=today, status="paid", method="cash"),
                Payment(company_id=rival.id, reference="P9", direction="in",
                        amount=9000, payment_date=today, status="paid", method="cash"),
                Expense(company_id=c.company_id, reference="E1", label="x",
                        category="general", amount=15, expense_date=today),
            ])
            await c.s.commit()
            set_current_company(c.company_id)

            loaded: list[object] = []
            listener = lambda target, _context: loaded.append(target)  # noqa: E731
            c.s.expunge_all()
            event.listen(Invoice, "load", listener)
            try:
                reports = AnalyticsService(c.s)
                kpis = await reports.kpis()
                assert kpis["total_invoiced"] == 200
                assert kpis["outstanding"] == 140
                assert kpis["outstanding_count"] == 2
                assert kpis["total_collected"] == 60
                assert kpis["cash_flow"] == 45
                assert (await reports.sales_trend(1)) == [{
                    "month": f"{today:%Y-%m}", "invoiced": 200.0,
                    "collected": 60.0, "expenses": 15.0}]
                assert [p["product"] for p in await reports.top_products()] == ["A", "B", "C"]
                assert [p["partner"] for p in await reports.top_partners()] == ["Client"]
                assert {s["status"]: s["amount"] for s in await reports.invoice_status()} == {
                    "draft": 500, "posted": 100, "partially_paid": 60, "paid": 40}
                assert (await reports.payments_by_method())[0]["amount"] == 60
            finally:
                event.remove(Invoice, "load", listener)
            assert loaded == []
    _run(scenario())


@pytest.mark.parametrize("name", ["users", "user_links"])
def test_un_site_ne_charge_pas_ses_utilisateurs_d_office(name: str) -> None:
    from app.core.models.company import Agency

    assert getattr(Agency, name).property.lazy == "select"


def test_paiement_et_depense_lus_par_identifiant_dans_leur_entreprise() -> None:
    async def scenario():
        from app.modules.finance.services.expense_service import ExpenseService
        from app.modules.payments.services.payment_service import PaymentService

        async with _ctx() as c:
            payment = Payment(
                company_id=c.company_id, reference="P1", direction="in",
                amount=60, payment_date=date.today(), status="paid", method="cash")
            expense = Expense(
                company_id=c.company_id, reference="E1", label="x",
                category="general", amount=15, expense_date=date.today())
            c.s.add_all([payment, expense])
            await c.s.commit()
            ids = payment.id, expense.id
            assert (await PaymentService(c.s).find_payment(ids[0])).reference == "P1"
            assert (await ExpenseService(c.s, c.company_id).get_expense(ids[1])).reference == "E1"
            c.s.expunge_all()
            set_current_company(c.company_id + 1)
            assert await PaymentService(c.s).find_payment(ids[0]) is None
            assert await ExpenseService(c.s, c.company_id + 1).get_expense(ids[1]) is None
    _run(scenario())
