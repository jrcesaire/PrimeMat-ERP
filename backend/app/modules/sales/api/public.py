"""Routes ouvertes sans compte : devis partagé et échanges avec le site web.

- le devis partagé est protégé par le jeton de son lien ;
- les échanges avec le site (demandes de devis, catalogue) sont signés avec le
  secret partagé ``SITE_API_SECRET``.
"""
from __future__ import annotations

import hmac
import time
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.config import settings
from app.core.models.company import Company
from app.core.site_link import sign
from app.core.storage import storage
from app.modules.catalogue.services.site_catalogue_service import SiteCatalogueService
from app.modules.sales.services.quote_share_service import (
    QuoteChangedError,
    QuoteShareService,
)
from app.modules.sales.services.web_request_service import WebRequestService

router = APIRouter()

#: Écart d'horloge accepté entre le site et l'ERP.
_MAX_CLOCK_SKEW = 300


# --------------------------------------------------------------------------- #
# Devis partagé
# --------------------------------------------------------------------------- #
def _private(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex"


@router.get("/quotes/{token}")
async def view_shared_quote(token: str, session: SessionDep, response: Response):
    _private(response)
    try:
        return await QuoteShareService(session).view(token)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/quotes/{token}/pdf")
async def shared_quote_pdf(token: str, session: SessionDep):
    try:
        path, reference = await QuoteShareService(session).pdf(token)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    response = FileResponse(
        path, media_type="application/pdf", filename=f"Devis - {reference}.pdf",
        content_disposition_type="inline",
    )
    _private(response)
    return response


class QuoteAcceptance(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    #: Empreinte du devis affiché, renvoyée par la consultation.
    version: str = Field(max_length=64)


@router.post("/quotes/{token}/accept")
async def accept_shared_quote(
    token: str, body: QuoteAcceptance, request: Request, session: SessionDep, response: Response
):
    """Accord du client : le devis est confirmé dans l'ERP."""
    _private(response)
    name = body.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=422, detail="Indiquez votre nom.")
    # Posé par nginx ; X-Forwarded-For peut être rempli par le visiteur.
    ip = request.headers.get("x-real-ip") or getattr(request.client, "host", None)
    try:
        return await QuoteShareService(session).accept(
            token, name=name, version=body.version, ip=ip[:64] if ip else None
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except QuoteChangedError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# --------------------------------------------------------------------------- #
# Échanges avec le site
# --------------------------------------------------------------------------- #
class SiteRequestItem(BaseModel):
    #: Identifiant dans l'ERP, absent d'un produit propre au site.
    product_id: int | None = None
    product_name: str = Field(min_length=1, max_length=300)
    product_reference: str | None = Field(default=None, max_length=50)
    unit_code: str | None = Field(default=None, max_length=20)
    unit_label: str | None = Field(default=None, max_length=60)
    quantity: float = Field(gt=0, le=1_000_000)
    note: str | None = Field(default=None, max_length=500)


class SiteRequest(BaseModel):
    reference: str = Field(min_length=1, max_length=40)
    requested_at: datetime
    full_name: str = Field(min_length=1, max_length=200)
    phone: str = Field(min_length=1, max_length=50)
    email: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=120)
    locality: str | None = Field(default=None, max_length=200)
    customer_type: str | None = Field(default=None, max_length=20)
    company_name: str | None = Field(default=None, max_length=200)
    response_channel: str | None = Field(default=None, max_length=20)
    delivery_requested: bool = False
    delivery_location: str | None = Field(default=None, max_length=300)
    notes: str | None = Field(default=None, max_length=2000)
    items: list[SiteRequestItem] = Field(min_length=1, max_length=200)


async def _signed_body(request: Request) -> bytes:
    """Corps de la requête, si la signature et l'heure sont bonnes."""
    if not settings.site_api_secret:
        raise HTTPException(status_code=503, detail="Liaison avec le site non configurée.")
    body = await request.body()
    timestamp = request.headers.get("x-gea-timestamp", "")
    expected = sign(body, timestamp)
    signature = request.headers.get("x-gea-signature", "")
    fresh = timestamp.isdigit() and abs(time.time() - int(timestamp)) <= _MAX_CLOCK_SKEW
    if not hmac.compare_digest(signature.encode(), expected.encode()) or not fresh:
        raise HTTPException(status_code=401, detail="Signature refusée.")
    return body


async def _site_company_id(session) -> int:  # noqa: ANN001
    statement = select(Company.id).where(Company.is_active.is_(True))
    if settings.site_company_code:
        statement = statement.where(Company.code == settings.site_company_code)
    ids = (await session.execute(statement.limit(2))).scalars().all()
    if len(ids) != 1:
        raise HTTPException(
            status_code=503, detail="Entreprise du site à préciser (SITE_COMPANY_CODE)."
        )
    return ids[0]


@router.post("/site/requests", status_code=201)
async def receive_site_request(request: Request, session: SessionDep, response: Response):
    """Demande de devis envoyée par le site ; la renvoyer ne la double pas."""
    body = await _signed_body(request)
    try:
        payload = SiteRequest.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail="Demande invalide : "
            + ", ".join(".".join(map(str, error["loc"])) for error in exc.errors()),
        )
    data = payload.model_dump()
    when = payload.requested_at
    data["requested_at"] = (
        when.astimezone(timezone.utc).replace(tzinfo=None) if when.tzinfo else when
    )
    company_id = await _site_company_id(session)
    try:
        record, created = await WebRequestService(session).receive(company_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not created:
        response.status_code = 200
    return {"id": record.id, "reference": record.reference}


@router.get("/site/catalogue")
async def site_catalogue(request: Request, session: SessionDep, response: Response):
    """Produits que le site peut proposer, sans prix ni donnée interne."""
    await _signed_body(request)
    _private(response)
    return await SiteCatalogueService(session, await _site_company_id(session)).export()


@router.get("/site/products/{product_id}/image")
async def site_product_image(product_id: int, request: Request, session: SessionDep):
    await _signed_body(request)
    found = await SiteCatalogueService(session, await _site_company_id(session)).image(product_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Image introuvable")
    key, content_type = found
    try:
        data = await storage.download(key)
    except OSError:
        raise HTTPException(status_code=404, detail="Image introuvable")
    response = Response(content=data, media_type=content_type or "image/webp")
    _private(response)
    return response
