"""Corrections du superadministrateur, sur toute la chaîne d'effets."""
from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import func, insert, select
from tests.test_lots_1_2 import (
    _balances,
    _ctx,
    _level,
    _order,
    _quote,
    _receptions,
    _run,
    _sale,
)
from tests.test_quote_online import _http

from app.core.database import Base
from app.core.dependencies.auth import get_current_active_user, get_current_company_id
from app.core.models.audit_log import AuditLog
from app.core.models.company import Agency
from app.core.services.superadmin_correction import SPECS
from app.core.tenant import set_current_agency, set_current_company
from app.main import app
from app.modules.accounting.models.fiscal_year import FiscalYear
from app.modules.accounting.models.journal_entry import JournalEntry
from app.modules.invoicing.models.invoice import Invoice
from app.modules.invoicing.services.invoice_service import InvoiceService
from app.modules.payments.models.payment import Payment
from app.modules.payments.schemas import PaymentCreate
from app.modules.payments.services.payment_service import PaymentService
from app.modules.sales.models.order import SalesOrder
from app.modules.sales.models.quote import Quote
from app.modules.sales.services.order_service import OrderService
from app.modules.sales.services.pos_service import PosService
from app.modules.stock.models.inventory import StockMovement


@asynccontextmanager
async def _admin(superuser: bool = True, stock: float = 100):
    async with _ctx(stock=stock) as c, _http(c) as http:
        c.here = Agency(company_id=c.company_id, name="ICI", code="ICI")
        c.there = Agency(company_id=c.company_id, name="LABAS", code="LABAS")
        c.s.add_all([c.here, c.there])
        await c.s.commit()
        user = SimpleNamespace(
            id=None, company_id=c.company_id, is_superuser=superuser, is_active=True,
            user_roles=[],
        )
        here = c.here.id

        async def current():
            set_current_company(None if superuser else c.company_id)
            set_current_agency(here)
            return user

        company_id = c.company_id
        app.dependency_overrides[get_current_active_user] = current
        app.dependency_overrides[get_current_company_id] = lambda: company_id

        async def fix(kind, record_id, action="delete", path="", **body):
            response = await http.post(
                f"/core/corrections/{kind}/{record_id}{path}", json={"action": action, **body})
            c.s.expire_all()
            return response

        c.fix = fix
        c.http = http
        try:
            yield c
        finally:
            app.dependency_overrides.pop(get_current_active_user)
            app.dependency_overrides.pop(get_current_company_id)


async def _count(c, model) -> int:
    return await c.s.scalar(select(func.count(model.id)).execution_options(
        include_all_agencies=True, include_all_tenants=True))


async def _invoice(c, paid: float = 0):
    order = await _order(c, 10)
    await OrderService(c.s).confirm_order(order.id)
    invoice = await InvoiceService(c.s).create_from_order(order.id, post=True)
    payment = None
    if paid:
        payment = await PaymentService(c.s).create_payment(PaymentCreate(
            partner_id=c.partner_id, invoice_id=invoice.id, amount=paid))
    return order, invoice, payment


def _zero(balances) -> bool:
    return all(abs(value) < 0.01 for value in balances.values())


def test_reserve_au_superadministrateur():
    async def scenario():
        async with _admin(superuser=False) as c:
            quote = await _quote(c)
            assert (await c.fix("quote", quote.id)).status_code == 403
            assert (await c.http.get("/core/corrections/quote")).status_code == 403
            assert (await c.http.get("/core/corrections/log")).status_code == 403
            assert await _count(c, Quote) == 1
    _run(scenario())


def test_l_apercu_annonce_tout_sans_rien_changer():
    async def scenario():
        async with _admin() as c:
            _, invoice, payment = await _invoice(c, paid=4000)
            invoice_id, before = invoice.id, await _balances(c)
            preview = await c.fix("invoice", invoice_id, path="/preview", linked=True)
            assert preview.status_code == 200, preview.text
            body = preview.json()
            assert {item["type"] for item in body["removed"]} >= {"invoice", "payment"}
            assert len(body["entries"]) == 2
            assert await _count(c, Invoice) == await _count(c, Payment) == 1
            assert await _balances(c) == before
            applied = (await c.fix("invoice", invoice_id, linked=True)).json()
            # Même constat, aux numéros d'écriture près (ils sont rendus avec l'aperçu).
            assert applied == body
    _run(scenario())


def test_facture_payee_supprimee_le_paiement_reste_une_avance():
    async def scenario():
        async with _admin() as c:
            _, invoice, payment = await _invoice(c, paid=4000)
            payment_id = payment.id
            report = (await c.fix("invoice", invoice.id)).json()
            # L'encaissement avait programmé une livraison : elle reste aussi.
            assert {item["type"] for item in report["kept"]} == {"payment", "delivery"}
            assert await _count(c, Invoice) == 0
            kept = await c.s.get(Payment, payment_id, populate_existing=True)
            assert kept.invoice_id is None and kept.status == "paid"
            # Il ne reste que l'argent reçu : trésorerie au débit, client au crédit.
            assert sorted(v for v in (await _balances(c)).values() if v) == [-4000, 4000]
            # L'écriture d'origine et son annulation restent au journal.
            assert await _count(c, JournalEntry) == 3
    _run(scenario())


def test_paiement_supprime_la_facture_retrouve_son_solde():
    async def scenario():
        async with _admin() as c:
            _, invoice, payment = await _invoice(c, paid=4000)
            invoice_id = invoice.id
            assert (await c.fix("payment", payment.id)).status_code == 200
            invoice = await c.s.get(Invoice, invoice_id, populate_existing=True)
            assert (float(invoice.paid_amount), invoice.status) == (0, "posted")
    _run(scenario())


def test_tout_effacer_exige_motif_et_reference():
    async def scenario():
        async with _admin() as c:
            _, invoice, _ = await _invoice(c, paid=4000)
            invoice_id, reference = invoice.id, invoice.reference
            erase = {"accounting": "erase", "linked": True}
            assert (await c.fix("invoice", invoice_id, **erase)).status_code == 409
            assert (await c.fix(
                "invoice", invoice_id, reason="Doublon", confirmation="autre", **erase
            )).status_code == 409
            assert await _count(c, Invoice) == 1
            done = await c.fix(
                "invoice", invoice_id, reason="Doublon", confirmation=reference, **erase)
            assert done.status_code == 200, done.text
            assert await _count(c, JournalEntry) == await _count(c, Payment) == 0
            # La trace garde le motif et une copie des écritures effacées.
            trace = (await c.s.execute(select(AuditLog).where(
                AuditLog.action == "superadmin.deleted"))).scalar_one()
            assert trace.new_values["reason"] == "Doublon"
            entries = [x for x in trace.old_values["copies"] if x["type"] == "journal_entry"]
            assert len(entries) == 2 and entries[0]["lines"]
            [line] = (await c.http.get("/core/corrections/log")).json()
            assert line["erased"] and line["reference"] == reference
    _run(scenario())


def test_exercice_cloture_inverse_oui_effacement_non():
    async def scenario():
        async with _admin() as c:
            _, invoice, _ = await _invoice(c)
            invoice_id, reference, today = invoice.id, invoice.reference, date.today()
            c.s.add(FiscalYear(
                company_id=c.company_id, name="Clos", status="closed",
                start_date=date(today.year, 1, 1), end_date=date(today.year, 12, 31)))
            await c.s.commit()
            refused = await c.fix("invoice", invoice_id, accounting="erase", reason="x",
                                  confirmation=reference)
            assert refused.status_code == 409 and "clôturé" in refused.json()["detail"]
            assert await _count(c, Invoice) == 1
            assert (await c.fix("invoice", invoice_id)).status_code == 200
            reversal = (await c.s.execute(select(JournalEntry).where(
                JournalEntry.reversal_of_id.is_not(None)))).scalar_one()
            assert reversal.entry_date == date(today.year + 1, 1, 1)
            assert _zero(await _balances(c))
    _run(scenario())


def test_facture_payee_rouverte_puis_revalidee():
    async def scenario():
        async with _admin() as c:
            order, invoice, _ = await _invoice(c, paid=10000)
            invoice_id, before = invoice.id, await _balances(c)
            assert invoice.status == "paid"
            assert (await c.fix("invoice", invoice_id, "reopen")).status_code == 200
            assert (await c.s.get(Invoice, invoice_id, populate_existing=True)).status == "draft"
            set_current_company(c.company_id)
            invoice = await InvoiceService(c.s).post_invoice(invoice_id)
            assert invoice.status == "paid"
            assert await _balances(c) == before
            again = await c.fix("quote", 999, "reopen")
            assert again.status_code == 409
    _run(scenario())


@pytest.mark.parametrize("mode", ["reverse", "erase"])
def test_vente_comptoir_supprimee_en_entier(mode):
    async def scenario():
        async with _admin() as c:
            sale = await PosService(c.s).create_pos_sale(_sale(c, 3), c.company_id, None)
            assert float((await _level(c)).quantity_on_hand) == 97
            done = await c.fix(
                "order", sale["order_id"], linked=True, accounting=mode, reason="Erreur",
                confirmation=sale["order_reference"])
            assert done.status_code == 200, done.text
            assert float((await _level(c)).quantity_on_hand) == 100
            assert await _count(c, SalesOrder) == await _count(c, Invoice) == 0
            assert await _count(c, Payment) == 0
            assert _zero(await _balances(c))
            assert await _count(c, StockMovement) == (2 if mode == "reverse" else 0)
    _run(scenario())


def test_la_piece_d_un_autre_etablissement_est_corrigee():
    async def scenario():
        async with _admin() as c:
            _, invoice, _ = await _invoice(c)
            invoice_id = invoice.id
            invoice.agency_id = c.there.id
            for entry in (await c.s.execute(select(JournalEntry))).scalars():
                entry.agency_id = c.there.id
            await c.s.commit()
            [found] = (await c.http.get("/core/corrections/invoice")).json()["items"]
            assert found["id"] == invoice_id
            assert (await c.fix("invoice", invoice_id)).status_code == 200
            assert _zero(await _balances(c))
    _run(scenario())


def test_livraison_supprimee_le_stock_revient():
    async def scenario():
        from app.modules.delivery.services.delivery_service import DeliveryService

        async with _admin() as c:
            order, _, _ = await _invoice(c)
            service = DeliveryService(c.s)
            delivery = await service.create_from_order(order.id)
            for status in ("in_progress", "delivered"):
                await service.update_status(delivery.id, status, credit_override=True)
            assert float((await _level(c)).quantity_on_hand) == 90
            delivery_id = delivery.id
            opened = await c.fix("delivery", delivery_id, "reopen")
            assert opened.status_code == 200, opened.text
            assert float((await _level(c)).quantity_on_hand) == 100
            # Déjà revenu : la suppression ne le rend pas deux fois.
            assert (await c.fix("delivery", delivery_id)).status_code == 200
            assert float((await _level(c)).quantity_on_hand) == 100
    _run(scenario())


def test_reception_supprimee():
    async def scenario():
        from app.modules.purchases.models import PurchaseOrder

        async with _admin(stock=0) as c:
            service, [reception] = await _receptions(c, 10)
            await service.validate(reception.id)
            order_id = reception.order_id
            assert float((await _level(c)).quantity_on_hand) == 10
            assert (await c.fix("purchase_reception", reception.id)).status_code == 200
            assert float((await _level(c)).quantity_on_hand) == 0
            order = await c.s.get(PurchaseOrder, order_id, populate_existing=True)
            assert order.status == "confirmed"
            assert float(order.lines[0].quantity_received) == 0
    _run(scenario())


def test_ecriture_d_une_piece_renvoie_a_la_piece():
    async def scenario():
        async with _admin() as c:
            _, invoice, _ = await _invoice(c)
            reference = invoice.reference
            entry = (await c.s.execute(select(JournalEntry))).scalar_one()
            refused = await c.fix("journal_entry", entry.id)
            assert refused.status_code == 409
            assert reference in refused.json()["detail"]
    _run(scenario())


def test_produit_utilise_archive_ou_tout_effacer():
    async def scenario():
        from app.modules.catalogue.models.product import Product
        from app.modules.invoicing.models.invoice import InvoiceLine

        async with _admin() as c:
            _, invoice, _ = await _invoice(c)
            invoice_id, product_id = invoice.id, c.product_id
            local = Product(company_id=c.company_id, reference="CIM", name="Ciment local",
                            override_of_id=product_id, agency_id=c.there.id)
            unused = Product(company_id=c.company_id, reference="NEUF", name="Neuf")
            c.s.add_all([local, unused])
            await c.s.commit()
            unused_id = unused.id
            assert (await c.fix("product", unused_id)).status_code == 200

            line = (await c.s.execute(select(InvoiceLine))).scalars().first()
            line.description = None
            await c.s.commit()
            before = await _balances(c)
            refused = await c.fix("product", product_id)
            assert refused.status_code == 409 and "archivez-le" in refused.json()["detail"]
            erase = {"accounting": "erase", "reason": "Doublon", "confirmation": "CIM"}
            reserved = await c.fix("product", product_id, **erase)
            assert reserved.status_code == 409 and "réservé" in reserved.json()["detail"]

            level = await _level(c)
            level.quantity_reserved = 0
            await c.s.commit()
            done = await c.fix("product", product_id, **erase)
            assert done.status_code == 200, done.text
            assert done.json()["stock"][0]["quantity"] == -100
            assert await _count(c, Product) == await _count(c, StockMovement) == 0
            line = (await c.s.execute(
                select(InvoiceLine).where(InvoiceLine.invoice_id == invoice_id))).scalars().first()
            assert (line.product_id, line.description) == (None, "Ciment")
            assert await _balances(c) == before
    _run(scenario())


def test_modifier_une_fiche_sans_ecran():
    async def scenario():
        async with _admin() as c:
            url = f"/core/corrections/warehouse/{c.warehouse_id}"
            assert (await c.http.patch(url, json={"values": {"name": "Dépôt nord"}})).status_code == 200
            [row] = (await c.http.get("/core/corrections/warehouse")).json()["items"]
            assert row["reference"] == "Dépôt nord"
            for values in ({"company_id": 9}, {"name": " "}, {}):
                assert (await c.http.patch(url, json={"values": values})).status_code == 409
            # Il contient du stock : il ne se supprime pas.
            assert (await c.fix("warehouse", c.warehouse_id)).status_code == 409
    _run(scenario())


def _filler(column):
    if column.foreign_keys:
        return 1
    kind = column.type.python_type
    if kind is datetime:
        return datetime(2027, 1, 2)
    if kind is date:
        return date(2027, 1, 2)
    if kind is bool:
        return True
    if kind in (dict, list):
        return kind()
    return "X" if kind is str else 0


def test_chaque_type_se_cherche_se_prevoit_et_se_supprime():
    """Une ligne minimale de chaque type : aucune erreur de serveur."""
    async def scenario():
        async with _admin(stock=0) as c:
            for spec in SPECS.values():
                table = Base.metadata.tables[spec.table]
                if await c.s.scalar(select(func.count()).select_from(table)):
                    continue
                values = {
                    column.name: _filler(column) for column in table.columns
                    if not column.nullable and column.name not in ("id", "company_id")
                    and column.default is None and column.server_default is None
                }
                if "company_id" in table.c:
                    values["company_id"] = c.company_id
                if spec.table == "credit_notes":
                    values["type"] = "customer"
                await c.s.execute(insert(table).values(id=1, **values))
            await c.s.commit()
            types = (await c.http.get("/core/corrections/types")).json()
            assert [item["key"] for item in types] == list(SPECS)
            for kind in SPECS:
                listed = await c.http.get(f"/core/corrections/{kind}", params={"search": ""})
                assert listed.status_code == 200, (kind, listed.text)
                assert listed.json()["items"], kind
                searched = await c.http.get(f"/core/corrections/{kind}", params={"search": "zz"})
                assert searched.json()["items"] == [], kind
                for action in ("delete", "reopen"):
                    seen = await c.fix(kind, 1, action, "/preview")
                    assert seen.status_code in (200, 409), (kind, action, seen.text)
                    if action == "delete" and kind not in (
                        # Refusés à raison : stock, écritures, contrat qui s'en sert.
                        "product", "warehouse", "fiscal_year", "payroll_structure",
                    ):
                        assert seen.status_code == 200, (kind, seen.text)
    _run(scenario())


def test_paie_payee_rouverte():
    async def scenario():
        from app.modules.payroll.models.payslip import Payslip
        from app.modules.payroll.models.period import PayrollPeriod, PayrollRun
        from app.modules.payroll.models.employee import Employee

        async with _admin() as c:
            period = PayrollPeriod(company_id=c.company_id, name="Janvier",
                                   date_start=date(2027, 1, 1), date_end=date(2027, 1, 31))
            employee = Employee(company_id=c.company_id, reference="E1", last_name="A",
                                first_name="B")
            c.s.add_all([period, employee])
            await c.s.flush()
            run = PayrollRun(company_id=c.company_id, period_id=period.id, reference="LOT-1",
                             state="validated")
            c.s.add(run)
            await c.s.flush()
            slips = [Payslip(
                company_id=c.company_id, run_id=run.id, employee_id=employee.id, number=f"B{n}",
                date_from=date(2027, 1, 1), date_to=date(2027, 1, 31), state="done", net_wage=100,
            ) for n in (1, 2)]
            c.s.add_all(slips)
            await c.s.commit()
            from app.modules.payroll.services.payslip_service import PayslipService

            await PayslipService(c.s).pay(run.id)
            run_id, first, second = run.id, slips[0].id, slips[1].id
            assert (await c.fix("payslip", first, "reopen")).status_code == 200
            assert (await c.s.get(PayrollRun, run_id, populate_existing=True)).state == "validated"
            assert (await c.s.get(Payslip, first, populate_existing=True)).state == "draft"
            assert (await c.s.get(Payslip, second, populate_existing=True)).state == "done"
            assert _zero(await _balances(c))
            assert (await c.fix("payroll_run", run_id)).status_code == 200
            assert await _count(c, Payslip) == 0
    _run(scenario())
