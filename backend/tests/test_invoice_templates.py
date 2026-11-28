"""Catalogue des modèles de documents : clé stable, repli, gabarits et socle."""
from __future__ import annotations

import os

import pytest

from app.core.documents.engine import _DOC_SOCLE, TEMPLATE_DIR, DocumentEngine
from app.core.documents.templates import (
    DEFAULT_INVOICE_TEMPLATE,
    INVOICE_TEMPLATES,
    SOCLE_ALIAS,
    invoice_template_file,
    invoice_template_key,
    invoice_template_options,
    invoice_template_socle,
)


def test_default_is_modele_1() -> None:
    assert DEFAULT_INVOICE_TEMPLATE == "modele_1"
    assert invoice_template_key(None) == "modele_1"
    assert invoice_template_file(None) == "invoice.html"
    assert invoice_template_socle(None) == SOCLE_ALIAS


def test_known_keys_map_to_their_file() -> None:
    assert invoice_template_file("modele_1") == "invoice.html"
    assert invoice_template_file("modele_2") == "invoice_modele_2.html"


def test_known_keys_map_to_their_socle() -> None:
    assert invoice_template_socle("modele_1") == "_model_base.html"
    assert invoice_template_socle("modele_2") == "_model_base_modele_2.html"


@pytest.mark.parametrize("value", ["", "   ", "modele_3", "invoice.html", None, 42, []])
def test_unknown_or_broken_value_falls_back(value: object) -> None:
    # Une valeur illisible ne doit jamais empêcher l'impression.
    assert invoice_template_key(value) == DEFAULT_INVOICE_TEMPLATE
    assert invoice_template_file(value) == INVOICE_TEMPLATES[DEFAULT_INVOICE_TEMPLATE]["file"]
    assert invoice_template_socle(value) == SOCLE_ALIAS


def test_value_is_trimmed_before_lookup() -> None:
    assert invoice_template_key("  modele_2 \n") == "modele_2"


def test_options_expose_value_label_and_description() -> None:
    options = invoice_template_options()
    assert [o["value"] for o in options] == list(INVOICE_TEMPLATES)
    assert all(o["label"] and o["description"] for o in options)
    assert {o["value"] for o in options} == set(INVOICE_TEMPLATES)


def test_labels_are_not_used_as_keys() -> None:
    # Les libellés restent modifiables : seule la clé est persistée.
    assert "Modèle 2" not in INVOICE_TEMPLATES
    assert invoice_template_key("Modèle 2") == DEFAULT_INVOICE_TEMPLATE


def test_every_template_file_exists() -> None:
    for meta in INVOICE_TEMPLATES.values():
        assert os.path.isfile(os.path.join(TEMPLATE_DIR, meta["file"]))
        assert os.path.isfile(os.path.join(TEMPLATE_DIR, meta["socle"]))


@pytest.mark.parametrize(
    "name",
    ["invoice.html", "quote.html", "delivery.html", "receipt.html", "purchase_order.html"],
)
def test_shared_templates_use_the_dynamic_socle(name: str) -> None:
    """Aucun gabarit ne doit figer ``_model_base.html`` : sinon le modèle 2 ne
    s'appliquerait pas aux autres documents."""
    source = open(os.path.join(TEMPLATE_DIR, name), encoding="utf-8").read()
    assert "doc_socle" in source
    assert 'include "_model_base.html"' not in source


def test_render_template_injects_the_selected_socle(tmp_path) -> None:
    """Le socle rendu suit le modèle actif, sans redémarrage."""
    (tmp_path / "_model_base.html").write_text(".x{color:#1111ff}", encoding="utf-8")
    (tmp_path / "socle_autre.html").write_text(".x{color:#2222ff}", encoding="utf-8")
    (tmp_path / "doc.html").write_text(
        '{% include doc_socle|default("_model_base.html") %}', encoding="utf-8"
    )
    engine = DocumentEngine(template_dir=str(tmp_path))

    # Modèle 1 (par défaut) : le socle historique est utilisé.
    assert "#1111ff" in engine.render_template("doc.html", {})

    # Modèle 2 : le socle du modèle est injecté.
    token = _DOC_SOCLE.set("socle_autre.html")
    try:
        assert "#2222ff" in engine.render_template("doc.html", {})
    finally:
        _DOC_SOCLE.reset(token)

    # Retour au modèle 1 : plus aucune trace du socle du modèle 2.
    html = engine.render_template("doc.html", {})
    assert "#1111ff" in html and "#2222ff" not in html


def test_nested_render_does_not_leak_the_socle(tmp_path) -> None:
    """Le ``ContextVar`` est réinitialisé : deux modèles ne se contaminent pas."""
    (tmp_path / "_model_base.html").write_text(".x{color:#1111ff}", encoding="utf-8")
    (tmp_path / "socle_autre.html").write_text(".x{color:#2222ff}", encoding="utf-8")
    (tmp_path / "doc.html").write_text('{% include doc_socle %}', encoding="utf-8")
    engine = DocumentEngine(template_dir=str(tmp_path))

    token = _DOC_SOCLE.set("socle_autre.html")
    try:
        assert "#2222ff" in engine.render_template("doc.html", {})
    finally:
        _DOC_SOCLE.reset(token)

    assert _DOC_SOCLE.get() == SOCLE_ALIAS
    assert "#1111ff" in engine.render_template("doc.html", {})



def test_model_2_keeps_the_original_logo_shape() -> None:
    """Le logo n'est ni recadré ni masqué : forme d'origine, hauteur du modèle 1.

    Exigence métier : un logo fourni par le client doit être imprimé tel quel.
    Une découpe circulaire (``border-radius: 50%``) ou un cadre de taille fixe
    dénaturerait le fichier d'origine.
    """
    source = open(
        os.path.join(TEMPLATE_DIR, "invoice_modele_2.html"), encoding="utf-8"
    ).read()
    assert ".m2-logo-img { height: 20mm; width: auto;" in source
    assert "border-radius: 50%" not in source
    assert "object-fit: contain" not in source
    # Le repli monogramme reprend le gabarit du modèle 1 (20 × 20 mm, coins 2 mm).
    assert ".m2-logo-mark" in source
    assert "width: 20mm; height: 20mm; border-radius: 2mm;" in source


def test_model_2_socle_covers_every_shared_class() -> None:
    """Le socle du modèle 2 doit styler les mêmes classes que celui du modèle 1."""
    classes = (
        ".model-head",
        ".model-head-top",
        ".model-head-main",
        ".model-brand",
        ".model-dots",
        ".model-title",
        ".model-ref",
        ".model-meta",
        ".model-dates",
        ".model-card",
        ".model-section-title",
        ".model-items",
        ".model-pay-total",
        ".model-totals",
        ".model-note",
        ".model-terms",
        ".model-terms-sign",
        ".model-footer",
    )
    base = open(os.path.join(TEMPLATE_DIR, "_model_base.html"), encoding="utf-8").read()
    modele_2 = open(
        os.path.join(TEMPLATE_DIR, "_model_base_modele_2.html"), encoding="utf-8"
    ).read()
    missing = [cls for cls in classes if cls not in modele_2 or cls not in base]
    assert missing == []
    # Le marqueur d'injection des polices est indispensable (aucun accès réseau).
    assert "/*__OPEN_SANS_FACES__*/" in modele_2
