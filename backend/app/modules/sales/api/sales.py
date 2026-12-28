"""
Endpoints API du module Ventes — devis et commandes.
"""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, UploadFile, status
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import SessionDep
from app.core.config import settings
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.company import require_company_profile
from app.core.dependencies.permissions import (
    get_user_permissions,
    require_permission,
)
from app.core.models.company import Company
from app.core.models.document_delivery import DocumentDelivery
from app.core.models.user import User
from app.core.notifications.dispatcher import DocumentDispatcher
from app.core.notifications.queue import enqueue_delivery
from app.core.services import document_history
from app.modules.crm.models.partner import Partner
from app.modules.crm.services.credit_service import CreditLimitError
from app.modules.sales.api.quote_share import public_base_url, quote_path
from app.modules.sales.schemas import (
    PosSaleCreate,
    QuoteCreate,
    QuoteInvoiceCreate,
    QuoteInvoiceRead,
    QuoteRead,
    QuoteUpdate,
    SalesOrderCreate,
    SalesOrderRead,
    SalesOrderUpdate,
)
from app.modules.sales.services.export_service import SalesExportService
from app.modules.sales.services.import_service import SalesImportService
from app.modules.sales.services.order_service import OrderService
from app.modules.sales.services.pos_service import PosService
from app.modules.sales.services.quote_service import QuoteService
from app.modules.sales.services.quote_share_service import QuoteShareService
from app.shared.file_export import export_response
from app.shared.file_import import read_rows_from_bytes
from app.shared.pagination import Limit, Skip, set_total_count

router = APIRouter()


def _sales_error(exc: ValueError) -> HTTPException:
    """Refus métier en 400, ou 409 codé si un responsable peut y déroger."""
    if isinstance(exc, CreditLimitError):
        return HTTPException(
            status_code=409,
            detail={"code": "credit_limit", "message": str(exc)},
        )
    return HTTPException(status_code=400, detail=str(exc))


async def _check_credit_override(user: User, session, requested: bool) -> None:  # noqa: ANN001
    """La dérogation au plafond de crédit est réservée aux responsables."""
    if not requested or user.is_superuser:
        return
    permissions = await get_user_permissions(user, session)
    if "*" not in permissions and "order:credit_override" not in permissions:
        raise HTTPException(
            status_code=403,
            detail="Seul un responsable peut dépasser le plafond de crédit.",
        )


# ------------------------------------------------------------------ #
# Devis
# ------------------------------------------------------------------ #
async def _partner_labels(
    session: AsyncSession, documents: list
) -> dict[int, dict[str, str | None]]:
    """Nom et téléphone des clients d'une page de documents.

    Les fiches propres à un autre établissement restent lisibles ici : le
    document visible doit toujours nommer son client.
    """
    rows = await session.execute(
        select(Partner.id, Partner.name, Partner.phone)
        .where(Partner.id.in_({document.partner_id for document in documents}))
        .execution_options(include_all_agencies=True)
    )
    return {
        partner_id: {"partner_name": name, "partner_phone": phone}
        for partner_id, name, phone in rows.all()
    }


@router.get("/quotes", response_model=list[QuoteRead])
async def list_quotes(
    session: SessionDep,
    response: Response,
    skip: Skip = 0,
    limit: Limit = 100,
    partner_id: int | None = None,
    q: str | None = None,
    status: str | None = None,
    _: User = Depends(require_permission("quote", "view")),
):
    """Devis, plus récents d'abord (total dans ``X-Total-Count``).

    ``q`` cherche la référence, le nom ou le téléphone du client.
    """
    service = QuoteService(session)
    filters = {"partner_id": partner_id, "q": q, "status": status}
    set_total_count(response, await service.count_quotes(**filters))
    quotes = await service.list_quotes(skip=skip, limit=limit, **filters)
    labels = await _partner_labels(session, quotes)
    return [
        QuoteRead.model_validate(quote).model_copy(
            update=labels.get(quote.partner_id, {})
        )
        for quote in quotes
    ]


# Déclaré AVANT /quotes/{quote_id} : sinon « export » serait capturé comme
# identifiant et renverrait 422.
@router.get("/quotes/export")
async def export_quotes(
    session: SessionDep,
    format: str = "xlsx",
    template: bool = False,
    _: User = Depends(require_permission("quote", "view")),
):
    """Export Excel / CSV des devis — une ligne par article.

    ``format`` : ``xlsx`` (défaut) ou ``csv`` ; ``template=1`` : en‑têtes seuls.
    """
    headers, rows = await SalesExportService(session).quotes(
        include_rows=not template
    )
    return export_response(format, "Devis", headers, rows)


@router.post("/quotes", response_model=QuoteRead, status_code=status.HTTP_201_CREATED)
async def create_quote(
    body: QuoteCreate,
    session: SessionDep,
    current_user: User = Depends(require_permission("quote", "create")),
    _company: Company = Depends(require_company_profile),
):
    service = QuoteService(session)
    try:
        return await service.create_quote(body, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/quotes/{quote_id}", response_model=QuoteRead)
async def get_quote(
    quote_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("quote", "view")),
):
    service = QuoteService(session)
    quote = await service.get_quote(quote_id)
    if quote is None:
        raise HTTPException(status_code=404, detail="Devis introuvable")
    return quote


@router.put("/quotes/{quote_id}", response_model=QuoteRead)
async def update_quote(
    quote_id: int,
    body: QuoteUpdate,
    session: SessionDep,
    current_user: User = Depends(require_permission("quote", "edit")),
):
    """Met à jour un devis brouillon (client, notes et lignes remplaçables)."""
    service = QuoteService(session)
    try:
        return await service.update_quote(quote_id, body, current_user)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/quotes/{quote_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quote(
    quote_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("quote", "delete")),
):
    """Supprime un devis brouillon (lignes et coupes incluses)."""
    service = QuoteService(session)
    try:
        await service.delete_quote(quote_id, user_id=user.id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/quotes/{quote_id}/confirm", response_model=SalesOrderRead)
async def confirm_quote(
    quote_id: int,
    session: SessionDep,
    credit_override: bool = False,
    user: User = Depends(require_permission("quote", "confirm")),
):
    """Confirme un devis → commande confirmée, stock réservé.

    ``credit_override`` : dérogation au plafond de crédit (responsable).
    """
    await _check_credit_override(user, session, credit_override)
    service = QuoteService(session)
    if await service.get_quote(quote_id) is None:
        raise HTTPException(status_code=404, detail="Devis introuvable")
    try:
        return await service.confirm_quote(
            quote_id, credit_override=credit_override, user_id=user.id
        )
    except ValueError as exc:
        raise _sales_error(exc)


@router.post("/quotes/{quote_id}/cancel", response_model=QuoteRead)
async def cancel_quote(
    quote_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("quote", "edit")),
):
    """Annule un devis confirmé non facturé : quantités réservées libérées."""
    try:
        return await QuoteService(session).cancel_quote(quote_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/quotes/{quote_id}/back-to-draft", response_model=QuoteRead)
async def quote_back_to_draft(
    quote_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("quote", "edit")),
):
    """Remet au brouillon un devis annulé ou confirmé."""
    service = QuoteService(session)
    try:
        return await service.back_to_draft(quote_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/quotes/{quote_id}/invoice", response_model=QuoteInvoiceRead)
async def create_quote_invoice(
    quote_id: int,
    body: QuoteInvoiceCreate,
    session: SessionDep,
    user: User = Depends(require_permission("invoice", "create")),
    _company: Company = Depends(require_company_profile),
):
    """Parcours de vente — « Créer facture » depuis un devis confirmé.

    Enchaîne les étapes sans changer de module :

    1. confirmation du devis si nécessaire (commande créée ou réutilisée) ;
    2. facturation de la commande liée (totale, acompte % ou acompte fixe).

    **Idempotent** : si la commande est déjà entièrement facturée, la facture
    existante est renvoyée avec ``created=False`` — le bouton « Créer facture »
    fait alors office de « Voir la facture ».
    """
    from sqlalchemy import select as _select

    from app.modules.invoicing.models.invoice import Invoice
    from app.modules.invoicing.services.invoice_service import InvoiceService

    await _check_credit_override(user, session, body.credit_override)
    quote_service = QuoteService(session)
    if await quote_service.get_quote(quote_id) is None:
        raise HTTPException(status_code=404, detail="Devis introuvable")
    try:
        order = await quote_service.confirm_quote(
            quote_id, credit_override=body.credit_override, user_id=user.id
        )
    except ValueError as exc:
        raise _sales_error(exc)

    invoice_service = InvoiceService(session)
    created = True
    try:
        invoice = await invoice_service.create_from_order(
            order.id,
            due_days=body.due_days,
            mode=body.mode,
            value=body.value,
            post=body.post,
        )
    except ValueError as exc:
        # Commande déjà facturée : on renvoie la facture existante au lieu
        # d'échouer — le parcours reste ainsi re-jouable.
        if "entièrement facturée" not in str(exc):
            raise HTTPException(status_code=400, detail=str(exc))
        result = await session.execute(
            _select(Invoice)
            .where(Invoice.order_id == order.id)
            .order_by(Invoice.id.desc())
            .limit(1)
        )
        invoice = result.scalar_one_or_none()
        if invoice is None:
            raise HTTPException(status_code=400, detail=str(exc))
        created = False

    quote = await quote_service.get_quote(quote_id)
    return QuoteInvoiceRead(
        quote_id=quote_id,
        quote_reference=getattr(quote, "reference", "") or "",
        order_id=order.id,
        order_reference=order.reference,
        invoice_id=invoice.id,
        invoice_reference=invoice.reference,
        invoice_status=invoice.status,
        created=created,
    )


# ------------------------------------------------------------------ #
# Commandes
# ------------------------------------------------------------------ #
@router.get("/orders", response_model=list[SalesOrderRead])
async def list_orders(
    session: SessionDep,
    response: Response,
    skip: Skip = 0,
    limit: Limit = 100,
    partner_id: int | None = None,
    include_pos: bool = False,
    q: str | None = None,
    status: str | None = None,
    quote_id: int | None = None,
    _: User = Depends(require_permission("order", "view")),
):
    """Commandes, ventes comptoir exclues par défaut (total dans ``X-Total-Count``).

    ``q`` cherche la référence, le nom ou le téléphone du client.
    """
    service = OrderService(session)
    filters = {
        "partner_id": partner_id, "include_pos": include_pos, "q": q,
        "status": status, "quote_id": quote_id,
    }
    set_total_count(response, await service.count_orders(**filters))
    orders = await service.list_orders(skip=skip, limit=limit, **filters)
    labels = await _partner_labels(session, orders)
    invoiced = await service.invoiced_totals([order.id for order in orders])
    return [
        SalesOrderRead.model_validate(order).model_copy(
            update={
                **labels.get(order.partner_id, {}),
                "invoiced_total": invoiced.get(order.id, 0.0),
            }
        )
        for order in orders
    ]


# Déclaré AVANT /orders/{order_id} : sinon « export » serait capturé comme
# identifiant et renverrait 422.
@router.get("/orders/export")
async def export_orders(
    session: SessionDep,
    format: str = "xlsx",
    template: bool = False,
    include_pos: bool = False,
    _: User = Depends(require_permission("order", "view")),
):
    """Export Excel / CSV des commandes — une ligne par article.

    Colonnes compatibles avec ``POST /sales/orders/import`` : le fichier
    exporté se réimporte tel quel (``statut`` et ``montant_document`` sont
    ignorés par l'import).

    ``format`` : ``xlsx`` (défaut) ou ``csv`` ; ``template=1`` : en‑têtes seuls.
    """
    headers, rows = await SalesExportService(session).orders(
        include_rows=not template, include_pos=include_pos
    )
    return export_response(format, "Commandes", headers, rows)


@router.post("/orders", response_model=SalesOrderRead, status_code=status.HTTP_201_CREATED)
async def create_order(
    body: SalesOrderCreate,
    session: SessionDep,
    _: User = Depends(require_permission("order", "create")),
    _company: Company = Depends(require_company_profile),
):
    service = OrderService(session)
    try:
        return await service.create_order(body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/orders/{order_id}", response_model=SalesOrderRead)
async def get_order(
    order_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("order", "view")),
):
    service = OrderService(session)
    order = await service.get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Commande introuvable")
    return order


@router.put("/orders/{order_id}", response_model=SalesOrderRead)
async def update_order(
    order_id: int,
    body: SalesOrderUpdate,
    session: SessionDep,
    _: User = Depends(require_permission("order", "edit")),
):
    """Met à jour une commande brouillon (client, notes et lignes remplaçables)."""
    service = OrderService(session)
    try:
        return await service.update_order(order_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/orders/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_order(
    order_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("order", "delete")),
):
    """Supprime une commande brouillon (lignes et coupes incluses)."""
    service = OrderService(session)
    try:
        await service.delete_order(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/orders/{order_id}/print")
async def print_order(
    order_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("order", "view")),
):
    """PDF d'une commande.

    - vente comptoir (``pos``)  → ticket de caisse 80 mm
    - autre commande            → facture (auto-générée si absente)
    """
    import io

    from fastapi.responses import StreamingResponse
    from sqlalchemy import select as _select

    from app.core.documents.context import ContextBuilder
    from app.core.documents.engine import DocumentEngine
    from app.core.documents.naming import content_disposition
    from app.modules.invoicing.models.invoice import Invoice
    from app.modules.invoicing.services.invoice_service import InvoiceService
    from app.modules.sales.services.order_service import OrderService

    engine = DocumentEngine()
    builder = ContextBuilder()

    service = OrderService(session)
    order = await service.get_order(order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Commande introuvable")

    if order.fulfillment_mode == "pos":
        try:
            context = await builder.load_pos(order_id)
            path = await engine.arender_pos_ticket(order_id)
        except ValueError:
            raise HTTPException(status_code=404, detail="Vente introuvable")
    else:
        # Facture liée existante ? Sinon génération automatique.
        result = await session.execute(
            _select(Invoice).where(Invoice.order_id == order_id).limit(1)
        )
        invoice = result.scalar_one_or_none()
        if invoice is None:
            try:
                invoice = await InvoiceService(session).create_from_order(order_id)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
        context = await builder.load_invoice(invoice.id)
        path = await engine.arender_invoice(invoice.id)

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


@router.post("/orders/{order_id}/confirm")
async def confirm_order(
    order_id: int,
    session: SessionDep,
    credit_override: bool = False,
    user: User = Depends(require_permission("order", "confirm")),
):
    """Confirme une commande : réserve le stock et calcule les besoins d'achat."""
    await _check_credit_override(user, session, credit_override)
    service = OrderService(session)
    if await service.get_order(order_id) is None:
        raise HTTPException(status_code=404, detail="Commande introuvable")
    try:
        return await service.confirm_order(
            order_id, credit_override=credit_override, user_id=user.id
        )
    except ValueError as exc:
        raise _sales_error(exc)


@router.post("/orders/{order_id}/close", response_model=SalesOrderRead)
async def close_order(
    order_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("order", "edit")),
):
    """Clôture la vente (facture soldée + bons de livraison terminés)."""
    service = OrderService(session)
    try:
        return await service.close_order(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/orders/{order_id}/back-to-draft", response_model=SalesOrderRead)
async def order_back_to_draft(
    order_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("order", "edit")),
):
    """Remet une commande confirmée au brouillon (libère les réservations).

    Refusé si une facture ou un bon de livraison est déjà lié.
    """
    service = OrderService(session)
    try:
        return await service.back_to_draft(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
@router.get("/quotes/{quote_id}/print")
async def print_quote(
    quote_id: int,
    _: User = Depends(require_permission("quote", "view")),
):
    """PDF du devis — format A4, coupes BAC préservées."""
    import io

    from fastapi.responses import StreamingResponse

    from app.core.documents.context import ContextBuilder
    from app.core.documents.engine import DocumentEngine
    from app.core.documents.naming import content_disposition

    try:
        context = await ContextBuilder().load_quote(quote_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Devis introuvable")
    engine = DocumentEngine()
    path = await engine.arender_quote(quote_id)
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


@router.get("/quotes/{quote_id}/preview-html")
async def preview_quote_html(
    quote_id: int,
    _: User = Depends(require_permission("quote", "view")),
):
    """Aperçu HTML du devis (pour le rendu navigateur)."""
    from fastapi.responses import HTMLResponse

    from app.core.documents.context import ContextBuilder
    from app.core.documents.engine import DocumentEngine

    try:
        context = await ContextBuilder().load_quote(quote_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Devis introuvable")
    engine = DocumentEngine()
    return HTMLResponse(engine.render_to_html("quote.html", context))


# ------------------------------------------------------------------ #
# Import en masse de commandes (Excel / CSV)
# ------------------------------------------------------------------ #
@router.post("/orders/import")
async def import_orders(
    file: UploadFile,
    session: SessionDep,
    user: User = Depends(require_permission("order", "create")),
):
    """Import de commandes depuis un fichier .xlsx ou .csv (une ligne = un article).

    Colonnes attendues (première ligne d'en-têtes) ::
        client | produit | quantite | prix_unitaire | remise | date
        | reference_commande (facultative : regroupe les lignes)

    Les commandes sont créées en brouillon ; clients et produits inconnus
    sont créés à la volée, le prix unitaire absent reprend le prix catalogue.
    """
    content = await file.read()
    rows = read_rows_from_bytes(file.filename or "import.csv", content)
    service = SalesImportService(session, company_id=user.company_id)
    return await service.import_orders(rows)


# ------------------------------------------------------------------ #
# Point de vente (comptoir)
# ------------------------------------------------------------------ #
@router.get("/pos/sales")
async def list_pos_sales(
    session: SessionDep,
    skip: Skip = 0,
    limit: Limit = 15,
    include_archived: bool = False,
    _: User = Depends(require_permission("order", "view")),
):
    """Historique des ventes comptoir — plus récent d'abord, paginé."""
    service = PosService(session)
    return await service.list_pos_sales(
        skip=skip, limit=limit, include_archived=include_archived
    )


@router.get("/pos/sales/{order_id}")
async def get_pos_sale(
    order_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("order", "view")),
):
    """Détail d'une vente comptoir (consultation seule, sans effet de bord)."""
    service = PosService(session)
    try:
        return await service.get_pos_sale(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/pos/sales/{order_id}/archive")
async def archive_pos_sale(
    order_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("order", "edit")),
):
    """Archive une vente comptoir (masquage d'historique — comptabilité conservée)."""
    service = PosService(session)
    try:
        return await service.archive_pos_sale(order_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/pos/sales")
async def create_pos_sale(
    body: PosSaleCreate,
    session: SessionDep,
    user: User = Depends(require_permission("order", "create")),
    _company: Company = Depends(require_company_profile),
):
    """Vente comptoir simple → commande + stock + facture + paiement.

    Sans ``partner_id``, le service rattache la vente au partenaire walk-in
    « Client de passage » (encaissement sans client imposé).
    """
    service = PosService(session)
    try:
        return await service.create_pos_sale(
            body, company_id=user.company_id, user_id=user.id
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/pos/sales/{order_id}/ticket-html")
async def print_pos_ticket_html(
    order_id: int,
    _: User = Depends(require_permission("order", "view")),
):
    """Ticket de caisse en HTML (impression directe sur imprimante POS 80 mm).

    Le frontend ouvre ce HTML dans une fenêtre d'impression système :
    aucun PDF n'est généré ni téléchargé pour les tickets.
    """
    from fastapi.responses import HTMLResponse

    from app.core.documents.context import ContextBuilder
    from app.core.documents.engine import DocumentEngine

    try:
        context = await ContextBuilder().load_pos(order_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Vente introuvable")
    html = DocumentEngine().render_to_html("pos_ticket.html", context)
    return HTMLResponse(html)


@router.get("/pos/sales/{order_id}/ticket")
async def print_pos_ticket(
    order_id: int,
    _: User = Depends(require_permission("order", "view")),
):
    """Ticket de caisse (80 mm) avec QR code en bas."""
    import io

    from fastapi.responses import StreamingResponse

    from app.core.documents.context import ContextBuilder
    from app.core.documents.engine import DocumentEngine
    from app.core.documents.naming import content_disposition

    try:
        context = await ContextBuilder().load_pos(order_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Vente introuvable")
    engine = DocumentEngine()
    path = await engine.arender_pos_ticket(order_id)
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
# Diffusion du devis (WhatsApp / e-mail)
#
# Même contrat que la facture : aucune impasse. Si le canal n'est pas
# configuré, la réponse décrit le repli (`mode = "manual"`) et l'interface
# propose le téléchargement du PDF.
# --------------------------------------------------------------------------- #
class SendQuoteRequest(BaseModel):
    """Corps de ``POST /quotes/{id}/send``."""

    channel: Literal["email", "whatsapp"] = "whatsapp"
    message: str | None = None


def _quote_delivery_payload(delivery) -> dict | None:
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


@router.post("/quotes/{quote_id}/send")
async def send_quote(
    quote_id: int,
    body: SendQuoteRequest,
    request: Request,
    session: SessionDep,
    user: User = Depends(require_permission("quote", "send")),
):
    """Envoie le devis par WhatsApp ou e-mail, ou indique le repli manuel."""
    quote = await QuoteService(session).get_quote(quote_id)
    if quote is None:
        raise HTTPException(status_code=404, detail="Devis introuvable")

    # Le message porte aussi le lien de validation en ligne ; un devis qui ne
    # peut pas être partagé part comme avant, avec son seul PDF.
    online_url = None
    base_url = await public_base_url(session, request)
    if base_url and quote.status == "draft":
        try:
            online_url = base_url + quote_path(await QuoteShareService(session).share(quote))
        except ValueError:
            pass

    try:
        outcome = await DocumentDispatcher(session).send_quote(
            quote,
            channel=body.channel,
            message=body.message,
            online_url=online_url,
            user_id=getattr(user, "id", None),
            send=not settings.document_send_async,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    await session.commit()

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
        "delivery": _quote_delivery_payload(outcome.delivery),
        "pdf_url": f"/api/v1/sales/quotes/{quote_id}/print",
    }


@router.get("/quotes/{quote_id}/deliveries")
async def list_quote_deliveries(
    quote_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("quote", "view")),
):
    """Historique des envois (50 derniers) pour un devis."""
    statement = (
        select(DocumentDelivery)
        .where(
            DocumentDelivery.doc_type == "quote",
            DocumentDelivery.doc_id == quote_id,
        )
        .order_by(DocumentDelivery.id.desc())
        .limit(50)
    )
    rows = (await session.execute(statement)).scalars().all()
    return [_quote_delivery_payload(row) for row in rows]


class HistoryNote(BaseModel):
    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=document_history.NOTE_MAX_LENGTH
        ),
    ]


@router.get("/quotes/{quote_id}/history")
async def get_quote_history(
    quote_id: int,
    session: SessionDep,
    limit: int = Query(default=200, ge=1, le=2000),
    _: User = Depends(require_permission("quote", "view")),
):
    """Historique du devis : auteurs, dates et modifications."""
    quote = await QuoteService(session).get_quote(quote_id)
    if quote is None:
        raise HTTPException(status_code=404, detail="Devis introuvable")
    return await document_history.read_history(session, "quote", quote, limit)


@router.post("/quotes/{quote_id}/history/notes", status_code=status.HTTP_201_CREATED)
async def add_quote_note(
    quote_id: int,
    body: HistoryNote,
    session: SessionDep,
    _: User = Depends(require_permission("quote", "view")),
):
    """Ajoute une note interne, jamais visible du client ni modifiable."""
    quote = await QuoteService(session).get_quote(quote_id)
    if quote is None:
        raise HTTPException(status_code=404, detail="Devis introuvable")
    await document_history.add_note(session, "quote", quote, body.text)
    return {"ok": True}
