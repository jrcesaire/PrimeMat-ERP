"""Normalisation E.164 des numéros (canal WhatsApp — lot L3)."""
from __future__ import annotations

import pytest

from app.shared.phone import format_phone_display, normalize_phone


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("07 07 07 07 07", "+2250707070707"),
        ("0707070707", "+2250707070707"),
        ("+225 07 07 07 07 07", "+2250707070707"),
        ("+2250707070707", "+2250707070707"),
        ("00225 07 07 07 07 07", "+2250707070707"),
        ("07.07.07.07.07", "+2250707070707"),
        ("07-07-07-07-07", "+2250707070707"),
        ("(07) 07 07 07 07", "+2250707070707"),
        ("2250707070707", "+2250707070707"),
    ],
)
def test_normalise_les_numeros_ivoiriens(raw: str, expected: str) -> None:
    result = normalize_phone(raw)
    assert result.ok, result.error
    assert result.value == expected


def test_conserve_un_numero_international_etranger() -> None:
    result = normalize_phone("+33 6 12 34 56 78", "+225")
    assert result.value == "+33612345678"


def test_utilise_l_indicatif_fourni() -> None:
    result = normalize_phone("06 12 34 56 78", "+33")
    assert result.value == "+33612345678"


def test_refuse_un_numero_trop_court() -> None:
    result = normalize_phone("1234")
    assert not result.ok
    assert "invalide" in (result.error or "")


def test_refuse_un_numero_absent() -> None:
    assert not normalize_phone(None).ok
    assert not normalize_phone("   ").ok


def test_indique_l_erreur_si_l_indicatif_par_defaut_est_vide() -> None:
    result = normalize_phone("0707070707", "")
    assert not result.ok


def test_affichage_ivoirien_groupe_par_deux() -> None:
    assert format_phone_display("+2250707070707") == "+225 07 07 07 07 07"


def test_affichage_sans_numero() -> None:
    assert format_phone_display(None) == ""
