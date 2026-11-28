"""Seed des unités de mesure du catalogue.

Une unité est une donnée d'entreprise : sans ce socle, le sélecteur « Unité »
du formulaire produit serait vide sur une installation neuve. Le seed est
idempotent (clé : code + entreprise) et n'écrase jamais une unité existante —
l'utilisateur peut renommer « Sac » sans que le prochain démarrage le rétablisse.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalogue.models.product import ProductUnit

logger = logging.getLogger(__name__)

#: (code, nom, symbole) — ordre d'affichage dans les sélecteurs.
DEFAULT_UNITS: list[tuple[str, str, str]] = [
    ("U", "Unité", "u"),
    ("SAC", "Sac", "sac"),
    ("PCE", "Pièce", "pc"),
    ("M", "Mètre", "m"),
    ("ML", "Mètre linéaire", "ml"),
    ("M2", "Mètre carré", "m²"),
    ("M3", "Mètre cube", "m³"),
    ("KG", "Kilogramme", "kg"),
    ("T", "Tonne", "t"),
    ("L", "Litre", "L"),
    ("BAR", "Barre", "barre"),
    ("PAL", "Palette", "pal"),
    ("ROU", "Rouleau", "rl"),
    ("BOI", "Boîte", "boîte"),
    ("LOT", "Lot", "lot"),
]


async def seed_units(session: AsyncSession, company_id: int) -> list[str]:
    """Crée les unités manquantes pour une entreprise. Retourne les créations."""
    existing = {
        code
        for code in (
            await session.execute(
                select(ProductUnit.code).where(ProductUnit.company_id == company_id)
            )
        ).scalars().all()
    }

    created: list[str] = []
    for code, name, symbol in DEFAULT_UNITS:
        if code in existing:
            continue
        try:
            # Savepoint : si un autre processus a créé la même unité entre la
            # lecture et l'insertion, seule cette ligne est annulée.
            async with session.begin_nested():
                session.add(
                    ProductUnit(
                        name=name,
                        code=code,
                        symbol=symbol,
                        is_active=True,
                        company_id=company_id,
                    )
                )
                await session.flush()
        except IntegrityError:
            logger.info(
                "Unité %s déjà présente pour l'entreprise %s (autre processus)",
                code,
                company_id,
            )
            continue
        created.append(f"{code} ({name})")

    if created:
        await session.flush()
    return created
