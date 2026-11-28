"""Vérifie que le modèle choisi change réellement les documents rendus.

Contrôle de bout en bout du réglage ``doc_invoice_template`` :

* la **facture** utilise le gabarit du modèle (marqueur propre à chacun) ;
* le **devis** hérite du **socle** du modèle (identité commune) ;
* les deux modèles produisent des HTML différents — c'est ce qui manquait au
  premier contrôle, qui ne comparait que la taille des fichiers.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import sys

sys.path.insert(0, ".")

import app.main  # noqa: E402,F401

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.core.documents.context import ContextBuilder  # noqa: E402
from app.core.documents.engine import _DOC_SOCLE, DocumentEngine  # noqa: E402
from app.core.documents.templates import (  # noqa: E402
    INVOICE_TEMPLATE_SETTING,
    invoice_template_socle,
)
from app.core.services.setting_service import SettingService  # noqa: E402

#: Facture de démonstration et marqueur de mise en page propre à chaque modèle.
INVOICE_ID = 19
MARKERS = {
    "modele_1": "Matériaux de",
    "modele_2": "Montant en lettres",
}


async def _first_quote_id(session) -> int | None:
    from sqlalchemy import select

    from app.modules.sales.models.quote import Quote

    result = await session.execute(select(Quote.id).order_by(Quote.id).limit(1))
    return result.scalar_one_or_none()


def _pages(path: str) -> int:
    try:
        from pypdf import PdfReader

        return len(PdfReader(path).pages)
    except Exception:  # noqa: BLE001
        return -1


async def main() -> int:
    engine = DocumentEngine()
    failures: list[str] = []
    invoice_digests: dict[str, str] = {}
    quote_digests: dict[str, str] = {}

    async with AsyncSessionLocal() as session:
        settings = SettingService(session)
        previous = await settings.get(INVOICE_TEMPLATE_SETTING, None)
        quote_id = await _first_quote_id(session)
        try:
            for key, marker in MARKERS.items():
                await settings.set(INVOICE_TEMPLATE_SETTING, key)
                socle = invoice_template_socle(key)
                _DOC_SOCLE.set(socle)

                # --- Facture -------------------------------------------------
                ctx = await ContextBuilder().build_invoice_context(INVOICE_ID)
                template = ctx.get("invoice_template") or "invoice.html"
                html = engine.render_template(template, ctx)
                invoice_digests[key] = hashlib.sha256(html.encode("utf-8")).hexdigest()
                if marker not in html:
                    failures.append(f"{key} : marqueur « {marker} » absent de la facture")

                path = await engine.arender_invoice(INVOICE_ID)
                size = os.path.getsize(path)
                if size < 10_000:
                    failures.append(f"{key} : PDF suspicieusement petit ({size} octets)")

                # --- Devis (socle partagé) -----------------------------------
                quote_info = "—"
                if quote_id:
                    qctx = await ContextBuilder().build_quote_context(quote_id)
                    qhtml = engine.render_template("quote.html", qctx)
                    quote_digests[key] = hashlib.sha256(qhtml.encode("utf-8")).hexdigest()
                    quote_info = f"{len(qhtml)} o"
                    if key == "modele_2" and "4b2a86" not in qhtml:
                        failures.append("modele_2 : le devis n'utilise pas le socle indigo")

                print(
                    f"{key:9} facture={template:24} pages={_pages(path):<2} "
                    f"pdf={size:>7}o devis={quote_info}"
                )
        finally:
            await settings.set(INVOICE_TEMPLATE_SETTING, previous or "modele_1")
            _DOC_SOCLE.set("_model_base.html")

    # Les deux modèles doivent produire des documents distincts.
    if len(set(invoice_digests.values())) < 2:
        failures.append("les deux modèles rendent une facture identique")
    if len(quote_digests) == 2 and len(set(quote_digests.values())) < 2:
        failures.append("les deux modèles rendent un devis identique")

    if failures:
        print("\nÉCHEC :")
        for item in failures:
            print(f"  - {item}")
        return 1
    print("\nOK : chaque modèle pilote bien la facture et le socle des autres documents.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))

