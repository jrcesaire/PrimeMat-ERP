"""Outils communs aux listes de devis et de commandes."""
from __future__ import annotations

from typing import Any

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import selectinload

from app.modules.crm.models.partner import Partner
from app.shared.query import normalize_search


def search_documents(stmt: Select, model: type, term: str | None) -> Select:
    """Recherche sur la référence du document, le nom ou le téléphone du client."""
    cleaned = normalize_search(term)
    if not cleaned:
        return stmt
    pattern = f"%{cleaned}%"
    partners = select(Partner.id).where(
        or_(Partner.name.ilike(pattern), Partner.phone.ilike(pattern))
    )
    return stmt.where(
        or_(model.reference.ilike(pattern), model.partner_id.in_(partners))
    )


def light_lines(lines: Any, line_model: type) -> tuple[Any, ...]:
    """Charge les lignes sans la fiche complète de chaque article.

    Une liste n'affiche que la ligne : charger le produit entraînait ses
    fournisseurs, variantes, taxes et tarifs, soit dix requêtes par page.
    """
    return (
        selectinload(lines).selectinload(line_model.cuts),
        selectinload(lines).lazyload(line_model.product),
        selectinload(lines).lazyload(line_model.variant),
    )
