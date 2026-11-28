"""Tarification par écarts d'attributs (lot variantes) — module pur, sans base."""
from __future__ import annotations

from dataclasses import dataclass

from app.modules.catalogue.services.variant_pricing import (
    AttributeDeltas,
    resolve_prices,
    sum_deltas,
)


@dataclass
class StubValue:
    """Valeur d'attribut minimale (ce que la base expose réellement)."""

    price_delta: float | None = 0
    price_per_meter_delta: float | None = 0
    purchase_price_delta: float | None = 0


EPAISSEUR_30 = StubValue(price_delta=2500, price_per_meter_delta=2500)
BLEU = StubValue(price_delta=500, price_per_meter_delta=500)
GRIS = StubValue(price_delta=0, price_per_meter_delta=0)
REMISE_ROUGE = StubValue(price_delta=-300, price_per_meter_delta=-300)


class TestSumDeltas:
    def test_additionne_les_ecarts(self):
        total = sum_deltas([EPAISSEUR_30, BLEU])
        assert total.unit == 3000
        assert total.per_meter == 3000

    def test_aucune_valeur_donne_zero(self):
        assert sum_deltas([]).is_zero

    def test_valeurs_neutres_ne_changent_rien(self):
        total = sum_deltas([GRIS])
        assert total.is_zero

    def test_ecarts_negatifs_acceptes(self):
        assert sum_deltas([REMISE_ROUGE]).unit == -300

    def test_valeurs_manquantes_traitees_comme_zero(self):
        total = sum_deltas([StubValue(price_delta=None, price_per_meter_delta=None)])
        assert total.unit == 0 and total.per_meter == 0


class TestResolvePrices:
    def test_sans_attribut_prix_de_base(self):
        resolved = resolve_prices(base_unit_price=6000, base_price_per_meter=6000)
        assert resolved.unit_price == 6000
        assert resolved.price_per_meter == 6000
        assert resolved.source == "base"

    def test_les_ecarts_s_ajoutent_au_prix_de_base(self):
        resolved = resolve_prices(
            base_unit_price=6000,
            base_price_per_meter=6000,
            values=[EPAISSEUR_30, BLEU],
        )
        assert resolved.unit_price == 9000
        assert resolved.price_per_meter == 9000
        assert resolved.source == "deltas"

    def test_le_prix_absolu_de_la_variante_l_emporte(self):
        resolved = resolve_prices(
            base_unit_price=6000,
            base_price_per_meter=6000,
            values=[EPAISSEUR_30, BLEU],
            override_unit_price=8500,
        )
        assert resolved.unit_price == 8500
        assert resolved.price_per_meter == 9000  # pas surchargé : écarts conservés
        assert resolved.source == "override"

    def test_prix_de_base_absent_reste_absent(self):
        """Un prix manquant ne doit jamais devenir 0 (article gratuit)."""
        resolved = resolve_prices(base_unit_price=None, values=[EPAISSEUR_30])
        assert resolved.unit_price is None

    def test_prix_jamais_negatif(self):
        cher = StubValue(price_delta=-9000)
        resolved = resolve_prices(base_unit_price=6000, values=[cher])
        assert resolved.unit_price == 0

    def test_arrondi_a_quatre_decimales(self):
        fin = StubValue(price_delta=0.00006)
        resolved = resolve_prices(base_unit_price=1, values=[fin])
        assert resolved.unit_price == 1.0001

    def test_les_ecarts_sont_exposes_pour_l_ecran(self):
        resolved = resolve_prices(base_unit_price=6000, values=[EPAISSEUR_30])
        assert resolved.deltas == AttributeDeltas(unit=2500, per_meter=2500, purchase=0)
