"""Recherche tolérante dans le catalogue vendable.

Présélectionne les produits soumis à l'IA : elle ne voit — et ne peut choisir —
que des articles existants, actifs et vendus par l'établissement.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenant import get_current_agency
from app.modules.catalogue.models.product import Product, ProductCategory, ProductUnit
from app.modules.catalogue.models.product_agency import ProductAgency
from app.modules.catalogue.models.variant import (
    ProductProperty,
    ProductPropertyLink,
    ProductPropertyValue,
)

#: En deçà, tout le catalogue est soumis à l'IA : aucun oubli possible.
SMALL_CATALOGUE = 250

_STOPWORDS = {
    "de", "du", "des", "la", "le", "les", "a", "au", "aux", "en", "et", "pour",
    "un", "une", "d", "l", "avec", "sur",
}


def normalize(text: str | None) -> str:
    """Minuscules, sans accents ; sépare lettres et chiffres (« HA10 » → « ha 10 »)."""
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    raw = "".join(c for c in raw if not unicodedata.combining(c))
    raw = re.sub(r"(?<=\d)[.,](?=\d)", ".", raw)
    raw = re.sub(r"[^a-z0-9.]+", " ", raw)
    raw = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", raw)
    return " ".join(token.strip(".") for token in raw.split() if token.strip("."))


def _tokens(text: str) -> set[str]:
    """Mots significatifs, pluriels réduits (« barres » → « barre »)."""
    return {
        t.rstrip("sx") if t.isalpha() and len(t) > 3 else t
        for t in normalize(text).split()
        if t not in _STOPWORDS
    }


def _trigrams(text: str) -> set[str]:
    padded = f"  {text} "
    return {padded[i:i + 3] for i in range(len(padded) - 2)}


@dataclass
class CatalogueItem:
    """Vue allégée d'un produit vendable."""

    id: int
    reference: str
    name: str
    category: str | None
    unit: str | None
    sale_mode: str
    by_length: bool
    unit_length: float | None
    price: float
    #: Axe → [(identifiant de valeur, libellé)]
    attributes: dict[str, list[tuple[int, str]]] = field(default_factory=dict)
    text: str = ""

    def describe(self) -> dict:
        """Représentation envoyée au modèle."""
        data: dict = {"product_id": self.id, "ref": self.reference, "nom": self.name}
        if self.category:
            data["categorie"] = self.category
        if self.sale_mode == "length":
            data["vente"] = "au mètre linéaire : longueurs de coupe obligatoires"
        elif self.sale_mode == "dual":
            data["vente"] = f"à la pièce de {self.unit_length} m, ou en longueurs de coupe"
        else:
            data["unite_de_vente"] = self.unit or "unité"
        if self.attributes:
            data["attributs"] = {
                axis: [{"value_id": vid, "valeur": label} for vid, label in values]
                for axis, values in self.attributes.items()
            }
        return data


class CatalogueIndex:
    """Catalogue vendable chargé en mémoire pour la durée d'une requête."""

    def __init__(self, items: list[CatalogueItem]):
        self.items = items
        self.by_id = {item.id: item for item in items}
        self._tokens = {item.id: _tokens(item.text) for item in items}
        self._trigrams = {item.id: _trigrams(normalize(item.text)) for item in items}

    @classmethod
    async def load(cls, session: AsyncSession, company_id: int) -> "CatalogueIndex":
        agency_id = get_current_agency()
        # Colonnes seules : les fiches complètes restent chargées par les
        # services métier, sans objets partiels dans la session.
        products = (await session.execute(
            select(
                Product.id, Product.reference, Product.name, Product.description,
                Product.brand, Product.tags, Product.category_id, Product.sale_unit_id,
                Product.sale_mode, Product.sell_by_length, Product.unit_length,
                Product.price_per_meter, Product.selling_price, Product.override_of_id,
            )
            .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
            .where(
                Product.company_id == company_id,
                Product.enable_sales.is_(True),
                Product.status != "archived",
                or_(Product.category_id.is_(None), ProductCategory.is_active.is_(True)),
            )
            .order_by(Product.id)
        )).all()

        axes: dict[int, dict[str, list[tuple[int, str]]]] = {}
        for product_id, axis, value_id, value in (await session.execute(
            select(
                ProductPropertyLink.product_id, ProductProperty.name,
                ProductPropertyValue.id, ProductPropertyValue.value,
            )
            .join(ProductProperty, ProductProperty.id == ProductPropertyLink.property_id)
            .join(ProductPropertyValue, ProductPropertyValue.property_id == ProductProperty.id)
            .where(
                ProductPropertyLink.company_id == company_id,
                ProductProperty.is_active.is_(True),
            )
            .order_by(ProductPropertyLink.position, ProductPropertyValue.position)
        )).all():
            axes.setdefault(product_id, {}).setdefault(axis, []).append((value_id, value))

        disabled: set[int] = set()
        if agency_id is not None:
            disabled = set((await session.execute(
                select(ProductAgency.product_id).where(
                    ProductAgency.agency_id == agency_id,
                    ProductAgency.is_active.is_(False),
                )
            )).scalars().all())
        # Une surcharge d'établissement remplace la fiche partagée d'origine.
        hidden = disabled | {p.override_of_id for p in products if p.override_of_id}

        categories = dict((await session.execute(
            select(ProductCategory.id, ProductCategory.name)
            .where(ProductCategory.company_id == company_id)
        )).all())
        units = dict((await session.execute(
            select(ProductUnit.id, ProductUnit.name)
            .where(ProductUnit.company_id == company_id)
        )).all())

        items = []
        for p in products:
            if p.id in hidden:
                continue
            category = categories.get(p.category_id)
            by_length = bool(p.sell_by_length)
            items.append(CatalogueItem(
                id=p.id,
                reference=p.reference,
                name=p.name,
                category=category,
                unit=units.get(p.sale_unit_id),
                sale_mode=(p.sale_mode if p.sale_mode == "dual" else "length")
                if by_length else "unit",
                by_length=by_length,
                unit_length=float(p.unit_length) if p.unit_length else None,
                price=float((p.price_per_meter if by_length else p.selling_price) or 0),
                attributes=axes.get(p.id, {}),
                text=" ".join(filter(None, [
                    p.name, p.reference, p.brand, category, *(p.tags or []),
                    (p.description or "")[:200],
                ])),
            ))
        return cls(items)

    def search(self, query: str, limit: int = 8) -> list[CatalogueItem]:
        """Meilleurs candidats, du plus au moins proche."""
        wanted = _tokens(query)
        if not wanted:
            return []
        grams = _trigrams(normalize(query))
        scored = []
        for item in self.items:
            have = self._tokens[item.id]
            common = wanted & have
            # Un nombre identique (diamètre, épaisseur) pèse plus qu'un mot.
            weight = sum(2 if any(c.isdigit() for c in t) else 1.5 for t in common)
            total = sum(2 if any(c.isdigit() for c in t) else 1.5 for t in wanted)
            fuzzy = len(grams & self._trigrams[item.id]) / max(len(grams), 1)
            score = weight / total + 0.6 * fuzzy
            if score > 0.25:
                scored.append((score, item))
        scored.sort(key=lambda pair: -pair[0])
        return [item for _, item in scored[:limit]]

    def shortlist(self, queries: list[str], forced: set[int]) -> list[CatalogueItem]:
        """Produits soumis à l'IA pour un ensemble de lignes."""
        if len(self.items) <= SMALL_CATALOGUE:
            return self.items
        ids = {item.id for query in queries for item in self.search(query)} | forced
        return [item for item in self.items if item.id in ids]
