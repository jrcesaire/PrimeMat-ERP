"""Recherche et tri contrôlés pour les listes paginées (lot L7).

Deux garde-fous, volontairement simples :

- **liste blanche** : seules les colonnes déclarées par la ressource sont
  triables ou interrogeables — aucun `getattr` libre depuis la requête ;
- **normalisation** : la recherche est insensible à la casse, les caractères
  vides sont ignorés et le sens de tri est validé (`asc` / `desc`).

Les fonctions restent génériques : chaque routeur fournit son dictionnaire de
colonnes autorisées, ce qui rend l'ajout d'une ressource explicite.
"""
from __future__ import annotations

from typing import Any, Literal, Sequence

from sqlalchemy import Select, asc, desc, func, or_, select

SortOrder = Literal["asc", "desc"]

#: Longueur minimale d'un terme de recherche (évite les requêtes inutiles).
MIN_SEARCH_LENGTH = 2


def normalize_search(term: str | None) -> str | None:
    """Nettoie un terme de recherche ; ``None`` si trop court."""
    if term is None:
        return None
    cleaned = term.strip()
    if len(cleaned) < MIN_SEARCH_LENGTH:
        return None
    return cleaned


def apply_search(
    stmt: Select,
    columns: Sequence[Any],
    term: str | None,
) -> Select:
    """Ajoute un ``ILIKE %term%`` en OR sur les colonnes autorisées."""
    cleaned = normalize_search(term)
    if not cleaned or not columns:
        return stmt
    pattern = f"%{cleaned}%"
    return stmt.where(or_(*[column.ilike(pattern) for column in columns]))


def apply_sort(
    stmt: Select,
    allowed: dict[str, Any],
    sort: str | None,
    order: SortOrder = "desc",
    default_column: Any | None = None,
) -> Select:
    """Applique un tri sur une colonne autorisée.

    Un champ inconnu est **ignoré** (et non rejeté) : la liste reste utilisable
    même si le frontend envoie une colonne obsolète. La validation stricte est
    faite en amont par la signature `Literal` des routeurs.
    """
    column = allowed.get(sort or "")
    if column is None:
        column = default_column
    if column is None:
        return stmt
    direction = asc if order == "asc" else desc
    stmt = stmt.order_by(direction(column))
    # À valeur égale, l'ordre serait libre d'une page à l'autre : une ligne
    # apparaîtrait deux fois et une autre jamais. L'identifiant départage.
    identifier = getattr(getattr(column, "class_", None), "id", None)
    if identifier is not None and identifier is not column:
        stmt = stmt.order_by(direction(identifier))
    return stmt


def count_query(stmt: Select) -> Select:
    """Transforme une requête en comptage (``COUNT(*)`` sur la sous-requête).

    Le comptage passe **obligatoirement par une sous-requête**. L'ancienne
    version remplaçait les colonnes par ``func.count()``, ce qui faisait
    disparaître la clause ``FROM`` — celle-ci étant déduite des colonnes
    sélectionnées. SQLite répondait alors ``1`` à toutes les listes : les
    totaux de la pagination (``X-Total-Count``) étaient faux partout où le
    helper était utilisé.

    La sous-requête conserve au contraire les jointures, les filtres et les
    regroupements de la requête d'origine.
    """
    return select(func.count()).select_from(stmt.order_by(None).subquery())

