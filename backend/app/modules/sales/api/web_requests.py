"""Demandes de devis reçues du site web — suivi dans l'ERP."""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from app.api.deps import SessionDep
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.modules.sales.models.web_request import WebRequest
from app.modules.sales.services.web_request_service import WebRequestService
from app.shared.pagination import Limit, Skip, set_total_count

router = APIRouter()


def _read(request: WebRequest) -> dict[str, Any]:
    quote = request.quote
    # Devis supprimé depuis : la demande est de nouveau à traiter.
    status = "in_progress" if request.status == "quoted" and quote is None else request.status
    return {
        "id": request.id,
        "reference": request.reference,
        "status": status,
        "requested_at": request.requested_at.isoformat() + "Z",
        "full_name": request.full_name,
        "company_name": request.company_name,
        "customer_type": request.customer_type,
        "phone": request.phone,
        "email": request.email,
        "city": request.city,
        "locality": request.locality,
        "response_channel": request.response_channel,
        "delivery_requested": request.delivery_requested,
        "delivery_location": request.delivery_location,
        "notes": request.notes,
        "items": request.items,
        "quote": quote and {
            "id": quote.id, "reference": quote.reference, "status": quote.status,
        },
    }


@router.get("/web-requests")
async def list_web_requests(
    session: SessionDep,
    response: Response,
    status: Literal["open", "new", "in_progress", "quoted", "closed"] | None = None,
    q: str | None = None,
    skip: Skip = 0,
    limit: Limit = 25,
    _: User = Depends(require_permission("quote", "view")),
):
    """Demandes, plus récentes d'abord. ``status=open`` : celles à traiter."""
    rows, total = await WebRequestService(session).list(
        status=status, q=q, skip=skip, limit=limit
    )
    set_total_count(response, total)
    return [_read(row) for row in rows]


@router.get("/web-requests/{request_id}")
async def get_web_request(
    request_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("quote", "view")),
):
    try:
        return _read(await WebRequestService(session).get(request_id))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


class WebRequestUpdate(BaseModel):
    status: Literal["new", "in_progress", "closed"]


@router.patch("/web-requests/{request_id}")
async def update_web_request(
    request_id: int,
    body: WebRequestUpdate,
    session: SessionDep,
    _: User = Depends(require_permission("quote", "edit")),
):
    try:
        return _read(await WebRequestService(session).set_status(request_id, body.status))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/web-requests/{request_id}/quote")
async def create_quote_from_request(
    request_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("quote", "create")),
):
    """Crée le devis brouillon de la demande (ou rend celui qui existe)."""
    try:
        quote = await WebRequestService(session).create_quote(request_id, user)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"quote_id": quote.id, "quote_reference": quote.reference}
