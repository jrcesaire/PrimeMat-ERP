"""Aperçu d'un modèle de document : un devis d'exemple imprimé puis mis en image.

L'aperçu passe par le même gabarit et le même moteur que les vrais devis : logo,
coordonnées et filigrane de l'entreprise y figurent tels qu'à l'impression. Le
client, le commercial et les lignes sont fictifs.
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


def sample_quote_context(company: Any, cgv: str = "") -> dict[str, Any]:
    """Contexte d'un devis fictif, de même forme que ``build_quote_context``."""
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
        for name, quantity, unit, price, cuts in _SAMPLE_LINES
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


def _first_page_png(pdf_path: str) -> bytes:
    import pypdfium2

    document = pypdfium2.PdfDocument(pdf_path)
    try:
        page = document[0]
        image = page.render(scale=PREVIEW_WIDTH / page.get_width()).to_pil()
        output = io.BytesIO()
        image.convert("RGB").save(output, format="PNG", optimize=True)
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


def render_template_preview(template_key: str, context: dict[str, Any]) -> bytes:
    """Première page du devis d'exemple avec ce modèle, en PNG.

    Rendu bloquant : à appeler dans un thread (``asyncio.to_thread``).
    """
    engine = _PreviewEngine()
    context = {**context, "doc_socle": invoice_template_socle(template_key)}
    key = _signature(engine, engine.render_template("quote.html", context))
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]

    with tempfile.TemporaryDirectory() as folder:
        path = engine.render_to_pdf("quote.html", context, os.path.join(folder, "apercu.pdf"))
        image = _first_page_png(path)
    _cache[key] = image
    while len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)
    return image
