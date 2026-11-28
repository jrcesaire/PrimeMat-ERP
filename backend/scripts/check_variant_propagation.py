"""Propagation des attributs et de la description : devis → commande → facture → BL."""
from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, ".")

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.core.documents.context import ContextBuilder  # noqa: E402
from app.core.documents.engine import DocumentEngine  # noqa: E402
from app.modules.delivery.services.delivery_service import DeliveryService  # noqa: E402
from app.modules.invoicing.services.invoice_service import InvoiceService  # noqa: E402
from app.modules.sales.schemas import QuoteCreate  # noqa: E402
from app.modules.sales.services.quote_service import QuoteService  # noqa: E402

DESCRIPTION = "Tôle bac 1 étoile — livraison chantier Azaguié"


async def main() -> int:
    async with AsyncSessionLocal() as session:
        quotes = QuoteService(session)

        # 1. Devis : attributs cochés (0,30 mm) + description
        quote = await quotes.create_quote(
            QuoteCreate(
                **{
                    "partner_id": 1,
                    "lines": [
                        {
                            "product_id": 3,
                            "sell_by_length": True,
                            "unit_price": 0,
                            "description": DESCRIPTION,
                            "variant_value_ids": [13],  # 0,30 mm (+2 500/ml)
                            "cuts": [{"quantity": 1, "length": 4}],
                        }
                    ],
                }
            )
        )
        ql = quote.lines[0]
        print(
            "devis        :", ql.reference if hasattr(ql, "reference") else quote.reference,
            "| variante:", ql.variant_name, "| prix:", ql.unit_price,
            "| description:", ql.description,
        )

        # 2. Confirmation → commande
        order = await quotes.confirm_quote(quote.id)
        ol = order.lines[0]
        print(
            "commande     :", order.reference,
            "| variante:", ol.variant_name, "| prix:", ol.unit_price,
            "| description:", ol.description,
        )

        # 3. Facture
        invoice = await InvoiceService(session).create_from_order(order.id)
        invoice = await session.get(type(invoice), invoice.id)
        il = invoice.lines[0]
        print(
            "facture      :", invoice.reference,
            "| variante:", il.variant_name, "| prix:", il.unit_price,
            "| description:", il.description,
        )

        # 4. Bon de livraison
        delivery = await DeliveryService(session).create_from_order(order.id)
        dl = delivery.lines[0]
        print(
            "bon livraison:", delivery.reference,
            "| variante:", dl.variant_name,
            "| description:", dl.description,
        )

        ok = all(
            getattr(line, "variant_name", None) == "0,30 mm"
            and getattr(line, "description", None) == DESCRIPTION
            for line in (ql, ol, il, dl)
        )
        ok_price = float(ql.unit_price) == float(ol.unit_price) == 4300.0
        print("\nchaîne complète :", ok, "| prix cohérent 4 300 :", ok_price)

        # 5. Documents : la description et la variante doivent être imprimées.
        engine = DocumentEngine()
        builder = ContextBuilder()
        documents = {
            "devis": ("quote.html", await builder.build_quote_context(quote.id)),
            "facture": ("invoice.html", await builder.build_invoice_context(invoice.id)),
            "BL": ("delivery.html", await builder.build_delivery_context(delivery.id)),
        }
        documents_ok = True
        for label, (template, context) in documents.items():
            html = engine.render_to_html(template, context)
            has_desc = DESCRIPTION in html
            has_variant = "0,30 mm" in html
            documents_ok = documents_ok and has_desc and has_variant
            print(f"  {label:8} : description {has_desc} | variante {has_variant}")
        return 0 if (ok and ok_price and documents_ok) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
