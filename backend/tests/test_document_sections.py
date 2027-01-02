"""Sections : du devis à la commande, à la facture et aux documents imprimés."""
from __future__ import annotations

import pytest

from app.core.documents.engine import DocumentEngine
from app.modules.invoicing.services.invoice_service import InvoiceService
from app.modules.sales.schemas import QuoteCreate, QuoteLineCreate, QuoteUpdate
from app.modules.sales.services.quote_service import QuoteService
from tests.test_lots_1_2 import _ctx, _run


def _lines(c, *rows):
    return [QuoteLineCreate(product_id=c.product_id, quantity=q, section_name=name)
            for q, name in rows]


def test_sections_reprises_jusqu_a_la_facture() -> None:
    async def scenario():
        async with _ctx() as c:
            service = QuoteService(c.s)
            quote = await service.create_quote(QuoteCreate(
                partner_id=c.partner_id, lines=_lines(c, (1, None))))
            rows = (1, None), (2, " Gros œuvre "), (3, "Gros œuvre"), (4, "Toiture")
            quote = await service.update_quote(
                quote.id, QuoteUpdate(lines=_lines(c, *rows)))
            names = [None, "Gros œuvre", "Gros œuvre", "Toiture"]
            assert [line.section_name for line in quote.lines] == names

            order = await service.confirm_quote(quote.id)
            assert [line.section_name for line in order.lines] == names
            invoice = await InvoiceService(c.s).create_from_order(order.id)
            assert [line.section_name for line in invoice.lines][:4] == names
    _run(scenario())


@pytest.mark.parametrize(
    "template", ["quote.html", "invoice.html", "invoice_modele_2.html", "invoice_modele_3.html"]
)
def test_titres_et_sous_totaux_imprimes(template: str) -> None:
    class Line:
        product = variant_name = unit = None
        cuts: list = []
        sell_by_length = False
        quantity = unit_price = 1
        discount_percent = total_length = 0

        def __init__(self, subtotal, section):
            self.description, self.subtotal, self.section_name = f"L{subtotal}", subtotal, section

    class Doc:
        amount_total = amount_untaxed = 1000
        metadata_json: dict = {}

        def __getattr__(self, name):
            return None

    lines = [Line(100, None), Line(200, "Gros œuvre"), Line(300, "Gros œuvre"), Line(400, "Toiture")]
    doc = Doc()
    html = " ".join(DocumentEngine().render_template(template, {
        "quote": doc, "invoice": doc, "doc": doc, "lines": lines, "currency": "FCFA"}).split())
    order = ["L100", ">Gros œuvre<", "L200", "L300", "Sous-total Gros œuvre", "<b>500</b>",
             ">Toiture<", "L400", "Sous-total Toiture", "<b>400</b>"]
    if template == "invoice_modele_3.html":
        # Comme sur les factures d'origine, le sous-total suit le titre de la section.
        order = ["L100", ">Gros œuvre<", ">500<", "L200", "L300", ">Toiture<", ">400<", "L400"]
    at = 0
    for text in order:
        at = html.find(text, at)
        assert at >= 0, text
    assert html.count("Gros œuvre") == (1 if template == "invoice_modele_3.html" else 2)


def test_notes_internes_absentes_du_devis_imprime() -> None:
    class Doc:
        amount_total = amount_untaxed = 1000
        metadata_json: dict = {}
        notes = "Marge à surveiller"
        terms = "Livraison sous 8 jours"

        def __getattr__(self, name):
            return None

    html = DocumentEngine().render_template(
        "quote.html", {"quote": Doc(), "lines": [], "currency": "FCFA"})
    assert Doc.terms in html
    assert Doc.notes not in html
