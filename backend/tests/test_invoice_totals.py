"""Facture : recalcul des totaux après édition (lignes + forfaits de pied).

La TVA porte sur les marchandises uniquement : l'expédition et la remise
globale sont des forfaits de pied de facture (positions 9998/9999), hors
assiette — même convention que le devis.
"""
from __future__ import annotations

import pytest

from app.modules.invoicing.models.invoice import InvoiceLine
from app.modules.invoicing.services.invoice_service import (
    FOOTER_DISCOUNT_POSITION,
    FOOTER_SHIPPING_POSITION,
    compute_invoice_totals,
)


def _line(subtotal: float, position: int = 0) -> InvoiceLine:
    """Ligne en mémoire : seul le sous-total compte pour les totaux."""
    return InvoiceLine(
        quantity=1,
        unit_price=subtotal,
        subtotal=subtotal,
        position=position,
    )


def test_la_remise_reduit_l_assiette_mais_pas_l_expedition() -> None:
    """Marchandises 100 000 + port 5 000 − remise 10 000, TVA 18 %.

    Même règle que le devis : TVA = (HT − remise) × 18 % = 16 200.
    """
    lines = [
        _line(100_000),
        _line(5_000, FOOTER_SHIPPING_POSITION),
        _line(-10_000, FOOTER_DISCOUNT_POSITION),
    ]

    untaxed, tax, total = compute_invoice_totals(lines, 18)

    assert untaxed == pytest.approx(95_000)
    assert tax == pytest.approx(16_200)
    assert total == pytest.approx(111_200)


def test_sans_forfait_la_tva_s_applique_a_tout() -> None:
    untaxed, tax, total = compute_invoice_totals([_line(50_000)], 10)

    assert untaxed == pytest.approx(50_000)
    assert tax == pytest.approx(5_000)
    assert total == pytest.approx(55_000)


def test_taux_zero_ne_genere_aucune_taxe() -> None:
    lines = [_line(20_000), _line(2_000, FOOTER_SHIPPING_POSITION)]

    untaxed, tax, total = compute_invoice_totals(lines, 0)

    assert untaxed == pytest.approx(22_000)
    assert tax == pytest.approx(0)
    assert total == pytest.approx(22_000)


def test_facture_vide_reste_a_zero() -> None:
    assert compute_invoice_totals([], 18) == (0, 0, 0)
