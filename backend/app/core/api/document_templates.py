"""Éditeur de modèles de devis — monté sous ``/core/settings/invoice-templates``."""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.permissions import require_permission
from app.core.documents import design as layout
from app.core.documents.context import ContextBuilder
from app.core.documents.custom_templates import custom_key, load_custom
from app.core.documents.design import MAX_DESIGN_SIZE, Design
from app.core.documents.design_presets import BLANK, preset
from app.core.documents.preview import (
    PreviewUnavailable,
    render_template_preview,
    sample_quote_context,
)
from app.core.documents.templates import (
    DEFAULT_INVOICE_TEMPLATE,
    INVOICE_TEMPLATE_SETTING,
    INVOICE_TEMPLATES,
    invoice_template_options,
)
from app.core.models.company import Company
from app.core.models.document_template import DocumentTemplate
from app.core.models.setting import Setting
from app.core.models.user import User
from app.core.tenant import get_current_company

logger = logging.getLogger(__name__)

router = APIRouter()

Base = Literal[tuple(INVOICE_TEMPLATES)]  # type: ignore[valid-type]
CanEdit = Depends(require_permission("setting", "edit"))


class TemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=80)
    base: Base = DEFAULT_INVOICE_TEMPLATE
    design: Design

    @field_validator("name")
    @classmethod
    def _named(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Donnez un nom au modèle.")
        return value.strip()


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    design: Design
    #: Devis d'exemple de plusieurs pages.
    long: bool = False


def _company_id(user: User) -> int:
    company_id = get_current_company() or user.company_id
    if company_id is None:
        raise HTTPException(status_code=400, detail="Choisissez d'abord une entreprise.")
    return company_id


def _dump(design: Design) -> dict[str, Any]:
    """Modèle à enregistrer, sans les réglages laissés à leur valeur d'origine."""
    data = design.model_dump(mode="json", exclude_defaults=True)
    if len(json.dumps(data)) > MAX_DESIGN_SIZE:
        raise HTTPException(
            status_code=413, detail="Le modèle est trop lourd : réduisez ou retirez des images."
        )
    return data


async def _custom(session: Any, key: str, company_id: int) -> DocumentTemplate:
    template = await load_custom(session, key, company_id)
    if template is None:
        raise HTTPException(status_code=404, detail="Modèle de document introuvable")
    return template


def _option(template: DocumentTemplate) -> dict[str, Any]:
    return {
        "value": custom_key(template),
        "label": template.name,
        "description": (
            "Modèle de devis dessiné dans l'éditeur. Les autres documents s'impriment "
            f"avec le {INVOICE_TEMPLATES[template.base]['label']}."
        ),
        "custom": True,
    }


async def _sample(session: Any, user: User, *, long: bool = False) -> dict[str, Any]:
    company = await session.get(Company, _company_id(user))
    return sample_quote_context(company, await ContextBuilder._load_cgv(session), long=long)


async def _image(key: str, context: dict[str, Any], pages: int = 1) -> Response:
    try:
        image = await asyncio.to_thread(render_template_preview, key, context, pages)
    except PreviewUnavailable as exc:
        logger.warning("Aperçu du modèle %s impossible", key, exc_info=True)
        raise HTTPException(
            status_code=503, detail="L'aperçu n'a pas pu être préparé. Réessayez."
        ) from exc
    return Response(image, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("")
async def list_invoice_templates(
    session: SessionDep, user: User = Depends(get_current_active_user)
):
    """Modèles fournis puis modèles de l'entreprise (clé stable + libellé)."""
    company_id = get_current_company() or user.company_id
    customs = (
        await session.execute(
            select(DocumentTemplate)
            .where(DocumentTemplate.company_id == company_id)
            .order_by(DocumentTemplate.name, DocumentTemplate.id)
        )
    ).scalars()
    return {
        "default": DEFAULT_INVOICE_TEMPLATE,
        "templates": [
            *({**option, "custom": False} for option in invoice_template_options()),
            *map(_option, customs),
        ],
    }


@router.get("/editor")
async def editor_data(session: SessionDep, user: User = CanEdit):
    """Ce que l'éditeur affiche : informations utilisables et devis d'exemple."""
    return {
        "fields": [
            {"key": key, "label": label, "prefix": prefix, "group": group}
            for key, (label, prefix, group) in layout.FIELDS.items()
        ],
        "values": layout.design_values(await _sample(session, user)),
    }


@router.post("/draft-preview")
async def preview_draft(session: SessionDep, body: DraftIn, user: User = CanEdit):
    """Image du devis d'exemple avec un modèle en cours de modification."""
    _dump(body.design)
    context = await _sample(session, user, long=body.long)
    return await _image("brouillon", {**context, "design": body.design}, 3)


@router.post("", status_code=201)
async def create_template(session: SessionDep, body: TemplateIn, user: User = CanEdit):
    template = DocumentTemplate(
        company_id=_company_id(user), name=body.name, base=body.base, design=_dump(body.design),
        created_by=user.id, updated_by=user.id,
    )
    session.add(template)
    await session.commit()
    return _option(template)


@router.get("/{key}/preview")
async def preview_invoice_template(
    session: SessionDep, key: str, user: User = Depends(get_current_active_user)
):
    """Image d'un devis d'exemple imprimé avec ce modèle, sans rien enregistrer."""
    context = await _sample(session, user)
    if key not in INVOICE_TEMPLATES:
        template = await _custom(session, key, _company_id(user))
        context["design"] = Design.model_validate(template.design)
    return await _image(key, context)


@router.get("/{key}")
async def read_template(session: SessionDep, key: str, user: User = CanEdit):
    """Mise en page à ouvrir dans l'éditeur (modèle fourni : sa reprise)."""
    if key == BLANK or key in INVOICE_TEMPLATES:
        return {
            "name": INVOICE_TEMPLATES[key]["label"] if key != BLANK else "",
            "base": key if key != BLANK else DEFAULT_INVOICE_TEMPLATE,
            "design": preset(key),
        }
    template = await _custom(session, key, _company_id(user))
    return {
        "name": template.name,
        "base": template.base,
        "design": layout.with_branch(Design.model_validate(template.design)),
    }


@router.put("/{key}")
async def update_template(session: SessionDep, key: str, body: TemplateIn, user: User = CanEdit):
    template = await _custom(session, key, _company_id(user))
    template.name, template.base, template.design = body.name, body.base, _dump(body.design)
    template.updated_by = user.id
    await session.commit()
    return _option(template)


@router.delete("/{key}", status_code=204)
async def delete_template(session: SessionDep, key: str, user: User = CanEdit):
    company_id = _company_id(user)
    template = await _custom(session, key, company_id)
    used = (
        await session.execute(
            select(Setting.id)
            .where(Setting.key == INVOICE_TEMPLATE_SETTING, Setting.value == key)
            .limit(1)
        )
    ).scalar_one_or_none()
    if used is not None:
        raise HTTPException(
            status_code=409,
            detail="Ce modèle est utilisé. Choisissez-en un autre avant de le supprimer.",
        )
    await session.delete(template)
    await session.commit()
