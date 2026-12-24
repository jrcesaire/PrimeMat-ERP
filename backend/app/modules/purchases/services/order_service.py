"""
Service Bon de Commande (BC) — CRUD, workflow, conversion depuis DA.

Workflow (enum ``PurchaseOrderStatus``) :
    draft → pending → confirmed → partially_received → received → done
    draft / pending → cancelled

La conversion d'une demande approuvée crée un BC brouillon pré-rempli
(``origin_request_id`` tracé), sans consommer de stock.
"""
from __future__ import annotations

import logging
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.documents.engine import cut_label
from app.core.services.sequence_service import SequenceService
from app.modules.purchases.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseRequest,
)
from app.modules.purchases.schemas import (
    PurchaseOrderCreate,
    PurchaseOrderUpdate,
)
from app.modules.sales.models.quote import Quote, QuoteLine
from app.shared.enums import PurchaseOrderStatus, PurchaseRequestStatus
from app.shared.query import apply_sort, count_query

logger = logging.getLogger(__name__)


def _recompute_totals(order: PurchaseOrder) -> None:
    """Recalcule les totaux de l'en-tête depuis les lignes."""
    untaxed = sum(line.subtotal for line in order.lines)
    tax = sum(line.tax_amount for line in order.lines)
    order.amount_untaxed = untaxed
    order.amount_total = untaxed + tax
    order.tax_amount = tax


def _line_from_quote(line: QuoteLine, company_id: int) -> PurchaseOrderLine:
    """Ligne de BC : désignation complète, longueurs à couper et prix d'achat."""
    product, variant = line.product, line.variant
    by_length = bool(line.sell_by_length)
    name = " ".join(
        part for part in (product.name if product else None, line.variant_name) if part
    )
    parts = [name, line.description if line.description != name else None]
    if by_length:
        parts.append(", ".join(cut_label(cut) for cut in line.cuts))
    price = (variant.purchase_price if variant else None) or (
        product.purchase_price if product else None
    )
    return PurchaseOrderLine(
        product_id=line.product_id,
        description=" — ".join(part for part in parts if part)[:500],
        quantity=(line.total_length or line.quantity) if by_length else line.quantity,
        unit=line.unit or ("ml" if by_length else None),
        unit_price=price or 0,
        tax_rate=0,
        discount_percent=0,
        company_id=company_id,
    )


class OrderService:
    """Gestion des bons de commande fournisseur."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.sequences = SequenceService(session)

    # ------------------------------------------------------------------ #
    # Lecture
    # ------------------------------------------------------------------ #
    async def list_orders(
        self,
        skip: int = 0,
        limit: int = 100,
        status: str | None = None,
        supplier_id: int | None = None,
        origin_quote_id: int | None = None,
        sort: str | None = None,
        order: str = "desc",
    ) -> list[PurchaseOrder]:
        stmt = select(PurchaseOrder).options(
            selectinload(PurchaseOrder.lines),
            selectinload(PurchaseOrder.supplier),
        )
        stmt = self._filtered(stmt, status, supplier_id, origin_quote_id)
        if sort:
            stmt = apply_sort(
                stmt,
                {
                    "number": PurchaseOrder.number,
                    "order_date": PurchaseOrder.order_date,
                    "expected_date": PurchaseOrder.expected_date,
                    "amount_total": PurchaseOrder.amount_total,
                    "status": PurchaseOrder.status,
                },
                sort,
                order,
            )
        else:
            # Sans tri explicite : les plus récents d'abord (comportement historique).
            stmt = stmt.order_by(PurchaseOrder.id.desc())
        result = await self.session.execute(stmt.offset(skip).limit(limit))
        return list(result.scalars().all())

    async def count_orders(
        self,
        status: str | None = None,
        supplier_id: int | None = None,
        origin_quote_id: int | None = None,
    ) -> int:
        """Nombre total de bons de commande (mêmes filtres que `list_orders`)."""
        stmt = self._filtered(
            select(PurchaseOrder.id), status, supplier_id, origin_quote_id
        )
        return int(await self.session.scalar(count_query(stmt)) or 0)

    @staticmethod
    def _filtered(
        stmt,
        status: str | None,
        supplier_id: int | None,
        origin_quote_id: int | None,
    ):
        if status:
            stmt = stmt.where(PurchaseOrder.status == status)
        if supplier_id:
            stmt = stmt.where(PurchaseOrder.supplier_id == supplier_id)
        if origin_quote_id:
            stmt = stmt.where(PurchaseOrder.origin_quote_id == origin_quote_id)
        return stmt

    async def get_order(self, order_id: int) -> PurchaseOrder | None:
        stmt = (
            select(PurchaseOrder)
            .options(
                selectinload(PurchaseOrder.lines).selectinload(PurchaseOrderLine.product),
                selectinload(PurchaseOrder.supplier),
                selectinload(PurchaseOrder.receptions),
            )
            .where(PurchaseOrder.id == order_id)
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    # ------------------------------------------------------------------ #
    # Écriture
    # ------------------------------------------------------------------ #
    async def create_order(
        self, data: PurchaseOrderCreate, company_id: int
    ) -> PurchaseOrder:
        if not data.lines:
            raise ValueError("Le bon de commande doit comporter au moins une ligne.")

        number = await self.sequences.next_value("purchase_order", "BC")
        order = PurchaseOrder(
            number=number,
            supplier_id=data.supplier_id,
            origin_request_id=data.origin_request_id,
            status=PurchaseOrderStatus.DRAFT.value,
            order_date=data.order_date,
            expected_date=data.expected_date,
            currency_code=data.currency_code,
            payment_terms_days=data.payment_terms_days,
            notes=data.notes,
            company_id=company_id,
        )
        self.session.add(order)

        # Lignes rattachées via la collection (`lines.append`) : un `session.add`
        # avec `order_id=` laisserait `order.lines` non chargée → lazy-load async
        # (MissingGreenlet) dans `_recompute_totals` et la sérialisation réponse.
        for line_data in data.lines:
            tax_rate = line_data.tax_rate or data.tax_percent
            order.lines.append(
                PurchaseOrderLine(
                    product_id=line_data.product_id,
                    description=line_data.description,
                    quantity=line_data.quantity,
                    unit=line_data.unit,
                    unit_price=line_data.unit_price,
                    tax_rate=tax_rate,
                    discount_percent=line_data.discount_percent,
                    company_id=company_id,
                )
            )

        _recompute_totals(order)
        await self.session.commit()
        await self.session.refresh(order)
        logger.info("BC %s créée (%s)", number, order.status)
        return order


    async def update_order(
        self, order_id: int, data: PurchaseOrderUpdate
    ) -> PurchaseOrder | None:
        order = await self.get_order(order_id)
        if order is None:
            return None
        if order.status != PurchaseOrderStatus.DRAFT.value:
            raise ValueError("Seul un bon de commande brouillon peut être modifié.")

        for field in ("supplier_id", "order_date", "expected_date",
                      "currency_code", "payment_terms_days", "notes"):
            value = getattr(data, field, None)
            if value is not None:
                setattr(order, field, value)

        if data.lines is not None:
            if not data.lines:
                raise ValueError("Le bon de commande doit comporter au moins une ligne.")
            order.lines.clear()
            await self.session.flush()
            for line_data in data.lines:
                order.lines.append(
                    PurchaseOrderLine(
                        product_id=line_data.product_id,
                        description=line_data.description,
                        quantity=line_data.quantity,
                        unit=line_data.unit,
                        unit_price=line_data.unit_price,
                        tax_rate=line_data.tax_rate,
                        discount_percent=line_data.discount_percent,
                        company_id=order.company_id,
                    )
                )

        _recompute_totals(order)
        await self.session.commit()
        await self.session.refresh(order)
        return order

    # ------------------------------------------------------------------ #
    # Workflow
    # ------------------------------------------------------------------ #
    async def submit(self, order_id: int) -> PurchaseOrder | None:
        """Brouillon → en attente de confirmation."""
        order = await self.get_order(order_id)
        if order is None:
            return None
        if order.status != PurchaseOrderStatus.DRAFT.value:
            raise ValueError("Seul un brouillon peut être soumis.")
        order.status = PurchaseOrderStatus.PENDING.value
        await self.session.commit()
        await self.session.refresh(order)
        return order

    async def confirm(self, order_id: int) -> PurchaseOrder | None:
        """Confirmation — la BC est validée et peut être réceptionnée."""
        order = await self.get_order(order_id)
        if order is None:
            return None
        if order.status not in (
            PurchaseOrderStatus.DRAFT.value,
            PurchaseOrderStatus.PENDING.value,
        ):
            raise ValueError("Seul un brouillon ou une demande en attente peut être confirmée.")
        order.status = PurchaseOrderStatus.CONFIRMED.value
        order.confirmed_at = datetime.utcnow()
        await self.session.commit()
        await self.session.refresh(order)
        logger.info("BC %s confirmée", order.number)
        return order

    async def cancel(self, order_id: int) -> PurchaseOrder | None:
        order = await self.get_order(order_id)
        if order is None:
            return None
        if order.status in (
            PurchaseOrderStatus.RECEIVED.value,
            PurchaseOrderStatus.DONE.value,
            PurchaseOrderStatus.CANCELLED.value,
        ):
            raise ValueError("Cette commande ne peut plus être annulée.")
        order.status = PurchaseOrderStatus.CANCELLED.value
        order.cancelled_at = datetime.utcnow()
        await self.session.commit()
        await self.session.refresh(order)
        logger.info("BC %s annulée", order.number)
        return order



    # ------------------------------------------------------------------ #
    # Conversion depuis une demande approuvée
    # ------------------------------------------------------------------ #
    async def convert_from_request(
        self, request_id: int, company_id: int
    ) -> PurchaseOrder:
        """Crée un BC brouillon à partir d'une DA approuvée."""
        request = await self.session.get(PurchaseRequest, request_id)
        if request is None:
            raise ValueError("Demande d'achat introuvable.")
        if request.status != PurchaseRequestStatus.APPROVED.value:
            raise ValueError("Seule une demande approuvée peut être convertie.")

        supplier_id = request.supplier_id
        if supplier_id is None:
            raise ValueError(
                "La demande n'a pas de fournisseur — choisissez-en un avant conversion."
            )

        number = await self.sequences.next_value("purchase_order", "BC")
        order = PurchaseOrder(
            number=number,
            supplier_id=supplier_id,
            origin_request_id=request.id,
            status=PurchaseOrderStatus.DRAFT.value,
            order_date=request.needed_by or request.request_date,
            expected_date=request.needed_by,
            notes=request.notes,
            company_id=company_id,
        )

        for req_line in request.lines:
            order.lines.append(
                PurchaseOrderLine(
                    product_id=req_line.product_id,
                    description=req_line.description,
                    quantity=req_line.quantity,
                    unit=req_line.unit,
                    unit_price=req_line.estimated_unit_price,
                    tax_rate=0,
                    company_id=company_id,
                )
            )

        self.session.add(order)
        _recompute_totals(order)
        request.status = PurchaseRequestStatus.CONVERTED.value
        await self.session.commit()
        await self.session.refresh(order)
        logger.info("Demande %s convertie en BC %s", request.number, number)
        return order

    # ------------------------------------------------------------------ #
    # Création depuis un devis confirmé
    # ------------------------------------------------------------------ #
    async def create_from_quote(self, quote_id: int) -> PurchaseOrder:
        """Bon de commande reprenant tous les produits d'un devis confirmé.

        Un devis ne donne qu'un bon actif : s'il existe déjà, il est renvoyé.
        Les prix de vente ne sont jamais repris ; le prix unitaire est le prix
        d'achat du catalogue.
        """
        quote = await self.session.scalar(
            select(Quote)
            .options(
                selectinload(Quote.lines).options(
                    selectinload(QuoteLine.product),
                    selectinload(QuoteLine.variant),
                    selectinload(QuoteLine.cuts),
                )
            )
            .where(Quote.id == quote_id)
            .execution_options(populate_existing=True)
        )
        if quote is None:
            raise ValueError("Devis introuvable.")
        if quote.status != "confirmed":
            raise ValueError("Confirmez le devis avant de créer son bon de commande.")

        existing = await self.session.scalar(
            select(PurchaseOrder)
            .where(
                PurchaseOrder.origin_quote_id == quote.id,
                PurchaseOrder.status != PurchaseOrderStatus.CANCELLED.value,
            )
            .order_by(PurchaseOrder.id.desc())
            .limit(1)
        )
        if existing is not None:
            return existing

        lines = [line for line in quote.lines if line.product_id or line.description]
        if not lines:
            raise ValueError("Le devis ne comporte aucun produit.")

        order = PurchaseOrder(
            number=await self.sequences.next_value(
                "purchase_order", "BC", company_id=quote.company_id
            ),
            origin_quote_id=quote.id,
            status=PurchaseOrderStatus.DRAFT.value,
            order_date=date.today(),
            currency_code=quote.currency_code,
            company_id=quote.company_id,
        )
        for line in lines:
            order.lines.append(_line_from_quote(line, quote.company_id))
        self.session.add(order)
        _recompute_totals(order)
        await self.session.commit()
        await self.session.refresh(order)
        logger.info("BC %s créé depuis le devis %s", order.number, quote.reference)
        return order

    # ------------------------------------------------------------------ #
    # Réception (appelé par ReceptionService)
    # ------------------------------------------------------------------ #
    async def refresh_receipt_status(self, order_id: int) -> None:
        """Recalcule le statut BC d'après les quantités reçues."""
        order = await self.get_order(order_id)
        if order is None:
            return
        if order.status not in (
            PurchaseOrderStatus.CONFIRMED.value,
            PurchaseOrderStatus.PARTIALLY_RECEIVED.value,
            PurchaseOrderStatus.RECEIVED.value,
        ):
            return
        if not order.lines:
            return
        all_received = all(
            float(l.quantity_received) >= float(l.quantity) for l in order.lines
        )
        any_received = any(float(l.quantity_received) > 0 for l in order.lines)
        if all_received:
            order.status = PurchaseOrderStatus.RECEIVED.value
        elif any_received:
            order.status = PurchaseOrderStatus.PARTIALLY_RECEIVED.value
        await self.session.commit()

