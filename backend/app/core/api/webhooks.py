"""Webhook WhatsApp Cloud API — vérification et réception des événements.

Monté **sans authentification** (`/api/v1/webhooks/whatsapp`) : Meta s'y
connecte directement. La sécurité repose sur deux secrets configurés par
l'utilisateur dans Paramètres > Communications :

- `wa_verify_token` : échangé lors de l'abonnement (`hub.verify_token`) ;
- `wa_app_secret` : clé HMAC servant à vérifier `X-Hub-Signature-256`.

Sans secret d'application, le webhook refuse les événements (503) : mieux vaut
un refus explicite qu'un point d'entrée ouvert qui accepterait des messages
forgés.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.models.document_delivery import DocumentDelivery
from app.core.notifications.config import load_communication_config
from app.shared.phone import normalize_phone

logger = logging.getLogger(__name__)
router = APIRouter()

#: Statuts acceptés depuis Meta.
STATUSES = {"sent", "delivered", "read", "failed"}


@router.get("/whatsapp")
async def verify_webhook(request: Request, session: SessionDep):
    """Abonnement Meta : renvoie le challenge si le jeton correspond."""
    params = request.query_params
    config = await load_communication_config(session)
    mode = params.get("hub.mode")
    token = params.get("hub.verify_token")
    challenge = params.get("hub.challenge") or ""

    if mode == "subscribe" and config.wa_verify_token and token == config.wa_verify_token:
        return PlainTextResponse(challenge)

    logger.warning("Vérification de webhook refusée (mode=%s)", mode)
    raise HTTPException(status_code=403, detail="Vérification du webhook refusée")


@router.post("/whatsapp")
async def receive_webhook(request: Request, session: SessionDep) -> dict:
    """Réception des messages entrants et des accusés de réception."""
    config = await load_communication_config(session)
    if not config.wa_app_secret:
        raise HTTPException(
            status_code=503,
            detail="Webhook non configuré : renseignez le secret d'application Meta "
            "(Paramètres > Communications).",
        )

    body = await request.body()
    signature = request.headers.get("x-hub-signature-256", "")
    expected = "sha256=" + hmac.new(
        config.wa_app_secret.encode("utf-8"), body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=403, detail="Signature invalide")

    try:
        payload: dict[str, Any] = json.loads(body or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Corps JSON invalide")

    inbound = 0
    statuses = 0
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {}) or {}
            for message in value.get("messages", []) or []:
                if await _mark_inbound(session, message.get("from")):
                    inbound += 1
            for status in value.get("statuses", []) or []:
                statuses += await _apply_status(session, status)

    await session.commit()
    if inbound or statuses:
        logger.info("Webhook WhatsApp : %s entrant(s), %s statut(s)", inbound, statuses)
    return {"received": True, "inbound": inbound, "statuses": statuses}


# --------------------------------------------------------------------------- #
async def _mark_inbound(session, raw_phone: str | None) -> bool:
    """Horodate le dernier message entrant du client (fenêtre de 24 h)."""
    from app.modules.crm.models.partner import Partner

    phone = normalize_phone(raw_phone)
    if not phone.ok:
        return False

    # Comparaison sur les 9 derniers chiffres : tolère les numéros saisis avec
    # ou sans indicatif, espaces ou zéros de tête.
    suffix = phone.value.lstrip("+")[-9:]
    statement = select(Partner).where(Partner.phone.ilike(f"%{suffix}%")).limit(5)
    partner = (await session.execute(statement)).scalars().first()
    if partner is None:
        logger.info("Message entrant d'un numéro inconnu : %s", suffix)
        return False

    now = datetime.utcnow()
    partner.last_inbound_at = now
    if partner.whatsapp_opt_in_at is None:
        partner.whatsapp_opt_in_at = now
    return True


async def _apply_status(session, status: dict[str, Any]) -> int:
    """Reporte un accusé de réception sur le journal des envois."""
    wamid = status.get("id")
    state = status.get("status")
    if not wamid or state not in STATUSES:
        return 0

    statement = select(DocumentDelivery).where(DocumentDelivery.provider_ref == wamid)
    delivery = (await session.execute(statement)).scalars().first()
    if delivery is None:
        return 0

    delivery.status = state
    errors = status.get("errors") or []
    if errors:
        delivery.error = str(errors[0].get("title") or errors[0])[:500]
    return 1
