"""
Surcharge locale du socle — *copy-on-write* (D-06).

Les données du socle (tiers, catalogue) appartiennent à l'**entreprise** :
leur ``agency_id`` reste ``NULL``, elles sont donc visibles de tous ses
établissements.

Lorsqu'un établissement modifie une de ces données, on ne touche **jamais** la
ligne partagée : une **copie locale** est créée (``agency_id`` = établissement
actif, ``override_of_id`` = ligne socle d'origine), puis modifiée. Les autres
établissements continuent de voir la version groupe.

Conventions :

- ``agency_id IS NULL`` et ``override_of_id IS NULL`` → ligne du socle ;
- ``agency_id = X`` et ``override_of_id = <socle>`` → surcharge de X ;
- une surcharge pointe toujours vers la **racine** socle (pas d'empilement) ;
- « rétablir la version groupe » supprime la surcharge.
"""
from __future__ import annotations

from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

#: Colonnes techniques jamais recopiées.
SKIPPED_COLUMNS: frozenset[str] = frozenset(
    {"id", "created_at", "updated_at", "created_by", "updated_by",
     "agency_id", "override_of_id"}
)


def copyable_values(source: Any) -> dict[str, Any]:
    """Valeurs métier d'une ligne socle, prêtes à composer une copie."""
    return {
        column.name: getattr(source, column.name)
        for column in source.__table__.columns
        if column.name not in SKIPPED_COLUMNS
    }


async def local_override(
    session: AsyncSession, model: type, socle_id: int, agency_id: int
) -> Any | None:
    """Surcharge locale existante pour une ligne socle donnée."""
    result = await session.execute(
        select(model).where(
            model.override_of_id == socle_id,
            model.agency_id == agency_id,
        )
    )
    return result.scalars().first()


async def ensure_local_copy(
    session: AsyncSession, model: type, source: Any, agency_id: int
) -> Any:
    """Retourne la surcharge locale de ``source``, en la créant au besoin.

    ``source`` peut être une ligne socle ou une surcharge : on remonte toujours
    à la racine pour éviter les chaînes de copies.
    """
    root_id = int(getattr(source, "override_of_id", None) or source.id)
    existing = await local_override(session, model, root_id, agency_id)
    if existing is not None:
        return existing

    copy = model(**copyable_values(source))
    copy.agency_id = agency_id
    copy.override_of_id = root_id
    session.add(copy)
    await session.flush()
    return copy


async def restore_group_version(
    session: AsyncSession, model: type, socle_id: int, agency_id: int
) -> bool:
    """Supprime la surcharge locale (retour à la version groupe)."""
    override = await local_override(session, model, socle_id, agency_id)
    if override is None:
        return False
    await session.delete(override)
    await session.flush()
    return True


async def overridden_socle_ids(
    session: AsyncSession, model: type, agency_id: int
) -> set[int]:
    """Identifiants des lignes socle surchargées par cet établissement."""
    result = await session.execute(
        select(model.override_of_id).where(
            model.agency_id == agency_id,
            model.override_of_id.is_not(None),
        )
    )
    return {row[0] for row in result.fetchall()}


def hide_overridden(rows: Sequence[Any], overridden: set[int]) -> list[Any]:
    """Retire de la liste les lignes socle remplacées par une surcharge locale.

    Les surcharges elles-mêmes sont conservées : l'utilisateur voit sa version.
    """
    return [
        row
        for row in rows
        if not (getattr(row, "agency_id", None) is None and row.id in overridden)
    ]
