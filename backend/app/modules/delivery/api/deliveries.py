"""API Livraison + bon de livraison imprimable."""
from __future__ import annotations

import io

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.company import require_company_profile
from app.core.dependencies.permissions import get_user_permissions, require_permission
from app.core.models.company import Company
from app.core.models.user import User
from app.modules.crm.services.credit_service import CreditLimitError, CreditService
from app.modules.delivery.models.delivery import DeliveryNote
from app.modules.delivery.schemas import (
    DeliveryFromOrder,
    DeliveryCreditRead,
    DeliveryRead,
    DeliveryReturnRequest,
    DeliveryScheduleUpdate,
    DeliveryStatusUpdate,
)
from app.modules.delivery.services.delivery_service import DeliveryService
from app.modules.delivery.services.export_service import DeliveryExportService
from app.shared.file_export import export_response
from app.shared.document_history_routes import add_history_routes
from app.shared.pagination import Limit, Skip, set_total_count

router = APIRouter()


@router.get("/notes", response_model=list[DeliveryRead])
async def list_deliveries(
    session: SessionDep,
    response: Response,
    skip: Skip = 0,
    limit: Limit = 100,
    order_id: int | None = None,
    _: User = Depends(require_permission("delivery", "view")),
):
    """Bons de livraison (total dans ``X-Total-Count``) ; ``order_id`` : une vente."""
    service = DeliveryService(session)
    set_total_count(response, await service.count_deliveries(order_id=order_id))
    return await service.list_deliveries(skip=skip, limit=limit, order_id=order_id)


# Déclaré AVANT /notes/{delivery_id} : sinon « export » serait capturé
# comme identifiant et renverrait 422.
@router.get("/notes/export")
async def export_deliveries(
    session: SessionDep,
    format: str = "xlsx",
    template: bool = False,
    _: User = Depends(require_permission("delivery", "view")),
):
    """Export Excel / CSV des bons de livraison — une ligne par article.

    ``format`` : ``xlsx`` (défaut) ou ``csv`` ; ``template=1`` : en‑têtes seuls.
    """
    headers, rows = await DeliveryExportService(session).deliveries(
        include_rows=not template
    )
    return export_response(format, "Livraisons", headers, rows)


@router.get("/notes/planned")
async def list_planned_deliveries(
    session: SessionDep,
    limit: Limit = 8,
    _: User = Depends(require_permission("delivery", "view")),
):
    """Livraisons **prévues** — planifiées par un encaissement (D-04 dashboard).

    Déclaré avant ``/notes/{delivery_id}`` pour ne pas être capturé comme un
    identifiant. Les plus proches d'abord ; ``days_left`` est négatif en retard.
    """
    from datetime import date

    deliveries = await DeliveryService(session).list_planned(
        limit=max(1, min(limit, 20))
    )
    today = date.today()
    return [
        {
            "id": delivery.id,
            "reference": delivery.reference,
            "expected_date": (
                delivery.expected_date.isoformat()
                if delivery.expected_date
                else None
            ),
            "days_left": (
                (delivery.expected_date - today).days
                if delivery.expected_date
                else None
            ),
            # « À préciser » : le client a payé mais n'est pas prêt à
            # réceptionner (ou la marchandise n'est pas disponible).
            "date_to_confirm": delivery.expected_date is None,
            "partner": delivery.partner.name if delivery.partner else None,
            "address": delivery.shipping_address,
            "invoice_reference": delivery.source_invoice_reference,
            "status": delivery.status,
            "lines_count": len(delivery.lines),
        }
        for delivery in deliveries
    ]


@router.get("/notes/{delivery_id}", response_model=DeliveryRead)
async def get_delivery(
    delivery_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("delivery", "view")),
):
    service = DeliveryService(session)
    delivery = await service.get_delivery(delivery_id)
    if delivery is None:
        raise HTTPException(status_code=404, detail="Bon de livraison introuvable")
    return delivery


@router.post(
    "/notes/from-order",
    response_model=DeliveryRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_delivery_from_order(
    body: DeliveryFromOrder,
    session: SessionDep,
    _: User = Depends(require_permission("delivery", "create")),
    _company: Company = Depends(require_company_profile),
):
    service = DeliveryService(session)
    try:
        return await service.create_from_order(
            body.order_id, expected_date=body.expected_date, notes=body.notes
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/notes/{delivery_id}/status", response_model=DeliveryRead)
async def update_delivery_status(
    delivery_id: int,
    session: SessionDep,
    body: DeliveryStatusUpdate,
    user: User = Depends(require_permission("delivery", "edit")),
):
    """Fait avancer le bon. Livrer exige une vente soldée.

    Refus ``409`` : ``credit_limit`` si un responsable peut donner son accord
    (``credit_override``), ``credit_blocked`` si le plafond est dépassé.
    """
    if body.credit_override and not user.is_superuser:
        permissions = await get_user_permissions(user, session)
        if "*" not in permissions and "order:credit_override" not in permissions:
            raise HTTPException(
                status_code=403,
                detail="Seul un responsable peut autoriser une livraison non soldée.",
            )
    service = DeliveryService(session)
    try:
        delivery = await service.update_status(
            delivery_id,
            body.status,
            credit_override=body.credit_override,
        )
    except CreditLimitError as exc:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "credit_limit" if exc.can_override else "credit_blocked",
                "message": str(exc),
            },
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if delivery is None:
        raise HTTPException(status_code=404, detail="Bon de livraison introuvable")
    return delivery


@router.get("/notes/{delivery_id}/credit", response_model=DeliveryCreditRead)
async def read_delivery_credit(
    delivery_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("delivery", "view")),
):
    """Reste à payer avant de livrer ce bon."""
    delivery = await DeliveryService(session).get_delivery(delivery_id)
    if delivery is None:
        raise HTTPException(status_code=404, detail="Bon de livraison introuvable")
    return await CreditService(session).delivery_credit(delivery)


@router.patch("/notes/{delivery_id}/schedule", response_model=DeliveryRead)
async def update_delivery_schedule(
    delivery_id: int,
    body: DeliveryScheduleUpdate,
    session: SessionDep,
    user: User = Depends(require_permission("delivery", "edit")),
):
    """Fixe la date de livraison prévue d'un bon.

    ``expected_date`` à **null** bascule le bon en « à préciser » (client pas
    encore prêt à réceptionner, marchandise indisponible, paiement d'avance…).
    La date programmée par le premier encaissement n'est jamais déplacée par un
    paiement ultérieur : seule cette route la modifie.
    """
    if "expected_date" not in body.model_fields_set:
        raise HTTPException(
            status_code=422,
            detail=(
                "Champ « expected_date » requis — utilisez null pour "
                "« à préciser »."
            ),
        )
    service = DeliveryService(session)
    if await service.get_delivery(delivery_id) is None:
        raise HTTPException(status_code=404, detail="Bon de livraison introuvable")
    try:
        return await service.set_expected_date(
            delivery_id, body.expected_date, user_id=user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/notes/{delivery_id}/back-to-draft", response_model=DeliveryRead)
async def back_to_draft_delivery(
    delivery_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("delivery", "edit")),
):
    """Remet un bon de livraison au brouillon (préalable à la suppression)."""
    service = DeliveryService(session)
    if await service.get_delivery(delivery_id) is None:
        raise HTTPException(status_code=404, detail="Bon de livraison introuvable")
    try:
        return await service.back_to_draft(delivery_id, user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/notes/{delivery_id}/return", response_model=DeliveryRead)
async def return_delivery(
    delivery_id: int,
    body: DeliveryReturnRequest,
    session: SessionDep,
    user: User = Depends(require_permission("delivery", "edit")),
):
    """Retourne la marchandise d'un BL livré et réintègre le stock.

    Le retour est total et idempotent : il rejoue à l'envers les mouvements de
    sortie du bon. Après retour, le BL peut être remis au brouillon s'il ne
    porte plus de paiement.
    """
    service = DeliveryService(session)
    if await service.get_delivery(delivery_id) is None:
        raise HTTPException(status_code=404, detail="Bon de livraison introuvable")
    try:
        line_quantities = (
            {line.line_id: line.quantity for line in body.lines}
            if body.lines
            else None
        )
        return await service.return_delivery(
            delivery_id,
            body.reason,
            user_id=user.id,
            line_quantities=line_quantities,
            invoice_id=body.invoice_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/notes/{delivery_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_delivery(
    delivery_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("delivery", "delete")),
):
    """Supprime un BL — brouillon uniquement, paiements déjà supprimés."""
    service = DeliveryService(session)
    if await service.get_delivery(delivery_id) is None:
        raise HTTPException(status_code=404, detail="Bon de livraison introuvable")
    try:
        await service.delete_delivery(delivery_id, user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/notes/{delivery_id}/print")
async def print_delivery(
    delivery_id: int,
    _: User = Depends(require_permission("delivery", "view")),
):
    """Bon de livraison — format A4 (compatible matricielle)."""
    import io

    from fastapi.responses import StreamingResponse

    from app.core.documents.context import ContextBuilder
    from app.core.documents.engine import DocumentEngine
    from app.core.documents.naming import content_disposition

    try:
        context = await ContextBuilder().load_delivery(delivery_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Bon de livraison introuvable")
    engine = DocumentEngine()
    path = await engine.arender_delivery(delivery_id)
    with open(path, "rb") as f:
        data = f.read()
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/pdf",
        headers={
            "Content-Disposition": content_disposition(
                context.get("doc_filename") or "document.pdf"
            )
        },
    )


add_history_routes(
    router, "/notes", "delivery", DeliveryNote, "Bon de livraison introuvable"
)
