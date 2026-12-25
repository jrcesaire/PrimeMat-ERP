"""Partage en ligne d'un devis : lien public, suivi de l'accord du client."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import SessionDep
from app.core.config import settings
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.core.notifications.config import load_communication_config
from app.modules.crm.models.partner import Partner
from app.modules.sales.models.quote import Quote
from app.modules.sales.models.quote_share import QuoteShareLink
from app.modules.sales.services.quote_service import QuoteService
from app.modules.sales.services.quote_share_service import (
    QuoteShareService,
    quote_content,
    quote_version,
)

router = APIRouter()


def quote_path(link: QuoteShareLink) -> str:
    """Page du devis sur le site de l'ERP."""
    return f"/devis/{link.token}"


async def public_base_url(session: AsyncSession, request: Request) -> str | None:
    """Adresse publique de l'ERP : réglage « Communications », sinon l'adresse
    depuis laquelle l'utilisateur travaille (vérifiée, jamais prise au mot)."""
    configured = (await load_communication_config(session)).public_base_url
    if configured and configured.strip():
        return configured.strip().rstrip("/")
    origin = (request.headers.get("origin") or "").rstrip("/")
    if origin and (
        origin in settings.cors_origins
        or urlsplit(origin).netloc == request.headers.get("host")
    ):
        return origin
    return None


def _utc(value: datetime | None) -> str | None:
    return value.isoformat() + "Z" if value else None


async def _read(
    session: AsyncSession, request: Request, quote: Quote, link: QuoteShareLink | None
) -> dict[str, Any]:
    partner = await session.get(
        Partner, quote.partner_id, execution_options={"include_all_agencies": True}
    )
    active = link is not None and link.expires_at > datetime.utcnow()
    accepted = link is not None and link.accepted_at is not None
    return {
        "active": active,
        "path": quote_path(link) if active else None,
        "base_url": await public_base_url(session, request),
        "expires_at": _utc(link.expires_at) if active else None,
        "viewed_at": _utc(link.viewed_at) if link else None,
        "accepted_at": _utc(link.accepted_at) if link else None,
        "accepted_name": link.accepted_name if link else None,
        # Faux dès que le devis a changé après l'accord du client.
        "accepted_current": accepted
        and link.accepted_version == quote_version(quote_content(quote)),
        "blocked_reason": link.blocked_reason if link else None,
        "quote_status": quote.status,
        "partner_name": partner.name if partner else None,
        "partner_phone": partner.phone if partner else None,
        "partner_email": partner.email if partner else None,
    }


async def _quote(session: AsyncSession, quote_id: int) -> Quote:
    quote = await QuoteService(session).get_quote(quote_id)
    if quote is None:
        raise HTTPException(status_code=404, detail="Devis introuvable")
    return quote


@router.get("/quotes/{quote_id}/share")
async def get_quote_share(
    quote_id: int,
    request: Request,
    session: SessionDep,
    _: User = Depends(require_permission("quote", "view")),
):
    """Lien public du devis et accord éventuel du client."""
    quote = await _quote(session, quote_id)
    return await _read(
        session, request, quote, await QuoteShareService(session).link_for(quote_id)
    )


@router.post("/quotes/{quote_id}/share")
async def share_quote(
    quote_id: int,
    request: Request,
    session: SessionDep,
    _: User = Depends(require_permission("quote", "send")),
):
    """Crée le lien public, ou prolonge celui qui existe."""
    quote = await _quote(session, quote_id)
    try:
        link = await QuoteShareService(session).share(quote)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return await _read(session, request, quote, link)


@router.delete("/quotes/{quote_id}/share")
async def revoke_quote_share(
    quote_id: int,
    request: Request,
    session: SessionDep,
    _: User = Depends(require_permission("quote", "send")),
):
    """Désactive le lien : l'adresse déjà envoyée ne s'ouvre plus."""
    quote = await _quote(session, quote_id)
    service = QuoteShareService(session)
    await service.revoke(quote_id)
    return await _read(session, request, quote, await service.link_for(quote_id))


@router.get("/online-acceptances")
async def list_online_acceptances(
    session: SessionDep,
    _: User = Depends(require_permission("quote", "view")),
):
    """Devis validés en ligne par le client et encore à facturer ou à finaliser."""
    return [
        {
            "quote_id": quote.id,
            "reference": quote.reference,
            "accepted_name": link.accepted_name,
            "accepted_at": _utc(link.accepted_at),
            "state": "to_invoice" if quote.status != "draft" else "blocked",
            "blocked_reason": link.blocked_reason if quote.status == "draft" else None,
        }
        for link, quote in await QuoteShareService(session).pending_acceptances()
    ]
