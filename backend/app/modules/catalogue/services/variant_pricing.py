"""Tarification d'une combinaison d'attributs (lot variantes).

Trois règles, dans cet ordre :

1. **Aucun attribut coché** → prix du produit de base. C'est le cas
   « attributs non précisés » d'une ligne de devis : on vend le produit sans
   figer de couleur ni d'épaisseur, et la ligne reste facturable.
2. **Écarts par valeur** → le prix est la somme du prix de base et des écarts
   portés par chaque valeur cochée. Une tôle de base à 6 000 FCFA/m² avec
   « ép. 0,30 (+2 500) » et « Bleu (+500) » vaut 9 000 FCFA/m², sans avoir à
   créer ni tarifer les 24 combinaisons possibles.
3. **Prix absolu sur la combinaison** → si une variante générée pour ces
   valeurs exactes définit un prix, il l'emporte. C'est l'exception
   commerciale (prix négocié sur une référence précise, promotion sur une
   couleur). Un override partiel est permis : une variante peut fixer
   seulement le prix au mètre et laisser l'unité au calcul par écarts.

Le module est **pur** (aucun accès base ni session) : il est testable
directement et peut être appelé aussi bien par le devis que par les commandes
ou le point de vente.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Protocol

#: Précision monétaire des colonnes (``Numeric(12, 4)``).
PRICE_PRECISION = 4


class _ValueLike(Protocol):
    """Ce qu'une valeur d'attribut doit exposer pour être tarifée."""

    price_delta: float | None
    price_per_meter_delta: float | None
    purchase_price_delta: float | None


def _as_float(raw: object) -> float:
    """Convertit un ``Decimal``/``None`` en flottant utilisable."""
    if raw is None:
        return 0.0
    try:
        return float(raw)
    except (TypeError, ValueError):
        return 0.0


def _round(value: float) -> float:
    return round(value, PRICE_PRECISION)


@dataclass(frozen=True)
class AttributeDeltas:
    """Somme des écarts portés par les valeurs cochées."""

    unit: float = 0.0
    per_meter: float = 0.0
    purchase: float = 0.0

    @property
    def is_zero(self) -> bool:
        return not (self.unit or self.per_meter or self.purchase)

    def __add__(self, other: "AttributeDeltas") -> "AttributeDeltas":
        return AttributeDeltas(
            unit=self.unit + other.unit,
            per_meter=self.per_meter + other.per_meter,
            purchase=self.purchase + other.purchase,
        )


def sum_deltas(values: Iterable[_ValueLike]) -> AttributeDeltas:
    """Additionne les écarts de plusieurs valeurs d'attributs."""
    total = AttributeDeltas()
    for value in values:
        total = total + AttributeDeltas(
            unit=_as_float(getattr(value, "price_delta", 0)),
            per_meter=_as_float(getattr(value, "price_per_meter_delta", 0)),
            purchase=_as_float(getattr(value, "purchase_price_delta", 0)),
        )
    return AttributeDeltas(
        unit=_round(total.unit),
        per_meter=_round(total.per_meter),
        purchase=_round(total.purchase),
    )


@dataclass(frozen=True)
class ResolvedPrice:
    """Prix retenus pour une ligne, et l'origine du calcul.

    ``source`` vaut ``base`` (aucun attribut), ``deltas`` (somme des écarts)
    ou ``override`` (prix absolu d'une variante existante). L'écran s'en sert
    pour expliquer le prix au vendeur ; le serveur reste seul juge.
    """

    unit_price: float | None
    price_per_meter: float | None
    purchase_price: float | None
    source: str
    deltas: AttributeDeltas


def resolve_prices(
    *,
    base_unit_price: float | None,
    base_price_per_meter: float | None = None,
    base_purchase_price: float | None = None,
    values: Iterable[_ValueLike] = (),
    override_unit_price: float | None = None,
    override_price_per_meter: float | None = None,
    override_purchase_price: float | None = None,
) -> ResolvedPrice:
    """Calcule le prix d'une ligne à partir des attributs cochés.

    Un prix de base absent (``None``) reste absent : on ne transforme pas une
    donnée manquante en 0, ce qui afficherait un article gratuit. Les écarts
    ne s'appliquent qu'à un prix existant ; un prix négatif est ramené à 0.
    """
    values = list(values)
    deltas = sum_deltas(values)

    if not values:
        return ResolvedPrice(
            unit_price=base_unit_price,
            price_per_meter=base_price_per_meter,
            purchase_price=base_purchase_price,
            source="base",
            deltas=deltas,
        )

    def _apply(base: float | None, delta: float) -> float | None:
        if base is None:
            return None
        return _round(max(base + delta, 0.0))

    unit = _apply(_as_float(base_unit_price) if base_unit_price is not None else None, deltas.unit)
    meter = _apply(
        _as_float(base_price_per_meter) if base_price_per_meter is not None else None,
        deltas.per_meter,
    )
    purchase = _apply(
        _as_float(base_purchase_price) if base_purchase_price is not None else None,
        deltas.purchase,
    )

    overridden = False
    if override_unit_price is not None:
        unit, overridden = _round(float(override_unit_price)), True
    if override_price_per_meter is not None:
        meter, overridden = _round(float(override_price_per_meter)), True
    if override_purchase_price is not None:
        purchase, overridden = _round(float(override_purchase_price)), True

    return ResolvedPrice(
        unit_price=unit,
        price_per_meter=meter,
        purchase_price=purchase,
        source="override" if overridden else "deltas",
        deltas=deltas,
    )
