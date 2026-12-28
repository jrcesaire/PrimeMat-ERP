"""API Facturation — invoices + impression PDF."""
from __future__ import annotations

import io
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.config import settings
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.company import require_company_profile
from app.core.dependencies.permissions import require_permission
from app.core.models.company import Company
from app.core.models.document_delivery import DocumentDelivery
from app.core.models.user import User
from app.core.notifications.dispatcher import DocumentDispatcher
from app.core.notifications.queue import enqueue_delivery
from app.core.services import document_history
from app.modules.invoicing.models.invoice import Invoice
from app.shared.pagination import Limit, set_total_count, Skip
from app.modules.invoicing.schemas import (
    BillableOrderRead,
    DunningCandidateRead,
    DunningEventRead,
    DunningMarkRequest,
    DunningSettingsRead,
    InvoiceFromOrder,
    InvoiceRead,
    InvoiceUpdate,
)
# noqa: F401  (import enregistre les modèles)
from app.modules.invoicing.services.export_service import InvoiceExportService
from app.modules.invoicing.services.dunning_rules import days_overdue, level_for
from app.modules.invoicing.services.dunning_service import DunningService
from app.modules.invoicing.services.invoice_service import InvoiceService
from app.shared.file_export import export_response

router = APIRouter()


@router.get("/invoices", response_model=list[InvoiceRead])
async def list_invoices(
    session: SessionDep,
    response: Response,
    skip: Skip = 0,
    limit: Limit = 100,
    order_id: int | None = None,
    unpaid: bool = False,
    include_pos: bool = False,
    q: str | None = None,
    sort: Literal[
        "reference", "invoice_date", "amount_total", "paid_amount", "status"
    ]
    | None = None,
    order: Literal["asc", "desc"] = "desc",
    _: User = Depends(require_permission("invoice", "view")),
):
    """Factures (ventes comptoir exclues par défaut).

    Le total est publié dans l'en-tête ``X-Total-Count`` : le corps reste un
    tableau JSON, donc les clients existants ne sont pas impactés (lot L1).
    ``q`` recherche sur la référence, ``sort`` trie sur une colonne autorisée
    (lot L7).
    """
    service = InvoiceService(session)
    filters = {
        "include_pos": include_pos, "q": q, "order_id": order_id, "unpaid": unpaid,
    }
    set_total_count(response, await service.count_invoices(**filters))
    return await service.list_invoices(
        skip=skip, limit=limit, sort=sort, order=order, **filters
    )


# Déclaré AVANT /invoices/{invoice_id} : sinon « export » serait capturé
# comme identifiant et renverrait 422.
@router.get("/invoices/export")
async def export_invoices(
    session: SessionDep,
    format: str = "xlsx",
    template: bool = False,
    include_pos: bool = False,
    _: User = Depends(require_permission("invoice", "view")),
):
    """Export Excel / CSV des factures — une ligne par article.

    ``format`` : ``xlsx`` (défaut) ou ``csv`` ; ``template=1`` : en‑têtes seuls.
    """
    headers, rows = await InvoiceExportService(session).invoices(
        include_rows=not template, include_pos=include_pos
    )
    return export_response(format, "Factures", headers, rows)


@router.get("/invoices/billable-orders", response_model=list[BillableOrderRead])
async def list_billable_orders(
    session: SessionDep,
    limit: Limit = 100,
    _: User = Depends(require_permission("invoice", "create")),
):
    """Commandes restant à facturer, triées de la plus récente.

    Déclaré AVANT ``/invoices/{invoice_id}`` : sinon « billable-orders » serait
    interprété comme un identifiant et renverrait 422.
    """
    return await InvoiceService(session).list_billable_orders(limit=limit)


@router.get("/invoices/summary")
async def invoice_summary(
    session: SessionDep,
    include_pos: bool = False,
    _: User = Depends(require_permission("invoice", "view")),
):
    """Encours : total dû, montant échu et répartition par statut (lot L7).

    Déclaré AVANT ``/invoices/{invoice_id}`` : sinon « summary » serait
    interprété comme un identifiant et renverrait 422.
    """
    return await InvoiceService(session).summary(include_pos=include_pos)


# --------------------------------------------------------------------------- #
# Relances impayés (lot L5)
# --------------------------------------------------------------------------- #

@router.get("/dunning/queue", response_model=list[DunningCandidateRead])
async def dunning_queue(
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "view")),
):
    """Factures échues à relancer.

    Une entrée par palier **non encore notifié** : une facture relancée à J+3
    n'apparaît plus pour ce palier, mais réapparaît à J+7.
    """
    return await DunningService(session).queue()


@router.get("/dunning/settings", response_model=DunningSettingsRead)
async def dunning_settings(
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "view")),
):
    """Configuration effective des relances (paliers, canal)."""
    config = await DunningService(session).settings()
    return DunningSettingsRead(
        enabled=config.enabled,
        levels=list(config.levels),
        channel=config.channel,
        template=config.template,
    )


@router.post(
    "/dunning/{invoice_id}/mark-contacted",
    response_model=DunningEventRead,
    status_code=status.HTTP_201_CREATED,
)
async def mark_dunning_contacted(
    invoice_id: int,
    session: SessionDep,
    body: DunningMarkRequest | None = None,
    user: User = Depends(require_permission("invoice", "send")),
):
    """Marque une facture comme relancée (mode « file d'actions »).

    Le palier est déduit du retard réel si l'appelant ne le précise pas : la
    décision reste celle du serveur, jamais celle du navigateur.
    """
    invoice = await session.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Facture introuvable.")

    service = DunningService(session)
    config = await service.settings()
    level = (body.level if body else None) or level_for(
        days_overdue(invoice.due_date), config.levels
    )
    if level is None:
        raise HTTPException(
            status_code=400,
            detail="Facture non échue : aucun palier de relance atteint.",
        )

    event = await service.record(
        invoice_id,
        level,
        channel="queue",
        note=body.note if body else None,
        user_id=user.id,
    )
    if event is None:
        raise HTTPException(
            status_code=409,
            detail="Relance déjà enregistrée pour ce palier aujourd'hui.",
        )
    return event


@router.get("/invoices/{invoice_id}/dunning", response_model=list[DunningEventRead])
async def invoice_dunning_history(
    invoice_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "view")),
):
    """Relances déjà adressées pour une facture (encart de la fiche)."""
    return await DunningService(session).history(invoice_id)


@router.get("/invoices/{invoice_id}", response_model=InvoiceRead)
async def get_invoice(
    invoice_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "view")),
):
    service = InvoiceService(session)
    invoice = await service.get_invoice(invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Facture introuvable")
    return invoice


@router.post(
    "/invoices/from-order",
    response_model=InvoiceRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_invoice_from_order(
    body: InvoiceFromOrder,
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "create")),
    _company: Company = Depends(require_company_profile),
):
    """Crée une facture depuis une commande (totale, solde ou acompte)."""
    service = InvoiceService(session)
    try:
        return await service.create_from_order(
            body.order_id,
            due_days=body.due_days,
            mode=body.mode,
            value=body.value,
            post=body.post,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.put("/invoices/{invoice_id}", response_model=InvoiceRead)
async def update_invoice(
    invoice_id: int,
    body: InvoiceUpdate,
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "edit")),
):
    """Édite une facture **brouillon** (lignes, remise, expédition, adresses).

    Une facture confirmée est figée : ``POST /invoices/{id}/reset-to-draft``
    la rouvre (sans paiement rattaché) avant toute modification.
    """
    service = InvoiceService(session)
    try:
        return await service.update_invoice(invoice_id, body)
    except ValueError as exc:
        code = (
            status.HTTP_404_NOT_FOUND
            if "introuvable" in str(exc)
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=code, detail=str(exc))


@router.post("/invoices/{invoice_id}/post", response_model=InvoiceRead)
async def post_invoice(
    invoice_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "edit")),
):
    """Confirme une facture brouillon (→ comptabilisée)."""
    service = InvoiceService(session)
    try:
        return await service.post_invoice(invoice_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/invoices/{invoice_id}/reset-to-draft", response_model=InvoiceRead)
async def reset_invoice_to_draft(
    invoice_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "edit")),
):
    """Remet une facture confirmée en brouillon (refusé si un paiement existe)."""
    service = InvoiceService(session)
    try:
        return await service.reset_to_draft(invoice_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/invoices/{invoice_id}/cancel", response_model=InvoiceRead)
async def cancel_invoice(
    invoice_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "cancel")),
):
    """Annule une facture non payée et libère la commande pour re-facturation."""
    service = InvoiceService(session)
    try:
        return await service.cancel(invoice_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/invoices/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_invoice(
    invoice_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("invoice", "delete")),
):
    """Supprime une facture — brouillon uniquement, aucun paiement rattaché."""
    service = InvoiceService(session)
    if await service.get_invoice(invoice_id) is None:
        raise HTTPException(status_code=404, detail="Facture introuvable")
    try:
        await service.delete_invoice(invoice_id, user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/invoices/{invoice_id}/print")
async def print_invoice(
    invoice_id: int,
    _: User = Depends(require_permission("invoice", "view")),
):
    """Génère le PDF de la facture (format A4)."""
    import io

    from fastapi.responses import StreamingResponse

    from app.core.documents.context import ContextBuilder
    from app.core.documents.engine import DocumentEngine
    from app.core.documents.naming import content_disposition

    try:
        context = await ContextBuilder().load_invoice(invoice_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Facture introuvable")
    engine = DocumentEngine()
    path = await engine.arender_invoice(invoice_id)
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


# --------------------------------------------------------------------------- #
# Diffusion du document (WhatsApp / e-mail)
#
# Aucune de ces routes n'est bloquante : si le canal n'est pas configuré, la
# réponse décrit le repli (`mode = "manual"`) et l'interface propose le
# téléchargement du PDF. La configuration se fait dans les paramètres de
# l'application (variables d'environnement pour les secrets).
# --------------------------------------------------------------------------- #
class SendInvoiceRequest(BaseModel):
    """Corps de ``POST /invoices/{id}/send``."""

    channel: Literal["email", "whatsapp"] = "whatsapp"
    message: str | None = None


def _delivery_payload(delivery) -> dict | None:
    if delivery is None:
        return None
    return {
        "id": delivery.id,
        "channel": delivery.channel,
        "mode": delivery.mode,
        "status": delivery.status,
        "recipient": delivery.recipient,
        "provider_ref": delivery.provider_ref,
        "error": delivery.error,
        "created_at": delivery.created_at.isoformat() if delivery.created_at else None,
    }


@router.post("/invoices/{invoice_id}/send")
async def send_invoice(
    invoice_id: int,
    body: SendInvoiceRequest,
    session: SessionDep,
    user: User = Depends(require_permission("invoice", "send")),
):
    """Envoie la facture par WhatsApp ou e-mail, ou indique le repli manuel."""
    invoice = await InvoiceService(session).get_invoice(invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Facture introuvable")

    try:
        outcome = await DocumentDispatcher(session).send_invoice(
            invoice,
            channel=body.channel,
            message=body.message,
            user_id=getattr(user, "id", None),
            send=not settings.document_send_async,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    await session.commit()

    # Envoi différé : la ligne `queued` est commitée, la tâche prend le relais.
    # Si le broker est indisponible, on envoie immédiatement (jamais de perte).
    if settings.document_send_async and outcome.delivery is not None:
        if not enqueue_delivery(outcome.delivery.id):
            await DocumentDispatcher(session).send_delivery_by_id(outcome.delivery.id)
            await session.commit()

    return {
        "mode": outcome.plan.mode,
        "channel": outcome.plan.channel,
        "reason": outcome.plan.reason,
        "message": outcome.plan.message,
        "recipient": outcome.recipient,
        "whatsapp_mode": outcome.plan.whatsapp_mode,
        "template": outcome.plan.template,
        "delivery": _delivery_payload(outcome.delivery),
        #: Toujours disponible : l'utilisateur peut télécharger et envoyer lui-même.
        "pdf_url": f"/api/v1/invoicing/invoices/{invoice_id}/print",
    }


@router.get("/invoices/{invoice_id}/deliveries")
async def list_invoice_deliveries(
    invoice_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "view")),
):
    """Historique des envois (50 derniers) pour une facture."""
    statement = (
        select(DocumentDelivery)
        .where(
            DocumentDelivery.doc_type == "invoice",
            DocumentDelivery.doc_id == invoice_id,
        )
        .order_by(DocumentDelivery.id.desc())
        .limit(50)
    )
    rows = (await session.execute(statement)).scalars().all()
    return [_delivery_payload(row) for row in rows]


class HistoryNote(BaseModel):
    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=document_history.NOTE_MAX_LENGTH
        ),
    ]


@router.get("/invoices/{invoice_id}/history")
async def get_invoice_history(
    invoice_id: int,
    session: SessionDep,
    limit: int = Query(default=200, ge=1, le=2000),
    _: User = Depends(require_permission("invoice", "view")),
):
    """Historique de la facture : auteurs, dates et modifications."""
    invoice = await InvoiceService(session).get_invoice(invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Facture introuvable")
    return await document_history.read_history(session, "invoice", invoice, limit)


@router.post("/invoices/{invoice_id}/history/notes", status_code=status.HTTP_201_CREATED)
async def add_invoice_note(
    invoice_id: int,
    body: HistoryNote,
    session: SessionDep,
    _: User = Depends(require_permission("invoice", "view")),
):
    """Ajoute une note interne, jamais visible du client ni modifiable."""
    invoice = await InvoiceService(session).get_invoice(invoice_id)
    if invoice is None:
        raise HTTPException(status_code=404, detail="Facture introuvable")
    await document_history.add_note(session, "invoice", invoice, body.text)
    return {"ok": True}
