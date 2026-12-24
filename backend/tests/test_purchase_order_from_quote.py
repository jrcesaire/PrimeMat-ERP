"""Bon de commande tiré d'un devis confirmé, et son PDF sans prix."""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.documents.context import ContextBuilder
from app.core.documents.engine import DocumentEngine
from app.modules.catalogue.models.product import Product
from app.modules.crm.models.partner import Partner
from app.modules.invoicing.services.invoice_service import InvoiceService
from app.modules.purchases.services.order_service import OrderService
from app.modules.sales.models.quote import Quote, QuoteLine, QuoteLineCut
from app.modules.sales.schemas import QuoteCreate, QuoteLineCreate
from app.modules.sales.services.quote_service import QuoteService
from tests.test_lots_1_2 import _ctx, _level, _run


async def _quote(c, status="confirmed") -> Quote:
    sheet = Product(company_id=c.company_id, reference="BAC", name="Tôle BAC",
                    price_per_meter=4321, purchase_price=2500)
    supplier = Partner(company_id=c.company_id, name="Sotaci", role="fournisseur",
                       entity_type="entreprise")
    c.s.add_all([sheet, supplier])
    await c.s.flush()
    c.supplier_id = supplier.id
    quote = Quote(company_id=c.company_id, reference="DEV-000042", status=status,
                  partner_id=c.partner_id, notes="Remise accordée")
    quote.lines = [
        QuoteLine(company_id=c.company_id, product_id=c.product_id, quantity=10,
                  unit="sac", unit_price=9876, position=0),
        QuoteLine(company_id=c.company_id, product_id=sheet.id, sell_by_length=True,
                  quantity=1, total_length=26, unit_price=4321, variant_name="Bleu",
                  position=1, cuts=[QuoteLineCut(quantity=4, length=6.5)]),
    ]
    c.s.add(quote)
    await c.s.commit()
    return quote


def test_reprend_tous_les_produits_sans_prix_de_vente() -> None:
    async def scenario():
        async with _ctx() as c:
            quote = await _quote(c)
            service = OrderService(c.s)
            order = await service.create_from_quote(quote.id)
            assert (order.origin_quote_reference, order.supplier_id) == ("DEV-000042", None)
            assert (order.status, order.notes) == ("draft", None)
            cement, sheet = order.lines
            assert (cement.description, float(cement.quantity), float(cement.unit_price)) == (
                "Ciment", 10, 700)
            assert float(sheet.quantity) == 26 and sheet.unit == "ml"
            assert "Tôle BAC Bleu" in sheet.description
            assert "4 feuilles de 6,50 m" in sheet.description
            # Un second clic ne crée pas de doublon.
            assert (await service.create_from_quote(quote.id)).id == order.id
            assert await service.count_orders(origin_quote_id=quote.id) == 1
    _run(scenario())


def test_refuse_un_devis_non_confirme() -> None:
    async def scenario():
        async with _ctx() as c:
            quote = await _quote(c, status="draft")
            with pytest.raises(ValueError, match="Confirmez"):
                await OrderService(c.s).create_from_quote(quote.id)
    _run(scenario())


def test_remise_au_brouillon_annule_le_bon_en_preparation() -> None:
    async def scenario():
        async with _ctx() as c:
            quote = await _quote(c)
            service = OrderService(c.s)
            first = await service.create_from_quote(quote.id)
            await QuoteService(c.s).back_to_draft(quote.id)
            await c.s.refresh(first)
            assert first.status == "cancelled"
            quote.status = "confirmed"
            await c.s.commit()
            assert (await service.create_from_quote(quote.id)).id != first.id
    _run(scenario())


def test_pdf_limite_aux_produits_choisis(monkeypatch) -> None:
    async def scenario():
        async with _ctx() as c:
            quote = await _quote(c)
            order = await OrderService(c.s).create_from_quote(quote.id)
            monkeypatch.setattr("app.core.database.AsyncSessionLocal",
                                async_sessionmaker(c.s.bind, expire_on_commit=False))
            cement, sheet = order.lines
            build, render = ContextBuilder().build_purchase_order_context, DocumentEngine()

            full = render.render_template("purchase_order.html", await build(order.id))
            assert "Ciment" in full and "Tôle BAC" in full and "GEA" in full
            assert "Fournisseur :" not in full

            context = await build(order.id, line_ids=[sheet.id], supplier_id=c.supplier_id)
            html = render.render_template("purchase_order.html", context)
            assert "Tôle BAC" in html and "Ciment" not in html and "Sotaci" in html
            for hidden in ("DEV-000042", "Remise accordée", "P.U.", "Total", "FCFA",
                           "2 500", "4 321", "65 000"):
                assert hidden not in full + html, hidden

            with pytest.raises(ValueError, match="n'appartient pas"):
                await build(order.id, line_ids=[99999])
            with pytest.raises(LookupError):
                await build(99999)
            await c.s.refresh(order)
            assert len(order.lines) == 2 and order.supplier_id is None
    _run(scenario())


def test_annuler_puis_remettre_en_devis() -> None:
    async def scenario():
        async with _ctx(stock=20) as c:
            service = QuoteService(c.s)
            quote = await service.create_quote(QuoteCreate(partner_id=c.partner_id, lines=[
                QuoteLineCreate(product_id=c.product_id, quantity=8, section_name="Lot 1")]))
            before = (quote.reference, float(quote.amount_total), len(quote.lines))
            with pytest.raises(ValueError, match="confirmé"):
                await service.cancel_quote(quote.id)

            order = await service.confirm_quote(quote.id)
            assert float((await _level(c)).quantity_reserved) == 8
            purchase = await OrderService(c.s).create_from_quote(quote.id)

            quote = await service.cancel_quote(quote.id)
            assert quote.status == "cancelled"
            assert float((await _level(c)).quantity_reserved) == 0
            await c.s.refresh(purchase)
            assert purchase.status == "cancelled"
            with pytest.raises(ValueError):
                await service.confirm_quote(quote.id)

            quote = await service.back_to_draft(quote.id)
            assert quote.status == "draft"
            assert (quote.reference, float(quote.amount_total), len(quote.lines)) == before
            assert quote.lines[0].section_name == "Lot 1"

            # Facturé : l'annulation est refusée, la réservation reste.
            order = await service.confirm_quote(quote.id)
            await InvoiceService(c.s).create_from_order(order.id)
            with pytest.raises(ValueError, match="facture"):
                await service.cancel_quote(quote.id)
            assert float((await _level(c)).quantity_reserved) == 8
    _run(scenario())
