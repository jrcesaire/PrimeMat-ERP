"""Résolution des attributs d'un produit — logique pure, sans accès base.

Le formulaire produit envoie des **intentions** (une propriété existante par son
identifiant, ou un libellé libre). Ce module décide, sans toucher la base :

- quelle propriété réutiliser (comparaison sans accents, sans casse) ;
- quelle propriété créer ;
- quelles valeurs manquent réellement.

Le service applique ensuite ces décisions dans la transaction du produit. La
séparation permet de tester la règle « pas de doublons dans la bibliothèque »
sans base de données.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from typing import Iterable


def normalize_label(raw: str | None) -> str:
    """Clé de comparaison d'un libellé : sans accents, sans casse, sans espaces.

    Deux saisies « Épaisseur » et « Epaisseur » (clavier, copier-coller depuis
    un tableur) désignent la même propriété : sans cette normalisation, la
    bibliothèque d'attributs se duplique silencieusement.
    """
    decomposed = unicodedata.normalize("NFKD", (raw or "").strip().casefold())
    return " ".join(
        "".join(ch for ch in decomposed if not unicodedata.combining(ch)).split()
    )


@dataclass(frozen=True)
class ExistingProperty:
    """Propriété déjà présente dans la bibliothèque de l'entreprise."""

    id: int
    name: str


@dataclass(frozen=True)
class AttributeDraft:
    """Intention saisie dans le formulaire produit."""

    property_id: int | None = None
    name: str | None = None
    values: tuple[str, ...] = ()


@dataclass
class ResolvedAttribute:
    """Décision de résolution, appliquée ensuite par le service."""

    property_id: int | None
    name: str
    values_to_add: list[str] = field(default_factory=list)
    position: int = 0


def clean_values(values: Iterable[str]) -> list[str]:
    """Nettoie une liste de valeurs : vides retirées, doublons normalisés fusionnés."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        value = (raw or "").strip()
        if not value:
            continue
        key = normalize_label(value)
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(value)
    return cleaned


def resolve_attributes(
    drafts: Iterable[AttributeDraft],
    existing: Iterable[ExistingProperty],
) -> list[ResolvedAttribute]:
    """Décide quelles propriétés réutiliser/créer et quelles valeurs ajouter.

    Lève ``ValueError`` si un identifiant de propriété est inconnu ou si une
    ligne ne porte ni identifiant ni libellé. Deux lignes visant la même
    propriété sont fusionnées (l'ordre de première apparition est conservé).
    """
    by_id = {prop.id: prop for prop in existing}
    by_name: dict[str, ExistingProperty] = {
        normalize_label(prop.name): prop for prop in by_id.values()
    }

    resolved: list[ResolvedAttribute] = []
    index_by_key: dict[str, int] = {}

    for draft in drafts:
        prop_id = draft.property_id
        name = (draft.name or "").strip()

        if prop_id is not None:
            prop = by_id.get(prop_id)
            if prop is None:
                raise ValueError(f"Propriété {prop_id} introuvable")
            name = prop.name
        else:
            if not name:
                raise ValueError("Chaque attribut doit porter un nom ou un identifiant")
            prop = by_name.get(normalize_label(name))
            if prop is not None:
                prop_id = prop.id
                name = prop.name

        key = normalize_label(name)
        if key in index_by_key:
            target = resolved[index_by_key[key]]
            for value in clean_values(draft.values):
                if normalize_label(value) not in {
                    normalize_label(item) for item in target.values_to_add
                }:
                    target.values_to_add.append(value)
            continue

        index_by_key[key] = len(resolved)
        resolved.append(
            ResolvedAttribute(
                property_id=prop_id,
                name=name,
                values_to_add=clean_values(draft.values),
                position=len(resolved),
            )
        )

    return resolved
