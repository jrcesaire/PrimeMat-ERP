"""Service Point de Vente — vente comptoir simple (panier → ticket).

Flux du pipeline cœur :
    panier → commande (fulfillment_mode="pos") → sortie de stock
            → facture → paiement (reçu) → ticket de caisse
"""
from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.invoicing.services.invoice_service import InvoiceService
from app.modules.payments.services.payment_service import PaymentService
from app.modules.sales.models.order import SalesOrder
from app.modules.sales.schemas import PosSaleCreate
from app.modules.sales.services.order_service import OrderService
from app.modules.sales.services.pos_session_service import PosSessionService
from app.shared.enums import PosSessionStatus

logger = logging.getLogger(__name__)

#: Partenaire walk-in utilisé quand la vente comptoir n'a pas de client.
WALK_IN_PARTNER_NAME = "Client de passage"


class PosService:
    """Ventes comptoir."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.orders_ = OrderService(session)

    async def _resolve_partner_id(
        self, data: PosSaleCreate, company_id: int | None
    ) -> int:
        """Client choisi, sinon partenaire walk-in « Client de passage ».

        Le partenaire walk-in est créé à la volée (une seule fois par
        entreprise) pour que la caisse puisse encaisser sans client imposé.
        """
        if data.partner_id:
            return data.partner_id

        from sqlalchemy import select

        from app.modules.crm.models.partner import Partner

        stmt = select(Partner).where(Partner.name == WALK_IN_PARTNER_NAME)
        if company_id:
            stmt = stmt.where(Partner.company_id == company_id)
        partner = (await self.session.execute(stmt)).scalars().first()
        if partner is None:
            if company_id is None:
                raise ValueError(
                    "Impossible de créer le client de passage : entreprise absente"
                )
            partner = Partner(
                name=WALK_IN_PARTNER_NAME,
                code="WALKIN",
                role="client",
                company_id=company_id,
            )
            self.session.add(partner)
            await self.session.flush()
        return partner.id

    async def create_pos_sale(
        self,
        data: PosSaleCreate,
        company_id: int | None = None,
        user_id: int | None = None,
    ) -> dict:
        """Crée la commande comptoir + sortie stock + facture + paiement.

        ``user_id`` identifie le caissier à l'origine de la vente : il est
        journalisé comme auteur de l'ouverture automatique de la session de
        caisse (PRD §4.1.2 / §5.3 — traçabilité).
        """
        # 0) Client : choisi ou walk-in « Client de passage »
        partner_id = await self._resolve_partner_id(data, company_id)

        # 0bis) Session de caisse : utiliser la session active, l'ouvrir
        #     automatiquement si aucune n'existe (PRD §4.1.2).
        pos_session = None
        if company_id is not None:
            session_service = PosSessionService(self.session)
            pos_session = await session_service.get_active_session(company_id)
            if pos_session is None:
                from app.modules.sales.schemas import PosSessionCreate

                pos_session = await session_service.open_session(
                    company_id=company_id,
                    user_id=user_id,
                    data=PosSessionCreate(initial_balance=0),
                )
                logger.info(
                    "Session PoS auto-ouverte %s pour l'entreprise %d",
                    pos_session.reference,
                    company_id,
                )

        try:
            # 1) Commande client (mode pos), sans commit : la vente comptoir
            #    doit être une seule unité de travail.
            order = await self.orders_.create_order(
                data.to_sales_order_create(partner_id), commit=False, origin="pos"
            )

            if pos_session is not None:
                order.pos_session_id = pos_session.id
                await self.session.flush()

            total = float(order.amount_total or 0)
            received = float(data.amount or 0)
            if received > 0 and received + 1e-6 < total:
                raise ValueError(
                    f"Montant reçu insuffisant : reçu {received:.2f} "
                    f"< total {total:.2f}"
                )
            change = max(0.0, received - total) if received > 0 else 0.0

            # 2) Sortie de stock immédiate, dans la même transaction.
            from app.modules.stock.services.stock_service import (
                StockService,
                stock_quantity,
            )

            stock_service = StockService(self.session)
            from app.modules.stock.models.inventory import Warehouse
            from sqlalchemy import select

            warehouse_id = data.warehouse_id
            default_id = warehouse_id
            if not default_id:
                result = await self.session.execute(
                    select(Warehouse)
                    .where(
                        Warehouse.company_id == order.company_id,
                        Warehouse.is_active.is_(True),
                    )
                    .order_by(Warehouse.id)
                    .limit(1)
                )
                wh = result.scalar_one_or_none()
                default_id = wh.id if wh else None

            if default_id:
                from app.modules.catalogue.models.product import Product

                await stock_service.lock_products(
                    [line.product_id for line in order.lines]
                )
                for line in order.lines:
                    if not line.product_id:
                        continue
                    product = await self.session.get(Product, line.product_id)
                    # Un article fabriqué à la demande n'est jamais en stock.
                    if str(getattr(product, "storage_type", "") or "") == "on_demand":
                        continue
                    # Une ligne vendue au mètre sort la longueur totale, pas
                    # le nombre de pièces.
                    quantity = stock_quantity(line)
                    if quantity <= 0:
                        continue
                    # Entrepôt imposé par la caisse, sinon le plus proche de la
                    # succursale qui a l'article.
                    source_id = warehouse_id or await stock_service.pick_warehouse(
                        line.product_id, quantity, order.agency_id
                    )
                    await stock_service.record_movement(
                        movement_type="outbound",
                        warehouse_id=source_id or default_id,
                        product_id=line.product_id,
                        quantity=quantity,
                        reference_document="POS",
                        reference_id=order.id,
                        notes=f"Vente comptoir {order.reference}",
                        commit=False,
                    )

            order.status = "confirmed"
            await self.session.flush()

            # 3) Facture comptabilisée et paiement, sans commit intermédiaire.
            invoice = await InvoiceService(self.session).create_from_order(
                order.id, post=True, commit=False
            )
            payment = None
            if received > 0:
                from app.modules.payments.schemas import PaymentCreate

                payment_data = PaymentCreate(
                    partner_id=partner_id,
                    invoice_id=invoice.id,
                    amount=total,
                    change_amount=change,
                    method=data.method or "cash",
                    direction="in",
                    notes=f"Vente comptoir {order.reference}",
                )
                payment = await PaymentService(self.session).create_payment(
                    payment_data, commit=False, plan_delivery=False
                )

            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        return {
            "order_id": order.id,
            "order_reference": order.reference,
            "invoice_id": invoice.id,
            "invoice_reference": invoice.reference,
            "payment_id": payment.id if payment else None,
            "payment_reference": payment.reference if payment else None,
            "total": total,
            "amount_received": received,
            "change_amount": change,
            "method": data.method or "cash",
        }

    async def list_pos_sales(
        self, skip: int = 0, limit: int = 15, include_archived: bool = False
    ) -> dict:
        """Historique des ventes comptoir — plus récent d'abord, paginé.

        Les ventes archivées sont exclues par défaut : elles ont été
        masquées de l'historique (comptabilité conservée).
        """
        from sqlalchemy import func, select

        from app.modules.crm.models.partner import Partner
        from app.modules.invoicing.models.invoice import Invoice
        from app.modules.payments.models.payment import Payment

        cond = SalesOrder.fulfillment_mode == "pos"
        if not include_archived:
            cond = cond & (SalesOrder.archived == False)  # noqa: E712
        total = (
            await self.session.execute(
                select(func.count()).select_from(SalesOrder).where(cond)
            )
        ).scalar_one()

        res = await self.session.execute(
            select(SalesOrder)
            .where(cond)
            .order_by(SalesOrder.id.desc())
            .offset(skip)
            .limit(limit)
        )
        orders = list(res.scalars().all())

        # Noms des clients
        partner_names: dict[int, str] = {}
        partner_ids = {o.partner_id for o in orders}
        if partner_ids:
            rows = await self.session.execute(
                select(Partner.id, Partner.name).where(Partner.id.in_(partner_ids))
            )
            partner_names = dict(rows.all())

        # Mode de paiement (via facture → paiement)
        methods: dict[int, str] = {}
        order_ids = [o.id for o in orders]
        if order_ids:
            rows = await self.session.execute(
                select(Invoice.order_id, Payment.method)
                .join(Payment, Payment.invoice_id == Invoice.id)
                .where(Invoice.order_id.in_(order_ids))
            )
            methods = {oid: m for oid, m in rows.all() if oid is not None}

        items = [
            {
                "id": o.id,
                "reference": o.reference,
                "created_at": o.created_at,
                "partner_name": partner_names.get(o.partner_id),
                "items_count": len(o.lines),
                "amount_total": float(o.amount_total or 0),
                "currency_code": o.currency_code,
                "status": o.status,
                "payment_method": methods.get(o.id),
            }
            for o in orders
        ]
        return {"items": items, "total": total}

    async def get_pos_sale(self, order_id: int) -> dict:
        """Détail d'une vente comptoir : commande + lignes + facture + paiement.

        Utilisé par la vue détail de l'historique (consultation seule —
        sortir de la vente la clôture de fait, sans aucun effet de bord).
        """
        from sqlalchemy import select

        from app.modules.crm.models.partner import Partner
        from app.modules.invoicing.models.invoice import Invoice
        from app.modules.payments.models.payment import Payment

        order = await self.orders_.get_order(order_id)
        if order is None or order.fulfillment_mode != "pos":
            raise ValueError(f"Vente comptoir {order_id} introuvable")

        partner = (
            await self.session.get(Partner, order.partner_id)
            if order.partner_id
            else None
        )
        invoice = (
            await self.session.execute(
                select(Invoice).where(Invoice.order_id == order.id)
            )
        ).scalar_one_or_none()
        payment = None
        if invoice is not None:
            payment = (
                await self.session.execute(
                    select(Payment).where(Payment.invoice_id == invoice.id)
                )
            ).scalar_one_or_none()

        return {
            "id": order.id,
            "reference": order.reference,
            "created_at": order.created_at,
            "order_date": order.order_date,
            "status": order.status,
            "currency_code": order.currency_code,
            "amount_untaxed": float(order.amount_untaxed or 0),
            "amount_total": float(order.amount_total or 0),
            "archived": bool(order.archived),
            "partner": (
                {"id": partner.id, "name": partner.name} if partner else None
            ),
            "lines": [
                {
                    "product_id": line.product_id,
                    "description": line.description
                    or (line.product.name if line.product else None),
                    "variant_name": line.variant_name,
                    "quantity": float(line.quantity_ordered or 0),
                    "unit": line.unit,
                    "unit_price": float(line.unit_price or 0),
                    "discount_percent": float(line.discount_percent or 0),
                    "subtotal": float(line.subtotal or 0),
                }
                for line in sorted(
                    order.lines, key=lambda ln: (ln.position or 0, ln.id)
                )
            ],
            "invoice": (
                {
                    "id": invoice.id,
                    "reference": invoice.reference,
                    "status": invoice.status,
                }
                if invoice
                else None
            ),
            "payment": (
                {
                    "id": payment.id,
                    "reference": payment.reference,
                    "method": payment.method,
                    "amount": float(payment.amount or 0),
                    "change_amount": float(payment.change_amount or 0),
                }
                if payment
                else None
            ),
        }

    async def archive_pos_sale(self, order_id: int) -> dict:
        """Archive une vente comptoir (masquage d'historique uniquement).

        La facture et le paiement sont conservés : aucun impact comptable.
        """
        order = await self.orders_.get_order(order_id)
        if order is None or order.fulfillment_mode != "pos":
            raise ValueError(f"Vente comptoir {order_id} introuvable")
        if not order.archived:
            order.archived = True
            await self.session.commit()
        return {"id": order.id, "reference": order.reference, "archived": True}