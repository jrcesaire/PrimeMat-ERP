"""Historique des devis et des factures : auteurs, modifications, notes."""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select
from tests.test_lots_1_2 import _ctx, _run
from tests.test_quote_online import _break_reservation, _http

from app.core.dependencies.auth import get_current_user
from app.core.models.audit_log import AuditLog
from app.core.models.document_delivery import DocumentDelivery
from app.core.models.user import User
from app.core.services import document_history as history
from app.core.services.audit_service import user_label
from app.core.tenant import set_current_actor, set_current_company
from app.main import app
from app.modules.catalogue.models.product import Product
from app.modules.invoicing.models.invoice import Invoice
from app.modules.invoicing.schemas import InvoiceLineCreate, InvoiceUpdate
from app.modules.invoicing.services.invoice_service import InvoiceService
from app.modules.payments.schemas import PaymentCreate
from app.modules.payments.services.payment_service import PaymentService
from app.modules.sales.models.quote import Quote
from app.modules.sales.schemas import CutBase, QuoteCreate, QuoteLineCreate, QuoteUpdate
from app.modules.sales.services.quote_service import QuoteService
from app.modules.sales.services.quote_share_service import QuoteShareService


async def _user(c, first: str) -> User:
    user = User(
        company_id=c.company_id, email=f"{first.lower()}@gea.test", first_name=first,
        last_name="K.", password_hash="x", is_superuser=True,
    )
    c.s.add(user)
    await c.s.commit()
    return user


def _as(user: User) -> None:
    set_current_actor(user.id, user_label(user))


async def _new_quote(c, user, qty: float = 5) -> Quote:
    _as(user)
    return await QuoteService(c.s).create_quote(
        QuoteCreate(
            partner_id=c.partner_id,
            lines=[QuoteLineCreate(product_id=c.product_id, quantity=qty, unit_price=1000)],
        ),
        user,
    )


async def _read(c, kind: str, model, doc_id: int, **kwargs) -> list[dict]:
    document = (await c.s.execute(
        select(model).where(model.id == doc_id).execution_options(populate_existing=True)
    )).scalar_one()
    return (await history.read_history(c.s, kind, document, **kwargs))["entries"]


def _change(entry: dict, label: str) -> tuple:
    return next((x["old"], x["new"]) for x in entry["changes"] if x["label"] == label)


def test_quote_edition_shows_author_and_before_after():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            other = Product(
                company_id=c.company_id, reference="FER", name="Fer", selling_price=500,
                purchase_price=300,
            )
            bac = Product(
                company_id=c.company_id, reference="BAC", name="Tôle bac",
                selling_price=2500, purchase_price=2000, sell_by_length=True,
            )
            c.s.add_all([other, bac])
            await c.s.commit()
            quote = await _new_quote(c, awa)
            await QuoteService(c.s).update_quote(quote.id, QuoteUpdate(
                discount_amount=500,
                lines=[
                    QuoteLineCreate(product_id=c.product_id, quantity=6, unit_price=1000),
                    QuoteLineCreate(product_id=other.id, quantity=2, unit_price=500),
                    QuoteLineCreate(
                        product_id=bac.id, sell_by_length=True, unit_price=2500,
                        cuts=[CutBase(quantity=3, length=8)],
                    ),
                ],
            ), awa)
            edited, created = await _read(c, "quote", Quote, quote.id)
            assert created["title"] == "a créé le devis"
            assert created["author"] == {"name": "Awa K.", "kind": "user"}
            assert created["at"].endswith("Z")
            assert edited["title"] == "a modifié le devis"
            assert _change(edited, "Remise globale") == (0, 500)
            assert _change(edited, "Total") == (5000, 66500)
            changed, added, sheet = edited["lines"]
            assert (changed["op"], changed["name"]) == ("changed", "Ciment")
            assert changed["changes"] == [
                {"label": "Quantité", "type": "number", "old": 5, "new": 6}
            ]
            assert (added["op"], added["name"], added["quantity"]) == ("added", "Fer", 2)
            assert (sheet["op"], sheet["quantity"]) == ("added", 24)

            # Coupes seules, puis ligne retirée.
            await QuoteService(c.s).update_quote(quote.id, QuoteUpdate(lines=[
                QuoteLineCreate(product_id=c.product_id, quantity=6, unit_price=1000),
                QuoteLineCreate(
                    product_id=bac.id, sell_by_length=True, unit_price=2500,
                    cuts=[CutBase(quantity=4, length=6)],
                ),
            ]), awa)
            step = (await _read(c, "quote", Quote, quote.id))[0]["steps"][0]
            lines = {x["name"]: x for x in step["lines"]}
            assert {name: x["op"] for name, x in lines.items()} == {
                "Fer": "removed", "Tôle bac": "changed",
            }
            assert lines["Tôle bac"]["changes"][0] == {
                "label": "Coupes", "type": "text", "old": "3 × 8 m", "new": "4 × 6 m",
            }

    _run(scenario())


def test_unchanged_save_leaves_no_trace():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            quote = await _new_quote(c, awa)
            line = QuoteLineCreate(product_id=c.product_id, quantity=5, unit_price=1000)
            for _ in range(2):
                await QuoteService(c.s).update_quote(
                    quote.id,
                    QuoteUpdate(lines=[line], notes="", terms="", discount_amount=0), awa,
                )
            assert len(await _read(c, "quote", Quote, quote.id)) == 1

    _run(scenario())


def test_quote_without_line():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            _as(awa)
            service = QuoteService(c.s)
            quote = await service.create_quote(QuoteCreate(partner_id=c.partner_id), awa)
            await service.update_quote(quote.id, QuoteUpdate(notes="À compléter"), awa)
            edited, created = await _read(c, "quote", Quote, quote.id)
            assert created["details"][0] == {"label": "Articles", "type": "text", "value": "0"}
            assert edited["changes"] == [
                {"label": "Notes internes", "type": "text", "old": None, "new": "À compléter"}
            ]

    _run(scenario())


def test_autosaves_are_grouped_by_author_and_time():
    async def scenario():
        async with _ctx() as c:
            awa, koffi = await _user(c, "Awa"), await _user(c, "Koffi")
            quote = await _new_quote(c, awa)

            async def save(user, qty):
                _as(user)
                await QuoteService(c.s).update_quote(quote.id, QuoteUpdate(lines=[
                    QuoteLineCreate(product_id=c.product_id, quantity=qty, unit_price=1000)
                ]), user)

            for qty in (6, 7, 8):
                await save(awa, qty)
            await save(koffi, 9)
            await save(awa, 10)
            await save(awa, 11)
            # Dernière sauvegarde dix minutes plus tard : bloc à part.
            last = (await c.s.execute(
                select(AuditLog).order_by(AuditLog.id.desc()).limit(1)
            )).scalar_one()
            last.created_at = datetime.utcnow() + timedelta(minutes=10)
            await c.s.commit()

            entries = await _read(c, "quote", Quote, quote.id)
            totals = [
                (e["author"]["name"], _change(e, "Total"), len(e["steps"]))
                for e in entries if e["event"] == "updated"
            ]
            assert totals == [
                ("Awa K.", (10000, 11000), 0),
                ("Awa K.", (9000, 10000), 0),
                ("Koffi K.", (8000, 9000), 0),
                ("Awa K.", (5000, 8000), 3),
            ]

    _run(scenario())


def test_quote_life_cycle_and_failed_action_leaves_nothing(monkeypatch):
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            quote = await _new_quote(c, awa, qty=5)
            service = QuoteService(c.s)
            await service.confirm_quote(quote.id)
            await service.cancel_quote(quote.id)
            await service.back_to_draft(quote.id)
            events = [e["event"] for e in await _read(c, "quote", Quote, quote.id)]
            assert events == ["back_to_draft", "cancelled", "confirmed", "created"]

            # Réservation impossible : ni confirmation, ni trace.
            _break_reservation(monkeypatch)
            big = await _new_quote(c, awa, qty=50)
            big_id = big.id
            with pytest.raises(ValueError):
                await service.confirm_quote(big_id)
            await c.s.rollback()
            events = [e["event"] for e in await _read(c, "quote", Quote, big_id)]
            assert events == ["created"]

    _run(scenario())


def test_online_acceptance_is_signed_by_the_client():
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            awa = await _user(c, "Awa")
            quote = await _new_quote(c, awa)
            quote_id = quote.id
            share = QuoteShareService(c.s)
            token = (await share.share(quote)).token
            await share.share(quote)  # prolongation : aucune trace de plus
            data = (await http.get(f"/public/quotes/{token}")).json()
            done = await http.post(
                f"/public/quotes/{token}/accept",
                json={"name": "M. Aké", "version": data["version"]},
            )
            assert done.json()["state"] == "confirmed"
            set_current_company(c.company_id)
            entries = await _read(c, "quote", Quote, quote_id)
            assert [e["event"] for e in entries] == [
                "confirmed", "accepted_online", "shared", "created",
            ]
            for entry in entries[:2]:
                assert entry["author"] == {"name": "M. Aké", "kind": "client"}
            assert "ip" not in str(entries).lower().split("'")

    _run(scenario())


def test_invoice_history_edition_posting_payment():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            quote = await _new_quote(c, awa)
            order = await QuoteService(c.s).confirm_quote(quote.id)
            service = InvoiceService(c.s)
            invoice = await service.create_from_order(order.id)
            line = InvoiceLineCreate(product_id=c.product_id, quantity=5, unit_price=1000)
            await service.update_invoice(invoice.id, InvoiceUpdate(
                lines=[line], discount_amount=1000, shipping_amount=600,
            ))
            await service.post_invoice(invoice.id)
            payment = await PaymentService(c.s).create_payment(PaymentCreate(
                partner_id=c.partner_id, invoice_id=invoice.id, amount=2000, method="cash",
            ))
            await PaymentService(c.s).back_to_draft(payment.id, user_id=awa.id)

            entries = await _read(c, "invoice", Invoice, invoice.id)
            assert [e["event"] for e in entries] == [
                "payment_reversed", "payment_recorded", "posted", "updated", "created",
            ]
            details = {d["label"]: d["value"] for d in entries[1]["details"]}
            assert details == {
                "Référence": payment.reference, "Montant": 2000, "Reste dû": 2600,
            }
            assert _change(entries[3], "Remise globale") == (0, 1000)
            assert _change(entries[3], "Expédition") == (0, 600)
            assert _change(entries[3], "Total") == (5000, 4600)
            assert entries[3]["lines"] == []
            invoiced = (await _read(c, "quote", Quote, quote.id))[0]
            assert invoiced["event"] == "invoiced"
            assert invoiced["details"][0]["value"] == invoice.reference

    _run(scenario())


def test_older_document_shows_known_facts_only():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            quote = Quote(reference="DEV-1", partner_id=c.partner_id, company_id=c.company_id)
            c.s.add(quote)
            await c.s.flush()
            c.s.add(DocumentDelivery(
                company_id=c.company_id, doc_type="quote", doc_id=quote.id, channel="email",
                recipient="client@x.test", status="sent", created_by=awa.id,
                created_at=quote.created_at + timedelta(minutes=1),
            ))
            await c.s.commit()
            sent, created = await _read(c, "quote", Quote, quote.id)
            assert sent["title"] == "a envoyé le devis par e-mail"
            assert sent["author"]["name"] == "Awa K."
            assert created["author"] == {"name": None, "kind": "unknown"}

    _run(scenario())


def test_deleted_account_keeps_its_name_and_margins_stay_out():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            quote = await _new_quote(c, awa)
            log = (await c.s.execute(
                select(AuditLog).where(AuditLog.action == "quote.created")
            )).scalar_one()
            assert "cost" not in str(log.new_values) and "margin" not in str(log.new_values)
            log.user_id, log.user = None, None
            await c.s.commit()
            entry = (await _read(c, "quote", Quote, quote.id))[-1]
            assert entry["author"] == {"name": "Awa K.", "kind": "user"}

    _run(scenario())


def test_reordered_lines_and_limit():
    async def scenario():
        async with _ctx() as c:
            awa = await _user(c, "Awa")
            quote = await _new_quote(c, awa)
            lines = [
                QuoteLineCreate(product_id=c.product_id, quantity=q, unit_price=1000)
                for q in (1, 2)
            ]
            for value in (lines, lines[::-1]):
                await QuoteService(c.s).update_quote(quote.id, QuoteUpdate(lines=value), awa)
            step = (await _read(c, "quote", Quote, quote.id))[0]["steps"][0]
            assert step["reordered"] and not step["changes"] and not step["lines"]

            page = await history.read_history(
                c.s, "quote", await c.s.get(Quote, quote.id), limit=1
            )
            assert page["has_more"] and len(page["entries"]) == 1

    _run(scenario())


def test_api_note_and_access():
    async def scenario():
        async with _ctx() as c, _http(c) as http:
            awa = await _user(c, "Awa")
            quote = await _new_quote(c, awa)
            url = f"/sales/quotes/{quote.id}/history"
            assert (await http.get(url)).status_code == 401
            assert (await http.post(f"{url}/notes", json={"text": "x"})).status_code == 401

            async def signed_in():
                _as(awa)
                return awa

            app.dependency_overrides[get_current_user] = signed_in
            try:
                note = await http.post(f"{url}/notes", json={"text": "  Client rappelé  "})
                assert note.status_code == 201, note.text
                assert (await http.post(f"{url}/notes", json={"text": "  "})).status_code == 422
                data = (await http.get(url)).json()
                assert data["currency"] == "XOF" and not data["has_more"]
                assert data["entries"][0]["note"] == "Client rappelé"
                assert data["entries"][0]["author"]["name"] == "Awa K."
                missing = await http.get("/invoicing/invoices/999/history")
                assert missing.status_code == 404
            finally:
                app.dependency_overrides.pop(get_current_user)
            assert await c.s.scalar(select(func.count(AuditLog.id))) == 2

    _run(scenario())
