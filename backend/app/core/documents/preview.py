"""Aperçu d'un modèle de document : un devis d'exemple imprimé puis mis en image.

L'aperçu passe par le même gabarit et le même moteur que les vrais devis : logo,
coordonnées et filigrane de l'entreprise y figurent tels qu'à l'impression. La
succursale, le client, le commercial et les lignes sont fictifs.
"""
from __future__ import annotations

import hashlib
import io
import os
import tempfile
from collections import OrderedDict
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any

from app.core.documents.engine import DocumentEngine
from app.core.documents.naming import document_title
from app.core.documents.payment import sample_payment_info
from app.core.documents.templates import invoice_template_socle

SAMPLE_REFERENCE = "DEV-000000"

#: Largeur de l'image en pixels : nette en grand, légère à charger.
PREVIEW_WIDTH = 1200

#: Aperçus gardés en mémoire ; la clé change avec le contenu et le filigrane.
_CACHE_SIZE = 16
_cache: OrderedDict[str, bytes] = OrderedDict()

#: Désignation, quantité, unité, prix unitaire, coupes (nombre, longueur).
_SAMPLE_LINES = (
    ("Tôle bac en acier galvanisé, 0,30 mm, vert", 123.5, "ml", 2500, ((13, 9.5),)),
    ("Faîtière (vert)", 24, "ml", 2000, ()),
    ("Tirefond N° 100", 5, "paquet", 10000, ()),
    ("Livraison", 1, "unité", 80000, ()),
)


class PreviewUnavailable(RuntimeError):
    """Le moteur d'impression n'a pas pu produire la page."""


class _PreviewEngine(DocumentEngine):
    """Moteur sans repli : xhtml2pdf simplifie la page et tromperait sur le modèle."""

    def _render_pdf_bytes(self, html: str, page_width: str | None = None) -> bytes:
        try:
            return self._render_with_chromium(html, page_width)
        except Exception as exc:  # noqa: BLE001 — toute panne du moteur
            raise PreviewUnavailable("Moteur d'impression indisponible") from exc


def sample_quote_context(
    company: Any, cgv: str = "", *, long: bool = False
) -> dict[str, Any]:
    """Contexte d'un devis fictif, de même forme que ``build_quote_context``.

    ``long`` : assez de lignes pour voir la deuxième page.
    """
    lines = [
        SimpleNamespace(
            product=None,
            description=name,
            variant_name=None,
            section_name=None,
            quantity=quantity,
            unit=unit,
            unit_price=price,
            subtotal=quantity * price,
            cuts=[SimpleNamespace(quantity=n, length=length) for n, length in cuts],
        )
        for name, quantity, unit, price, cuts in _SAMPLE_LINES * (8 if long else 1)
    ]
    total = sum(line.subtotal for line in lines)
    today = date.today()
    return {
        "quote": SimpleNamespace(
            reference=SAMPLE_REFERENCE,
            quote_date=today,
            created_at=None,
            valid_until=today + timedelta(days=30),
            billing_address="Adresse du client",
            terms=None,
            amount_untaxed=total,
            discount_amount=0,
            tax_amount=0,
            shipping_included=False,
            shipping_amount=0,
            amount_total=total,
        ),
        "company": company,
        "payment_details": sample_payment_info(company),
        "branch": SimpleNamespace(
            name="Nom de la succursale",
            address={"street": "Adresse de la succursale"},
            phone="00 00 00 00 00",
            email=None,
        ),
        "partner": SimpleNamespace(
            name="Client d'exemple", address=None, phone="00 00 00 00 00", email=None
        ),
        "salesperson": SimpleNamespace(
            full_name="Nom du commercial",
            first_name=None,
            last_name=None,
            phone="00 00 00 00 00",
            email=None,
        ),
        "lines": lines,
        "currency": getattr(company, "currency_code", None) or "FCFA",
        "document_type": "quote",
        "cgv": cgv,
        "doc_title": document_title("quote", SAMPLE_REFERENCE),
    }


def _pages_png(pdf_path: str, count: int) -> bytes:
    """Les premières pages, l'une sous l'autre."""
    import pypdfium2
    from PIL import Image

    document = pypdfium2.PdfDocument(pdf_path)
    try:
        pages = [
            document[index]
            .render(scale=PREVIEW_WIDTH / document[index].get_width())
            .to_pil()
            .convert("RGB")
            for index in range(min(count, len(document)))
        ]
        gap = 24
        height = sum(page.height for page in pages) + gap * (len(pages) - 1)
        image = Image.new("RGB", (pages[0].width, height), "#8a94a6")
        top = 0
        for page in pages:
            image.paste(page, (0, top))
            top += page.height + gap
        output = io.BytesIO()
        image.save(output, format="PNG", optimize=True)
        return output.getvalue()
    finally:
        document.close()


def _signature(engine: DocumentEngine, html: str) -> str:
    """Empreinte de tout ce qui change l'image : page et réglages du filigrane."""
    parts = [html]
    watermark = engine._watermark_file()
    if watermark:
        stat = os.stat(watermark)
        parts += [
            str(stat.st_mtime_ns),
            str(stat.st_size),
            str(engine._watermark_opacity()),
            str(engine._watermark_saturation()),
        ]
    return hashlib.sha256("\0".join(parts).encode("utf-8")).hexdigest()


def render_template_preview(
    template_key: str, context: dict[str, Any], pages: int = 1
) -> bytes:
    """Première(s) page(s) du devis d'exemple avec ce modèle, en PNG.

    ``design`` dans le contexte prime sur ``template_key``, comme à l'impression.
    Rendu bloquant : à appeler dans un thread (``asyncio.to_thread``).
    """
    engine = _PreviewEngine()
    context = {**context, "doc_socle": invoice_template_socle(template_key)}
    key = f"{pages}:" + _signature(engine, engine.render_template(*engine.quote_source(context)))
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]

    with tempfile.TemporaryDirectory() as folder:
        path = engine.render_quote_pdf(context, os.path.join(folder, "apercu.pdf"))
        image = _pages_png(path, pages)
    _cache[key] = image
    while len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)
    return image
