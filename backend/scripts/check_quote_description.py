"""Vérifie que la description de ligne sort bien sur le devis (HTML rendu)."""
from __future__ import annotations

import asyncio
import sys

sys.path.insert(0, ".")

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.core.documents.context import ContextBuilder  # noqa: E402
from app.core.documents.engine import DocumentEngine  # noqa: E402
from app.modules.sales.schemas import QuoteCreate  # noqa: E402
from app.modules.sales.services.quote_service import QuoteService  # noqa: E402


async def main() -> int:
    engine = DocumentEngine()
    description = "Tôle bac 1 étoile — livraison chantier Azaguié"
    async with AsyncSessionLocal() as session:
        service = QuoteService(session)
        quote = await service.create_quote(
            QuoteCreate(**{
                "partner_id": 1,
                "lines": [
                    {
                        "product_id": 3,
                        "sell_by_length": True,
                        "unit_price": 0,
                        "description": description,
                        "variant_value_ids": [],
                        "cuts": [{"quantity": 1, "length": 4}],
                    }
                ],
            }),
            None,
        )
        context = await ContextBuilder().build_quote_context(quote.id)
        html = engine.render_to_html("quote.html", context)
        ok_name = "Tôle emboss selflock" in html
        ok_desc = description in html
        # La description doit être une sous-ligne, pas le titre du produit.
        ok_sub_line = f'<div class="product-desc">{description}</div>' in html
        print("produit affiché :", ok_name)
        print("description présente :", ok_desc)
        print("en sous-ligne (product-desc) :", ok_sub_line)
        await session.delete(quote)
        await session.commit()
        return 0 if (ok_name and ok_desc and ok_sub_line) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
