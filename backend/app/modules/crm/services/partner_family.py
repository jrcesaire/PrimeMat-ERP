"""Fiches d'un même tiers : commune au groupe et locales aux établissements."""
from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenant import INCLUDE_ALL_AGENCIES
from app.modules.crm.models.partner import Partner


async def partner_family(session: AsyncSession, partner: Partner) -> list[int]:
    """Identifiants de toutes les fiches d'un même tiers.

    Un établissement qui modifie une fiche commune en obtient une copie locale :
    pour la comptabilité, c'est toujours le même tiers.
    """
    root_id = partner.override_of_id or partner.id
    rows = await session.execute(
        select(Partner.id)
        .where(or_(Partner.id == root_id, Partner.override_of_id == root_id))
        .execution_options(**{INCLUDE_ALL_AGENCIES: True})
    )
    return sorted({partner.id, *rows.scalars()})
