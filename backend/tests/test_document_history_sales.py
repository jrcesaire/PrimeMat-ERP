"""Historique des commandes, des livraisons et des paiements (lot B)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import select
from tests.test_document_history import _as, _change, _new_quote, _read, _user
from tests.test_lots_1_2 import _ctx, _run
from tests.test_quote_online import _http

from app.core.dependencies.auth import get_current_user
from app.core.models.audit_log import AuditLog
from app.main import app
from app.modules.delivery.models.delivery import DeliveryNote
from app.modules.delivery.services.delivery_service import DeliveryService
from app.modules.invoicing.services.invoice_service import InvoiceService
from app.modules.payments.models.payment import Payment
from app.modules.payments.schemas import PaymentCreate
from app.modules.payments.services.payment_service import PaymentService
from app.modules.sales.models.order import SalesOrder
from app.modules.sales.schemas import (
    CutBase,
    OrderLineCreate,
    PosSaleCreate,
    SalesOrderCreate,
    SalesOrderUpdate,
)
from app.modules.sales.services.order_service import OrderService
from app.modules.sales.services.pos_service import PosService
from app.modules.sales.services.quote_service import QuoteService


def _values(entry: dict) -> dict:
    return {d["label"]: d["value"] for d in entry["details"]}


def _events(entries: list[dict]) -> list[str]:
    return [entry["event"] for entry in entries]


async def _sale(c, user, qty: float = 5):
    """Devis confirmé et facture validée."""
    quote = await _new_quote(c, user, qty=qty)
    order = await QuoteService(c.s).confirm_quote(quote.id)
    invoice = await InvoiceService(c.s).create_from_order(order.id)
    await InvoiceService(c.s).post_invoice(invoice.id)
    return quote, order, invoice


def _payment(c, invoice, amount: float, **kwargs) -> PaymentCreate:
    return PaymentCreate(
        partner_id=c.partner_id, invoice_id=invoice.id, amount=amount,
        method="mobile_money", **kwargs,
    )


def test_order_edition_shows_before_after():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            _as(awa)
            service = OrderService(c.s)
            order = await service.create_order(SalesOrderCreate(
                partner_id=c.partner_id,
                lines=[OrderLineCreate(
                    product_id=c.product_id, quantity_ordered=5, unit_price=1000
                )],
            ))
            day = date(2027, 1, 15)
            await service.update_order(order.id, SalesOrderUpdate(
                delivery_date_planned=day, notes="Chantier fermé le lundi",
                lines=[OrderLineCreate(
                    product_id=c.product_id, quantity_ordered=8, unit_price=1000
                )],
            ))
            # Enregistrement sans changement : aucune trace.
            await service.update_order(order.id, SalesOrderUpdate(
                notes="Chantier fermé le lundi"
            ))
            await service.confirm_order(order.id)
            await service.back_to_draft(order.id)
            entries = await _read(c, "order", SalesOrder, order.id)
            assert _events(entries) == ["back_to_draft", "confirmed", "updated", "created"]
            assert entries[3]["title"] == "a créé la commande"
            assert entries[3]["author"] == {"name": "Awa K.", "kind": "user"}
            assert _values(entries[3]) == {"Articles": "1", "Total": 5000}
            assert _change(entries[2], "Livraison prévue") == (None, "2027-01-15")
            assert _change(entries[2], "Total") == (5000, 8000)
            assert entries[2]["lines"][0]["changes"] == [
                {"label": "Quantité", "type": "number", "old": 5, "new": 8}
            ]
            logs = (await c.s.execute(
                select(AuditLog).where(AuditLog.entity_type == "sales_order")
            )).scalars().all()
            assert "cost" not in str([log.new_values for log in logs])
            assert "purchase_price" not in str([log.new_values for log in logs])

            # Vente à la coupe : la quantité affichée est la longueur totale.
            cut = await service.create_order(SalesOrderCreate(
                partner_id=c.partner_id,
                lines=[OrderLineCreate(
                    product_id=c.product_id, sell_by_length=True, unit_price=100,
                    cuts=[CutBase(quantity=3, length=8)],
                )],
            ))
            from app.core.services import document_history as history

            line = (await history.snapshot(c.s, cut))["lines"][0]
            assert (line["quantity"], line["cuts"]) == (24, "3 × 8 m")

    _run(scenario())


def test_sale_from_quote_to_closing():
    async def scenario():
        async with _ctx() as c:
            awa, koffi = await _user(c, "Awa"), await _user(c, "Koffi")
            quote, order, invoice = await _sale(c, awa)
            order_id = order.id
            payment = await PaymentService(c.s).create_payment(
                _payment(c, invoice, 5000, change_amount=500)
            )
            _as(koffi)
            note = (await c.s.execute(select(DeliveryNote))).scalar_one()
            service = DeliveryService(c.s)
            day = date.today() + timedelta(days=10)
            before = note.expected_date
            await service.set_expected_date(note.id, day, user_id=koffi.id)
            await service.set_expected_date(note.id, None, user_id=koffi.id)
            await service.update_status(note.id, "in_progress")
            await service.update_status(note.id, "delivered")
            await service.update_status(note.id, "completed")
            await OrderService(c.s).close_order(order_id)

            entries = await _read(c, "order", SalesOrder, order_id)
            assert _events(entries) == [
                "closed", "delivery_delivered", "delivery_created", "invoiced",
                "confirmed", "created",
            ]
            assert _values(entries[5])["Devis"] == quote.reference
            assert _values(entries[3]) == {"Facture": invoice.reference, "Montant": 5000}
            assert _values(entries[1]) == {"Bon de livraison": note.reference}
            assert [e["author"]["name"] for e in entries[:3]] == ["Koffi K.", "Koffi K.", "Awa K."]

            entries = await _read(c, "delivery", DeliveryNote, note.id)
            assert _events(entries) == [
                "completed", "delivered", "in_progress", "schedule", "schedule", "created",
            ]
            assert _values(entries[0]) == {}
            assert _values(entries[1]) == {"Stock": "Sorti de l'entrepôt"}
            assert _change(entries[3], "Livraison prévue") == (day.isoformat(), "à préciser")
            assert _change(entries[4], "Livraison prévue") == (
                before.isoformat(), day.isoformat(),
            )
            assert _values(entries[5]) == {
                "Origine": "Programmé à l'encaissement", "Commande": order.reference,
                "Facture": invoice.reference, "Livraison prévue": before.isoformat(),
            }

            created = (await _read(c, "payment", Payment, payment.id))[0]
            assert created["title"] == "a créé le paiement"
            assert _values(created) == {
                "Facture": invoice.reference, "Mode": "Mobile Money",
                "Montant": 5000, "Monnaie rendue": 500,
            }

    _run(scenario())


def test_return_lists_the_goods_and_the_credit_note():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            _, order, _ = await _sale(c, awa)
            service = DeliveryService(c.s)
            note = await service.create_from_order(order.id)
            await service.update_status(note.id, "delivered", credit_override=True)
            await service.return_delivery(
                note.id, "Sacs percés", user_id=awa.id,
                line_quantities={note.lines[0].id: 2},
            )
            entry = (await _read(c, "delivery", DeliveryNote, note.id))[0]
            values = _values(entry)
            assert entry["title"] == "a enregistré un retour de marchandise"
            assert values["Ciment"] == "2" and values["Motif"] == "Sacs percés"
            assert values["Montant repris"] == 2000 and values["Avoir"]
            assert "Référence" not in values
            on_order = (await _read(c, "order", SalesOrder, order.id))[0]
            assert on_order["event"] == "delivery_returned"
            assert _values(on_order)["Avoir"] == values["Avoir"]

    _run(scenario())


def test_payment_life_cycle_and_removed_documents_stay_on_the_order():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            _, order, invoice = await _sale(c, awa)
            payments = PaymentService(c.s)
            payment = await payments.create_payment(
                _payment(c, invoice, 2000), plan_delivery=False
            )
            await payments.back_to_draft(payment.id, user_id=awa.id)
            await payments.confirm(payment.id, user_id=awa.id)
            entries = await _read(c, "payment", Payment, payment.id)
            assert [e["title"] for e in entries] == [
                "a confirmé le paiement", "a remis le paiement en brouillon",
                "a créé le paiement",
            ]
            await payments.back_to_draft(payment.id, user_id=awa.id)
            await payments.delete_payment(payment.id, user_id=awa.id)

            service = DeliveryService(c.s)
            note = (await c.s.execute(select(DeliveryNote))).scalars().first()
            if note is None:
                note = await service.create_from_order(order.id)
            await service.back_to_draft(note.id, user_id=awa.id)
            await service.delete_delivery(note.id, user_id=awa.id)
            await InvoiceService(c.s).cancel(invoice.id)
            entries = await _read(c, "order", SalesOrder, order.id)
            assert _events(entries)[:4] == [
                "invoice_cancelled", "delivery_deleted", "delivery_back_to_draft",
                "delivery_created",
            ]
            assert _values(entries[0]) == {"Facture": invoice.reference}

            draft = await InvoiceService(c.s).create_from_order(order.id)
            await InvoiceService(c.s).delete_invoice(draft.id, user_id=awa.id)
            assert _events(await _read(c, "order", SalesOrder, order.id))[:2] == [
                "invoice_deleted", "invoiced",
            ]

    _run(scenario())


def test_refused_actions_leave_nothing():
    async def scenario():
        async with _ctx(stock=1) as c:
            awa = await _user(c, "Awa")
            _, order, invoice = await _sale(c, awa)
            order_id, invoice_id = order.id, invoice.id
            note = await DeliveryService(c.s).create_from_order(order_id)
            note_id = note.id
            with pytest.raises(ValueError):
                await DeliveryService(c.s).update_status(note_id, "delivered", credit_override=True)
            await c.s.rollback()
            assert _events(await _read(c, "delivery", DeliveryNote, note_id)) == ["created"]
            invoice = await InvoiceService(c.s).get_invoice(invoice_id)
            with pytest.raises(ValueError):
                await PaymentService(c.s).create_payment(_payment(c, invoice, 99000))
            await c.s.rollback()
            assert await c.s.scalar(
                select(AuditLog.id).where(AuditLog.entity_type == "payment")
            ) is None
            assert _events(await _read(c, "order", SalesOrder, order_id))[0] == (
                "delivery_created"
            )

    _run(scenario())


def test_unpaid_delivery_and_counter_sale():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            _, order, _ = await _sale(c, awa)
            service = DeliveryService(c.s)
            note = await service.create_from_order(order.id)
            await service.update_status(note.id, "delivered", credit_override=True)
            entries = await _read(c, "delivery", DeliveryNote, note.id)
            assert _events(entries) == ["delivered", "unpaid_allowed", "created"]
            assert _values(entries[1]) == {"Reste dû": 5000}
            on_order = await _read(c, "order", SalesOrder, order.id)
            assert _events(on_order)[:2] == ["delivery_delivered", "unpaid_allowed"]

            sale = await PosService(c.s).create_pos_sale(PosSaleCreate(
                partner_id=c.partner_id, amount=2000, method="cash",
                lines=[{"product_id": c.product_id, "quantity": 1, "unit_price": 1000}],
            ), company_id=c.company_id, user_id=awa.id)
            entries = await _read(c, "order", SalesOrder, sale["order_id"])
            assert _events(entries) == ["invoiced", "created"]
            assert _values(entries[1])["Origine"] == "Vente au comptoir"

    _run(scenario())


def test_api_for_each_document():
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            awa = await _user(c, "Awa")
            _, order, invoice = await _sale(c, awa)
            payment = await PaymentService(c.s).create_payment(_payment(c, invoice, 5000))
            note = (await c.s.execute(select(DeliveryNote))).scalar_one()
            urls = [
                f"/sales/orders/{order.id}/history",
                f"/delivery/notes/{note.id}/history",
                f"/payments/payments/{payment.id}/history",
            ]
            for url in urls:
                assert (await http.get(url)).status_code == 401
                assert (await http.post(f"{url}/notes", json={"text": "x"})).status_code == 401

            async def signed_in():
                _as(awa)
                return awa

            app.dependency_overrides[get_current_user] = signed_in
            try:
                for url in urls:
                    added = await http.post(f"{url}/notes", json={"text": " Vu avec le client "})
                    assert added.status_code == 201, added.text
                    data = (await http.get(url)).json()
                    assert data["currency"] == "XOF"
                    assert data["entries"][0]["note"] == "Vu avec le client"
                    missing = url.replace(f"/{url.split('/')[-2]}/", "/999/")
                    assert (await http.get(missing)).status_code == 404
            finally:
                app.dependency_overrides.pop(get_current_user)

    _run(scenario())
