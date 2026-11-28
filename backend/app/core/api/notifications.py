"""API de diffusion documentaire — état et paramètres des canaux.

`GET /settings` renvoie la configuration **masquée** (secrets remplacés par un
marqueur) ; `PUT /settings` enregistre les valeurs en base, qui prennent le pas
sur les variables d'environnement. L'utilisateur configure donc WhatsApp et
SMTP sans accéder au serveur (page Paramètres > Communications).
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException

from app.api.deps import SessionDep
from app.core.config import settings
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.core.notifications.config import FIELD_TO_SETTING, load_communication_config
from app.core.notifications.window import WINDOW
from app.core.services.setting_service import SettingService

router = APIRouter()

#: Type de paramètre par champ (les autres sont des chaînes).
FIELD_TYPES = {
    "email_enabled": "boolean",
    "smtp_tls": "boolean",
    "smtp_port": "integer",
}


@router.get("/status")
async def notification_status(
    _: User = Depends(get_current_active_user),
) -> dict:
    """Canaux disponibles pour l'utilisateur connecté."""
    return {
        "email": {
            "configured": settings.email_configured,
            "dry_run": settings.mail_dry_run,
            "from": settings.smtp_from,
        },
        "whatsapp": {
            "configured": settings.whatsapp_configured,
            "mode": settings.whatsapp_mode,
            "template_invoice": settings.wa_template_invoice,
            "template_lang": settings.wa_template_lang,
            "window_hours": int(WINDOW.total_seconds() // 3600),
        },
        "public_links": {"configured": settings.public_links_enabled},
        "fallback": "manual_download",
    }


@router.get("/settings")
async def get_communication_settings(
    session: SessionDep,
    _: User = Depends(require_permission("setting", "view")),
) -> dict:
    """Configuration effective des canaux (secrets masqués)."""
    config = await load_communication_config(session)
    return config.masked()


@router.put("/settings")
async def update_communication_settings(
    session: SessionDep,
    payload: dict[str, Any] = Body(...),
    _: User = Depends(require_permission("setting", "edit")),
) -> dict:
    """Enregistre les paramètres fournis ; une valeur masquée est ignorée."""
    service = SettingService(session)
    applied: list[str] = []

    for field, value in payload.items():
        setting_key = FIELD_TO_SETTING.get(field)
        if setting_key is None or value is None:
            continue
        setting_type = FIELD_TYPES.get(field, "string")
        if setting_type == "boolean":
            value = bool(value)
        elif setting_type == "integer":
            try:
                value = int(value)
            except (TypeError, ValueError):
                raise HTTPException(
                    status_code=422, detail=f"Valeur invalide pour {field}"
                )
        else:
            value = str(value)
        record = await service.set(setting_key, value, type=setting_type, is_public=False)
        if record is None:
            raise HTTPException(
                status_code=500, detail=f"Paramètre non enregistré : {field}"
            )
        applied.append(field)

    config = await load_communication_config(session)
    result = config.masked()
    result["applied"] = applied
    return result
