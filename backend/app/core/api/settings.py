"""
Endpoints de gestion des paramètres.

- GET  /settings              — liste (avec filtres)
- GET  /settings/{key}        — valeur par clé
- POST /settings              — création / mise à jour (body JSON)
- PUT  /settings/{key}        — mise à jour (body JSON partiel)
- GET  /settings/nomenclature-preview — aperçu de la prochaine référence
- POST /settings/cgv-pdf      — chargement du PDF de CGV (annexé aux devis/factures)
- GET  /settings/cgv-pdf      — métadonnées du PDF de CGV
- GET  /settings/cgv-pdf/download — téléchargement du PDF de CGV
- DELETE /settings/cgv-pdf    — suppression du PDF de CGV
- POST /settings/watermark    — chargement de l'image filigrane (tableau produits)
- GET  /settings/watermark    — métadonnées / aperçu du filigrane
- DELETE /settings/watermark  — suppression du filigrane
- PUT  /settings/watermark/opacity — opacité du filigrane (1–100 %)
- PUT  /settings/watermark/saturation — saturation du filigrane (0–100 %, 0 = N&B)
- GET  /settings/invoice-templates/{clé}/preview — aperçu d'un modèle de document
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.permissions import require_permission
from app.core.models.setting import Setting
from app.core.models.user import User
from app.core.services.setting_service import MASK, SECRET_KEYS
from app.shared.pagination import Limit, Skip

logger = logging.getLogger(__name__)

router = APIRouter()

_CGV_REL_PATH = os.path.join("uploads", "cgv.pdf")
_WATERMARK_NAMES = ("watermark.png", "watermark.jpg", "watermark.jpeg")
_WATERMARK_MAX_BYTES = 2 * 1024 * 1024


def _resources_dir() -> str:
    """Répertoire ``backend/resources`` (conteneur des uploads)."""
    from app.core.documents.engine import TEMPLATE_DIR

    return os.path.dirname(TEMPLATE_DIR)


def _watermark_existing(base: str) -> str | None:
    for name in _WATERMARK_NAMES:
        candidate = os.path.join(base, "uploads", name)
        if os.path.isfile(candidate):
            return candidate
    return None


@router.get("/sequences")
async def list_sequences(
    session: SessionDep,
    _: User = Depends(require_permission("setting", "view")),
):
    """Séquences **en vigueur** : nomenclature appliquée + état du compteur.

    Ne renvoie que les types réellement définis par le paramètre
    ``doc_nomenclature`` (aucune liste statique) — pour chacun : la règle
    appliquée (préfixe, longueur, réinitialisation, suffixe), le dernier numéro
    émis et la **prochaine référence** (sans consommer le compteur).
    """
    from app.core.models.sequence import Sequence
    from app.core.services.sequence_service import SequenceService
    from app.core.services.setting_service import (
        DEFAULT_SETTINGS,
        SettingService,
        as_mapping,
    )
    from app.core.tenant import get_current_agency, get_current_company

    # Nomenclature **effective** = valeurs par défaut + surcharges enregistrées.
    # `as_mapping` tolère une valeur vide, partielle, doublement encodée ou
    # corrompue : la liste des séquences reste donc toujours renseignée.
    defaults = as_mapping(DEFAULT_SETTINGS.get("doc_nomenclature", {}).get("value"))
    stored = as_mapping(await SettingService(session).get("doc_nomenclature", {}))
    config = {**defaults, **stored}
    company_id = get_current_company() or 1

    # Compteurs **de l'établissement actif** (D-03) : le filtre tenant restreint
    # la lecture ; le code court sert à expliquer la prochaine référence.
    agency_id = get_current_agency()
    sequence_service = SequenceService(session)
    agency_code = await sequence_service.agency_code(agency_id) if agency_id else ""

    rows = (await session.execute(select(Sequence))).scalars().all()
    by_model = {row.model: row for row in rows}

    sequences: list[dict] = []
    for model, cfg in config.items():
        rule = cfg if isinstance(cfg, dict) else {}
        row = by_model.get(model)
        try:
            preview = await sequence_service.preview(model, company_id)
        except Exception:  # noqa: BLE001 — un aperçu ne doit jamais bloquer
            preview = ""
        sequences.append(
            {
                "model": model,
                "prefix": rule.get("prefix", ""),
                "padding": rule.get("padding", 6),
                "reset": rule.get("reset", "never"),
                "suffix_type": rule.get("suffix_type", "none"),
                "suffix_custom": rule.get("suffix_custom", ""),
                #: Une séquence est « en vigueur » dès qu'elle a émis un numéro
                #: (compteur existant) ; sinon elle est prête mais non utilisée.
                "in_use": row is not None,
                "last_number": int(row.last_number) if row is not None else 0,
                "next_reference": preview,
            }
        )
    return {
        "company_id": company_id,
        "agency_id": agency_id,
        "agency_code": agency_code,
        "sequences": sequences,
    }


class SettingUpsert(BaseModel):
    """Corps JSON pour la création / mise à jour d'un paramètre."""

    key: str | None = Field(default=None, description="Clé (optionnelle pour PUT dédié)")
    # JSON natif : les paramètres de type « json » acceptent notamment un objet.
    # Les chaînes restent acceptées pour compatibilité avec les anciens clients.
    value: Any = Field(default="")
    type: str = "string"
    is_public: bool = False
    description: str | None = None
    company_id: int | None = None
    #: Renseigné → **surcharge propre à cet établissement** (D-07). Nul → règle
    #: de l'entreprise (ou globale si ``company_id`` est nul aussi).
    agency_id: int | None = None


@router.get("/")
async def list_settings(
    session: SessionDep,
    skip: Skip = 0,
    limit: Limit = 100,
    public_only: bool = False,
    _: User = Depends(get_current_active_user),
):
    """Liste les paramètres."""
    stmt = select(Setting).order_by(Setting.key)
    if public_only:
        stmt = stmt.where(Setting.is_public.is_(True))
    stmt = stmt.offset(skip).limit(limit)
    result = await session.execute(stmt)
    settings_list = result.scalars().all()
    return [
        {
            "key": s.key,
            "value": MASK if s.key in SECRET_KEYS and s.value else s.value,
            "type": s.type,
            "is_public": s.is_public,
            "description": s.description,
            "company_id": s.company_id,
            "agency_id": s.agency_id,
        }
        for s in settings_list
    ]


@router.get("/nomenclature-preview")
async def nomenclature_preview(
    session: SessionDep,
    model: str = "quote",
    _: User = Depends(get_current_active_user),
):
    """Aperçu de la prochaine référence (sans consommer le compteur)."""
    from app.core.services.sequence_service import SequenceService

    return {
        "model": model,
        "preview": await SequenceService(session).preview(model),
    }


@router.post("/cgv-pdf")
async def upload_cgv_pdf(
    session: SessionDep,
    file: UploadFile = File(...),
    _: User = Depends(require_permission("setting", "edit")),
):
    """Charge le PDF de CGV (annexé en dernière page des devis/factures)."""
    data = await file.read()
    if not data.startswith(b"%PDF"):
        raise HTTPException(status_code=400, detail="Le fichier doit être un PDF")
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="PDF trop volumineux (max 5 Mo)")
    base = _resources_dir()
    os.makedirs(os.path.join(base, "uploads"), exist_ok=True)
    with open(os.path.join(base, _CGV_REL_PATH), "wb") as fh:
        fh.write(data)
    from app.core.services.setting_service import SettingService

    await SettingService(session).set(
        "cgv_pdf_path",
        "uploads/cgv.pdf",
        "string",
        True,
        "PDF des CGV annexé en dernière page des devis et factures",
    )
    return {"status": "ok", "path": "uploads/cgv.pdf", "size": len(data)}


@router.get("/cgv-pdf")
async def cgv_pdf_info(
    session: SessionDep,
    _: User = Depends(get_current_active_user),
):
    """Métadonnées du PDF de CGV chargé (None si absent)."""
    path = os.path.join(_resources_dir(), _CGV_REL_PATH)
    if not os.path.isfile(path):
        return {"exists": False}
    st = os.stat(path)
    return {
        "exists": True,
        "size": st.st_size,
        "modified": st.st_mtime,
        "path": "uploads/cgv.pdf",
    }


@router.get("/cgv-pdf/download")
async def download_cgv_pdf(
    session: SessionDep,
    _: User = Depends(get_current_active_user),
):
    """Télécharge le PDF de CGV chargé."""
    path = os.path.join(_resources_dir(), _CGV_REL_PATH)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="Aucun PDF de CGV chargé")
    return FileResponse(path, media_type="application/pdf", filename="cgv.pdf")


@router.delete("/cgv-pdf")
async def delete_cgv_pdf(
    session: SessionDep,
    _: User = Depends(require_permission("setting", "edit")),
):
    """Supprime le PDF de CGV (retour au texte CGV)."""
    path = os.path.join(_resources_dir(), _CGV_REL_PATH)
    if os.path.isfile(path):
        os.remove(path)
    from app.core.services.setting_service import SettingService

    await SettingService(session).set("cgv_pdf_path", "", "string", True)
    return {"status": "deleted"}


@router.post("/watermark")
async def upload_watermark(
    session: SessionDep,
    file: UploadFile = File(...),
    _: User = Depends(require_permission("setting", "edit")),
):
    """Charge l'image filigrane (couvre le tableau des produits à l'export).

    PNG ou JPEG, max 2 Mo. Stockée dans ``resources/uploads/``.
    """
    data = await file.read()
    head = bytes(data[:8])
    if head.startswith(b"\x89PNG"):
        ext = ".png"
    elif head.startswith(b"\xff\xd8\xff"):
        ext = ".jpg"
    else:
        raise HTTPException(status_code=400, detail="Le filigrane doit être un PNG ou un JPEG")
    if len(data) > _WATERMARK_MAX_BYTES:
        raise HTTPException(status_code=400, detail="Image trop volumineuse (max 2 Mo)")
    base = _resources_dir()
    os.makedirs(os.path.join(base, "uploads"), exist_ok=True)
    for name in _WATERMARK_NAMES:
        old = os.path.join(base, "uploads", name)
        if os.path.isfile(old):
            os.remove(old)
    rel = os.path.join("uploads", f"watermark{ext}")
    with open(os.path.join(base, rel), "wb") as fh:
        fh.write(data)
    from app.core.services.setting_service import SettingService

    await SettingService(session).set(
        "watermark_path",
        rel,
        "string",
        True,
        "Image filigrane couvrant le tableau des produits",
    )
    return {"status": "ok", "path": rel, "size": len(data)}


@router.get("/watermark")
async def watermark_info(
    session: SessionDep,
    _: User = Depends(get_current_active_user),
):
    """Métadonnées + aperçu (data URI) du filigrane chargé (+ opacité)."""
    from app.core.services.setting_service import SettingService

    try:
        opacity = int(await SettingService(session).get("watermark_opacity", "10"))
    except (TypeError, ValueError):
        opacity = 10
    opacity = min(max(opacity, 1), 100)
    try:
        saturation = int(await SettingService(session).get("watermark_saturation", "100"))
    except (TypeError, ValueError):
        saturation = 100
    saturation = min(max(saturation, 0), 100)
    existing = _watermark_existing(_resources_dir())
    if not existing:
        return {"exists": False, "opacity": opacity, "saturation": saturation}
    st = os.stat(existing)
    with open(existing, "rb") as fh:
        raw = fh.read()
    mime = "image/png" if existing.endswith(".png") else "image/jpeg"
    return {
        "exists": True,
        "size": st.st_size,
        "modified": st.st_mtime,
        "path": os.path.relpath(existing, _resources_dir()).replace(os.sep, "/"),
        "opacity": opacity,
        "saturation": saturation,
        "preview": f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}",
    }


@router.delete("/watermark")
async def delete_watermark(
    session: SessionDep,
    _: User = Depends(require_permission("setting", "edit")),
):
    """Supprime le filigrane (PDF sans filigrane)."""
    base = _resources_dir()
    existing = _watermark_existing(base)
    if existing and os.path.isfile(existing):
        os.remove(existing)
    from app.core.services.setting_service import SettingService

    await SettingService(session).set("watermark_path", "", "string", True)
    return {"status": "deleted"}


class WatermarkOpacityIn(BaseModel):
    """Corps JSON : opacité du filigrane (pourcentage 1–100)."""

    value: int = Field(..., ge=1, le=100, description="Opacité en % (1–100)")


@router.put("/watermark/opacity")
async def set_watermark_opacity(
    session: SessionDep,
    body: WatermarkOpacityIn,
    _: User = Depends(require_permission("setting", "edit")),
):
    """Réglage de l'opacité du filigrane (appliquée aux prochains PDF)."""
    from app.core.services.setting_service import SettingService

    await SettingService(session).set(
        "watermark_opacity",
        body.value,
        "integer",
        True,
        "Opacité du filigrane des documents A4, en pourcentage (1–100)",
    )
    return {"status": "ok", "opacity": body.value}


class WatermarkSaturationIn(BaseModel):
    """Corps JSON : saturation du filigrane (pourcentage 0–100)."""

    value: int = Field(..., ge=0, le=100, description="Saturation en % (0 = N&B, 100 = couleur)")


@router.put("/watermark/saturation")
async def set_watermark_saturation(
    session: SessionDep,
    body: WatermarkSaturationIn,
    _: User = Depends(require_permission("setting", "edit")),
):
    """Réglage de la saturation du filigrane (appliquée aux prochains PDF)."""
    from app.core.services.setting_service import SettingService

    await SettingService(session).set(
        "watermark_saturation",
        body.value,
        "integer",
        True,
        "Saturation du filigrane des documents A4, en pourcentage (0 = N&B, 100 = couleur)",
    )
    return {"status": "ok", "saturation": body.value}


@router.get("/invoice-templates")
async def list_invoice_templates(
    _: User = Depends(get_current_active_user),
):
    """Modèles de facture disponibles (clé stable + libellé affiché).

    Déclaré **avant** ``/{key}`` : sinon « invoice-templates » serait capturé
    comme une clé de paramètre.
    """
    from app.core.documents.templates import (
        DEFAULT_INVOICE_TEMPLATE,
        invoice_template_options,
    )

    return {
        "default": DEFAULT_INVOICE_TEMPLATE,
        "templates": invoice_template_options(),
    }


@router.get("/invoice-templates/{template_key}/preview")
async def preview_invoice_template(
    session: SessionDep,
    template_key: str,
    user: User = Depends(get_current_active_user),
):
    """Image d'un devis d'exemple imprimé avec ce modèle, sans rien enregistrer."""
    from app.core.documents.context import ContextBuilder
    from app.core.documents.preview import (
        PreviewUnavailable,
        render_template_preview,
        sample_quote_context,
    )
    from app.core.documents.templates import INVOICE_TEMPLATES
    from app.core.models.company import Company
    from app.core.tenant import get_current_company

    if template_key not in INVOICE_TEMPLATES:
        raise HTTPException(status_code=404, detail="Modèle de document introuvable")
    company_id = get_current_company() or user.company_id
    company = await session.get(Company, company_id) if company_id else None
    context = sample_quote_context(company, await ContextBuilder._load_cgv(session))
    try:
        image = await asyncio.to_thread(render_template_preview, template_key, context)
    except PreviewUnavailable as exc:
        logger.warning("Aperçu du modèle %s impossible", template_key, exc_info=True)
        raise HTTPException(
            status_code=503, detail="L'aperçu n'a pas pu être préparé. Réessayez."
        ) from exc
    return Response(image, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/{key}")
async def get_setting(
    session: SessionDep,
    key: str,
    _: User = Depends(get_current_active_user),
):
    """Valeur **effective** d'un paramètre et portée de la règle appliquée.

    Cascade D-07 : la surcharge de l'établissement actif l'emporte sur la règle
    de l'entreprise, elle-même prioritaire sur le paramètre global.
    """
    from app.core.services.setting_service import SettingService

    svc = SettingService(session)
    value, scope = await svc.resolve(key)
    if value is None:
        raise HTTPException(status_code=404, detail=f"Paramètre '{key}' introuvable")
    if key in SECRET_KEYS and value:
        value = MASK
    company_id, agency_id = scope if scope else (None, None)
    if agency_id is not None:
        level = "agency"
    elif company_id is not None:
        level = "company"
    elif scope is not None:
        level = "global"
    else:
        level = "default"
    return {
        "key": key,
        "value": value,
        # ``scope`` = niveau de la règle retenue ; ``default`` = aucune règle en
        # base, la valeur provient des réglages par défaut du code.
        "scope": level,
        "company_id": company_id,
        "agency_id": agency_id,
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_setting(
    session: SessionDep,
    body: SettingUpsert,
    user: User = Depends(require_permission("setting", "create")),
):
    """Crée ou met à jour un paramètre (body JSON — compatible longues valeurs).

    ``agency_id`` renseigné → surcharge de l'établissement (D-07) ; l'entreprise
    est alors déduite du contexte si elle n'est pas fournie.
    """
    from app.core.services.setting_service import SettingService
    from app.core.tenant import get_current_company

    company_id = body.company_id
    if body.agency_id is not None and company_id is None:
        company_id = get_current_company() or user.company_id

    svc = SettingService(session)
    setting = await svc.set(
        body.key or "setting",
        body.value,
        body.type,
        body.is_public,
        body.description,
        company_id,
        body.agency_id,
    )
    return setting


@router.put("/{key}")
async def update_setting(
    session: SessionDep,
    key: str,
    body: SettingUpsert,
    _: User = Depends(require_permission("setting", "edit")),
):
    """Met à jour un paramètre existant (body JSON partiel)."""
    from app.core.services.setting_service import SettingService

    svc = SettingService(session)
    setting = await svc.update(
        key,
        body.value,
        body.type,
        body.is_public,
        body.description,
        body.company_id,
        body.agency_id,
    )
    if setting is None:
        raise HTTPException(status_code=404, detail=f"Paramètre '{key}' introuvable")
    return setting


@router.delete("/{key}/override", status_code=status.HTTP_204_NO_CONTENT)
async def delete_setting_override(
    session: SessionDep,
    key: str,
    user: User = Depends(require_permission("setting", "edit")),
):
    """« Revenir au réglage du groupe » : supprime la surcharge du site actif.

    La cascade reprend alors au niveau entreprise (ou global). Aucune autre
    portée n'est touchée : la règle du groupe reste en place pour les autres
    établissements.
    """
    from app.core.services.setting_service import SettingService
    from app.core.tenant import get_current_agency, get_current_company

    agency_id = get_current_agency()
    if agency_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Aucun établissement actif : aucune surcharge à supprimer",
        )
    company_id = get_current_company() or user.company_id
    if not await SettingService(session).reset(key, company_id, agency_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Aucune surcharge de '{key}' pour cet établissement",
        )
    return None
