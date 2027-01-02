"""Modèles de devis de l'entreprise : clé de réglage, lecture et repli.

Le réglage ``doc_invoice_template`` porte soit la clé d'un modèle fourni
(``modele_1``…), soit ``perso_<id>`` pour un modèle dessiné dans l'éditeur. Un
modèle dessiné ne sert qu'aux devis : les autres documents gardent le modèle
fourni indiqué par ``base``.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select

from app.core.documents.design import Design
from app.core.documents.templates import INVOICE_TEMPLATE_SETTING, invoice_template_key
from app.core.models.document_template import DocumentTemplate

logger = logging.getLogger(__name__)

_KEY = re.compile(r"^perso_(\d{1,9})$")


def custom_key(template: DocumentTemplate) -> str:
    return f"perso_{template.id}"


def custom_id(raw: object) -> int | None:
    match = _KEY.match(raw.strip()) if isinstance(raw, str) else None
    return int(match.group(1)) if match else None


async def load_custom(
    session: Any, raw: object, company_id: int | None
) -> DocumentTemplate | None:
    """Modèle dessiné de cette entreprise, ``None`` si la clé n'en désigne pas."""
    template_id = custom_id(raw)
    if template_id is None or company_id is None:
        return None
    return (
        await session.execute(
            select(DocumentTemplate).where(
                DocumentTemplate.id == template_id, DocumentTemplate.company_id == company_id
            )
        )
    ).scalar_one_or_none()


async def builtin_key(session: Any, raw: object) -> str:
    """Modèle fourni à appliquer aux documents autres que les devis."""
    template_id = custom_id(raw)
    if template_id is not None:
        raw = await session.scalar(
            select(DocumentTemplate.base).where(DocumentTemplate.id == template_id)
        )
    return invoice_template_key(raw)


async def quote_design(company_id: int | None) -> Design | None:
    """Mise en page choisie pour les devis ; ``None`` : modèle fourni.

    Un modèle supprimé ou illisible ne doit jamais empêcher l'impression.
    """
    from app.core.database import AsyncSessionLocal
    from app.core.services.setting_service import SettingService

    try:
        async with AsyncSessionLocal() as session:
            raw = await SettingService(session).get(INVOICE_TEMPLATE_SETTING, None)
            template = await load_custom(session, raw, company_id)
            return Design.model_validate(template.design) if template else None
    except ValidationError:
        logger.exception("Modèle de devis illisible — repli sur un modèle fourni")
    except Exception:  # noqa: BLE001 — un réglage illisible ne bloque pas l'impression
        logger.warning("Modèle de devis indisponible — repli sur un modèle fourni", exc_info=True)
    return None
