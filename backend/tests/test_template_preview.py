"""Aperçu d'un modèle de document : vrai gabarit, données fictives, filigrane à jour."""
from __future__ import annotations

import asyncio
import io
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from PIL import Image

from app.core.api.document_templates import preview_invoice_template
from app.core.documents import preview
from app.core.documents.engine import DocumentEngine
from app.core.documents.templates import INVOICE_TEMPLATES

COMPANY = SimpleNamespace(
    name="Entreprise Témoin", logo=None, phone="01 02 03 04 05", email=None,
    address={"city": "Abidjan"}, rccm=None, ncc="NCC-TEMOIN", share_capital=None,
    currency_code="XOF",
)


class _Vide:
    """Session où rien n'existe."""

    async def get(self, *_):
        return None

    async def execute(self, *_):
        return SimpleNamespace(scalar_one_or_none=lambda: None, scalars=lambda: [])


@pytest.fixture(autouse=True)
def _cache_vide():
    preview._cache.clear()
    yield
    preview._cache.clear()


@pytest.fixture
def rendus(monkeypatch, tmp_path):
    """Remplace l'impression par une page blanche et compte les rendus."""
    from reportlab.pdfgen import canvas

    calls: list[str] = []
    monkeypatch.setattr(DocumentEngine, "_watermark_file", lambda self: None)

    def fake(self, template, context, output_path, *args, **kwargs):
        calls.append(context.get("doc_socle", template))
        page = canvas.Canvas(output_path)
        page.drawString(50, 50, "page")
        page.save()
        return output_path

    monkeypatch.setattr(DocumentEngine, "render_to_pdf", fake)
    return calls


def test_contexte_complet_pour_le_gabarit() -> None:
    html = DocumentEngine().render_template("quote.html", preview.sample_quote_context(COMPANY, "Mes CGV"))
    for expected in ("Entreprise Témoin", "NCC-TEMOIN", "13 feuilles de 9,50 m", "XOF", "Mes CGV"):
        assert expected in html


def test_total_egal_a_la_somme_des_lignes() -> None:
    context = preview.sample_quote_context(COMPANY)
    assert context["quote"].amount_total == sum(l.subtotal for l in context["lines"]) == 486_750


def test_sans_entreprise() -> None:
    assert DocumentEngine().render_template("quote.html", preview.sample_quote_context(None))


def test_image_png_et_cache_par_modele(rendus) -> None:
    context = preview.sample_quote_context(COMPANY)
    images = {key: preview.render_template_preview(key, context) for key in INVOICE_TEMPLATES}
    preview.render_template_preview("modele_1", context)
    assert rendus == ["_model_base.html", "_model_base_modele_2.html", "quote_design.html"]
    assert len(rendus) == len(INVOICE_TEMPLATES)
    with Image.open(io.BytesIO(images["modele_1"])) as image:
        assert image.format == "PNG"
        assert abs(image.width - preview.PREVIEW_WIDTH) <= 1


def test_le_filigrane_et_l_entreprise_renouvellent_l_image(rendus, monkeypatch, tmp_path) -> None:
    context = preview.sample_quote_context(COMPANY)
    preview.render_template_preview("modele_1", context)
    watermark = tmp_path / "watermark.png"
    watermark.write_bytes(b"x")
    monkeypatch.setattr(DocumentEngine, "_watermark_file", lambda self: str(watermark))
    monkeypatch.setattr(DocumentEngine, "_watermark_saturation", lambda self: 1.0)
    for opacity in (0.1, 0.2):
        monkeypatch.setattr(DocumentEngine, "_watermark_opacity", lambda self, o=opacity: o)
        preview.render_template_preview("modele_1", context)
    other = SimpleNamespace(**{**vars(COMPANY), "name": "Autre"})
    preview.render_template_preview("modele_1", preview.sample_quote_context(other))
    assert len(rendus) == 4


def test_modele_inconnu() -> None:
    with pytest.raises(HTTPException) as error:
        asyncio.run(preview_invoice_template(_Vide(), "modele_x", SimpleNamespace(company_id=1)))
    assert error.value.status_code == 404


def test_moteur_en_panne_ni_repli_ni_cache(monkeypatch) -> None:
    def broken(self, html, page_width=None):
        raise MemoryError

    monkeypatch.setattr(DocumentEngine, "_watermark_file", lambda self: None)
    monkeypatch.setattr(DocumentEngine, "_render_with_chromium", broken)
    with pytest.raises(preview.PreviewUnavailable):
        preview.render_template_preview("modele_1", preview.sample_quote_context(COMPANY))
    assert not preview._cache
