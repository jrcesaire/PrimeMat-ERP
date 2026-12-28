"""
Service Ventes — commandes client.

Modes de fulfillment :
- ``stock``  : réservation depuis le stock interne
- ``direct`` : livraison directe fournisseur → client (sans stock)
- ``hybrid`` : partie stock + partie achat fournisseur
"""
from __future__ import annotations

import logging

from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.services import document_history
from app.core.services.sequence_service import SequenceService
from app.core.tenant import get_current_actor, get_current_agency
from app.shared.events import event_bus
from app.modules.catalogue.models.product import Product
from app.modules.catalogue.models.variant import ProductPropertyValue, ProductVariant
from app.modules.catalogue.services.product_agency_service import assert_available
from app.modules.catalogue.services.product_service import CatalogueService
from app.modules.catalogue.services.variant_pricing import resolve_prices
from app.modules.sales.models.order import OrderLineCut, SalesOrder, SalesOrderLine
from app.modules.sales.schemas import (
    OrderLineCreate,
    SalesOrderCreate,
    SalesOrderUpdate,
)
from app.modules.sales.services.listing import light_lines, search_documents
from app.shared.query import count_query

logger = logging.getLogger(__name__)


class OrderService:
    """Service des commandes clients."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.sequences = SequenceService(session)

    async def _build_line(self, data: OrderLineCreate) -> SalesOrderLine:
        """Construit une ligne de commande — mêmes règles que le devis.

        La variante peut venir d'un identifiant (devis converti, ligne reprise)
        ou des **cases cochées** : la combinaison est alors résolue, voire
        créée, et le prix applique la même règle que le devis (base + écarts,
        prix absolu de variante prioritaire).
        """
        product = (
            await self.session.get(Product, data.product_id)
            if data.product_id is not None
            else None
        )
        if product is not None:
            # T-6.5 : même règle que le devis — le filtre des listes ne suffit
            # pas si l'identifiant est forgé.
            await assert_available(self.session, product, get_current_agency())

        variant: ProductVariant | None = None
        value_ids = list(getattr(data, "variant_value_ids", None) or [])
        if value_ids and product is not None:
            variant = await CatalogueService(self.session).resolve_variant(
                product, value_ids
            )
        elif data.variant_id is not None:
            variant = await self.session.get(ProductVariant, data.variant_id)

        unit_price = float(data.unit_price or 0)
        if not unit_price and product is not None:
            price_values: list[ProductPropertyValue] = []
            if value_ids:
                price_values = list((await self.session.execute(
                    select(ProductPropertyValue).where(
                        ProductPropertyValue.id.in_(value_ids)
                    )
                )).scalars().all())
            resolved = resolve_prices(
                base_unit_price=product.selling_price,
                base_price_per_meter=product.price_per_meter,
                base_purchase_price=product.purchase_price,
                values=price_values,
                override_unit_price=variant.selling_price if variant else None,
                override_price_per_meter=variant.price_per_meter if variant else None,
            )
            unit_price = float(
                (resolved.price_per_meter if data.sell_by_length else resolved.unit_price)
                or 0
            )

        line = SalesOrderLine(
            product_id=data.product_id,
            variant_id=variant.id if variant is not None else data.variant_id,
            variant_name=variant.name_suffix if variant is not None else None,
            section_name=data.section_name or None,
            description=data.description,
            quantity_ordered=data.quantity_ordered,
            unit=data.unit,
            sell_by_length=data.sell_by_length,
            unit_price=unit_price,
            purchase_price=data.purchase_price,
            discount_percent=data.discount_percent,
        )
        if data.sell_by_length and data.cuts:
            total_len = 0.0
            raw = 0.0
            for cut in data.cuts:
                line.cuts.append(
                    OrderLineCut(
                        quantity=cut.quantity,
                        length=cut.length,
                        unit_price=cut.unit_price,
                    )
                )
                total_len += cut.quantity * cut.length
                price = cut.unit_price if cut.unit_price is not None else unit_price
                raw += cut.quantity * cut.length * float(price)
            line.total_length = total_len
            line.subtotal = raw * (1 - data.discount_percent / 100)
        else:
            line.total_length = data.quantity_ordered
            line.subtotal = (
                data.quantity_ordered * unit_price
                * (1 - data.discount_percent / 100)
            )
        return line

    async def create_order(
        self,
        data: SalesOrderCreate,
        *,
        commit: bool = True,
        origin: str | None = None,
    ) -> SalesOrder:
        """Crée une commande. ``origin`` : ``pos`` ou ``import`` (historique)."""
        order = SalesOrder(
            reference=await self.sequences.next_value("order", "COM"),
            partner_id=data.partner_id,
            site_id=data.site_id,
            quote_id=data.quote_id,
            fulfillment_mode=data.fulfillment_mode,
            delivery_date_planned=data.delivery_date_planned,
            currency_code=data.currency_code,
            notes=data.notes,
        )
        for line_data in data.lines:
            order.lines.append(await self._build_line(line_data))
        order.amount_untaxed = sum(float(l.subtotal or 0) for l in order.lines)
        order.tax_amount = float(order.tax_amount or 0)
        order.shipping_amount = float(order.shipping_amount or 0)
        order.amount_total = (
            float(order.amount_untaxed)
            + order.tax_amount
            + order.shipping_amount
        )

        # Le document hérite du tenant de son partenaire
        if order.company_id is None:
            from app.modules.crm.models.partner import Partner

            partner = await self.session.get(Partner, data.partner_id)
            if partner is None:
                raise ValueError(f"Client {data.partner_id} introuvable")
            order.company_id = partner.company_id
        for line in order.lines:
            line.company_id = order.company_id

        order.created_by = get_current_actor()[0]
        self.session.add(order)
        await document_history.record_created(
            self.session, "order", order, origin=origin
        )
        if commit:
            await self.session.commit()
        else:
            await self.session.flush()

        # Recharge avec lignes + coupes (évite les lazy-loads async non awaités)
        result = await self.session.execute(
            select(SalesOrder)
            .options(
                selectinload(SalesOrder.lines).selectinload(SalesOrderLine.cuts)
            )
            .where(SalesOrder.id == order.id)
        )
        order = result.scalar_one()

        await event_bus.emit(
            "sales.order.created",
            {"order_id": order.id, "reference": order.reference},
        )
        return order

    async def get_order(self, order_id: int) -> SalesOrder | None:
        return await self.session.get(SalesOrder, order_id)

    @staticmethod
    def _filtered(
        stmt: Select,
        partner_id: int | None = None,
        include_pos: bool = False,
        q: str | None = None,
        status: str | None = None,
        quote_id: int | None = None,
    ) -> Select:
        if partner_id:
            stmt = stmt.where(SalesOrder.partner_id == partner_id)
        if status:
            stmt = stmt.where(SalesOrder.status == status)
        if quote_id:
            stmt = stmt.where(SalesOrder.quote_id == quote_id)
        if not include_pos:
            stmt = stmt.where(SalesOrder.fulfillment_mode != "pos")
        return search_documents(stmt, SalesOrder, q)

    async def count_orders(self, **filters: Any) -> int:
        """Nombre de commandes correspondant aux filtres de ``list_orders``."""
        stmt = self._filtered(select(SalesOrder.id), **filters)
        return int(await self.session.scalar(count_query(stmt)) or 0)

    async def invoiced_totals(self, order_ids: list[int]) -> dict[int, float]:
        """Montant déjà porté par des factures, brouillons compris.

        Un brouillon en attente doit être vu : en proposer un second pour la
        même commande préparerait une double facturation.
        """
        if not order_ids:
            return {}
        from app.modules.invoicing.models.invoice import Invoice

        rows = await self.session.execute(
            select(Invoice.order_id, func.sum(Invoice.amount_total))
            .where(
                Invoice.order_id.in_(order_ids),
                Invoice.status.not_in(("cancelled", "credit")),
            )
            .group_by(Invoice.order_id)
        )
        return {order_id: float(total or 0) for order_id, total in rows.all()}

    async def list_orders(
        self, skip: int = 0, limit: int = 100, **filters: Any
    ) -> list[SalesOrder]:
        """Liste les commandes, plus récentes d'abord.

        Les ventes comptoir (``fulfillment_mode="pos"``) sont exclues par
        défaut : elles vivent uniquement dans l'historique du Point de Vente
        pour ne pas surcharger la facturation globale.
        """
        stmt = (
            self._filtered(select(SalesOrder), **filters)
            .options(*light_lines(SalesOrder.lines, SalesOrderLine))
            .order_by(SalesOrder.id.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def update_order(self, order_id: int, data: SalesOrderUpdate) -> SalesOrder:
        """Met à jour une commande — autorisé uniquement au statut brouillon.

        Si ``data.lines`` est fourni, toutes les lignes existantes sont
        remplacées (coupes BAC comprises) et les totaux recalculés.
        """
        order = await self.get_order(order_id)
        if order is None:
            raise ValueError(f"Commande {order_id} introuvable")
        if order.status != "draft":
            raise ValueError(
                "Seule une commande au statut « brouillon » peut être modifiée."
            )
        before = await document_history.snapshot(self.session, order)

        if data.partner_id is not None:
            order.partner_id = data.partner_id
        if data.site_id is not None:
            order.site_id = data.site_id
        if data.delivery_date_planned is not None:
            order.delivery_date_planned = data.delivery_date_planned
        if data.currency_code is not None:
            order.currency_code = data.currency_code
        if data.notes is not None:
            order.notes = data.notes

        if data.lines is not None:
            order.lines.clear()  # cascade delete-orphan (coupes incluses)
            await self.session.flush()
            for line_data in data.lines:
                line = await self._build_line(line_data)
                line.company_id = order.company_id
                order.lines.append(line)
            order.amount_untaxed = sum(float(l.subtotal or 0) for l in order.lines)
            order.amount_total = (
                float(order.amount_untaxed)
                + float(order.tax_amount or 0)
                + float(order.shipping_amount or 0)
            )

        await document_history.record_update(self.session, "order", order, before)
        await self.session.commit()

        result = await self.session.execute(
            select(SalesOrder)
            .options(
                selectinload(SalesOrder.lines).selectinload(SalesOrderLine.cuts)
            )
            .where(SalesOrder.id == order.id)
        )
        return result.scalar_one()

    async def delete_order(self, order_id: int) -> None:
        """Supprime une commande — brouillon uniquement (aucune réservation)."""
        order = await self.get_order(order_id)
        if order is None:
            raise ValueError(f"Commande {order_id} introuvable")
        if order.status != "draft":
            raise ValueError(
                "Seule une commande au statut « brouillon » peut être supprimée. "
                "Une commande confirmée a déjà des réservations de stock."
            )

        # Garde-fous FK (cascade de suppression) : ni facture ni BL rattachés.
        from app.modules.invoicing.models.invoice import Invoice
        from app.modules.delivery.models.delivery import DeliveryNote

        inv = await self.session.execute(
            select(Invoice.reference).where(Invoice.order_id == order.id).limit(5)
        )
        refs = list(inv.scalars().all())
        if refs:
            raise ValueError(
                "Impossible : une facture est rattachée à cette commande ("
                + ", ".join(refs)
                + ") — supprimez-la ou annulez-la d'abord."
            )
        dlv = await self.session.execute(
            select(DeliveryNote.reference)
            .where(DeliveryNote.order_id == order.id)
            .limit(5)
        )
        bl_refs = list(dlv.scalars().all())
        if bl_refs:
            raise ValueError(
                "Impossible : un bon de livraison est rattaché à cette "
                "commande (" + ", ".join(bl_refs) + ") — supprimez-le d'abord."
            )

        await self.session.delete(order)  # cascade lines + cuts
        await self.session.commit()

    async def back_to_draft(self, order_id: int) -> SalesOrder:
        """Remet une commande confirmée au statut brouillon.

        - libère les réservations de stock
        - refuse si une facture ou un bon de livraison est déjà lié
        """
        order = await self.get_order(order_id)
        if order is None:
            raise ValueError(f"Commande {order_id} introuvable")
        if order.status != "confirmed":
            raise ValueError(
                "Seule une commande confirmée peut être remise au brouillon."
            )

        await self.assert_no_linked_document(order)

        # Libère les réservations de stock
        from app.modules.stock.services.stock_service import StockService

        await StockService(self.session).release_order(order.id)
        for line in order.lines:
            line.quantity_reserved = 0
            line.quantity_available = 0
            line.quantity_to_purchase = 0

        order.status = "draft"
        await document_history.record(self.session, "order", order, "back_to_draft")
        await self.session.commit()

        await event_bus.emit("sales.order.back_to_draft", {"order_id": order.id})

        result = await self.session.execute(
            select(SalesOrder)
            .options(
                selectinload(SalesOrder.lines).selectinload(SalesOrderLine.cuts)
            )
            .where(SalesOrder.id == order.id)
        )
        return result.scalar_one()

    async def assert_no_linked_document(self, order: SalesOrder) -> None:
        """Refuse la reprise d'une commande déjà facturée ou livrée."""
        from app.modules.invoicing.models.invoice import Invoice
        from app.modules.delivery.models.delivery import DeliveryNote

        inv = await self.session.execute(
            select(Invoice).where(Invoice.order_id == order.id).limit(1)
        )
        if inv.scalar_one_or_none() is not None:
            raise ValueError(
                "Impossible : une facture est liée à cette commande. "
                "Annulez d'abord la facture."
            )
        dlv = await self.session.execute(
            select(DeliveryNote).where(DeliveryNote.order_id == order.id).limit(1)
        )
        if dlv.scalar_one_or_none() is not None:
            raise ValueError(
                "Impossible : un bon de livraison est lié à cette commande. "
                "Annulez d'abord le bon de livraison."
            )

    async def close_order(self, order_id: int) -> SalesOrder:
        """Clôture la vente — dernière étape du parcours de vente.

        Conditions : commande non annulée ni déjà clôturée, au moins une
        facture active **entièrement soldée**, et chaque bon de livraison
        éventuel au statut ``delivered`` ou ``completed`` (la vente peut se
        clôturer dès la livraison physique).  La commande passe à ``delivered``.

        Les commandes antérieures à la confirmation automatique peuvent encore
        être au brouillon : elles restent clôturables. Un reliquat de
        réservation (vente réglée sans bon de livraison) est libéré pour ne pas
        immobiliser du stock sans raison.
        """
        from app.modules.delivery.models.delivery import DeliveryNote
        from app.modules.invoicing.models.invoice import Invoice

        order = await self.get_order(order_id)
        if order is None:
            raise ValueError(f"Commande {order_id} introuvable")
        if order.status == "delivered":
            raise ValueError("Cette vente est déjà clôturée.")
        if order.status == "cancelled":
            raise ValueError("Une commande annulée ne peut pas être clôturée.")

        invoices = list(
            (
                await self.session.execute(
                    select(Invoice).where(Invoice.order_id == order.id)
                )
            ).scalars().all()
        )
        active = [i for i in invoices if i.status not in ("cancelled", "credit")]
        if not active:
            raise ValueError(
                "Aucune facture active : facturez la vente avant de clôturer."
            )
        total = float(order.amount_total or 0)
        paid = sum(float(i.paid_amount or 0) for i in active)
        if paid + 0.005 < total:
            raise ValueError(
                f"Reste à encaisser {total - paid:.2f} — la vente doit être "
                "entièrement réglée avant clôture."
            )

        deliveries = list(
            (
                await self.session.execute(
                    select(DeliveryNote).where(DeliveryNote.order_id == order.id)
                )
            ).scalars().all()
        )
        unfinished = [
            d
            for d in deliveries
            if (d.status or "") not in ("delivered", "completed")
        ]
        if unfinished:
            raise ValueError(
                "Bon(s) de livraison non terminé(s) : "
                + ", ".join(d.reference for d in unfinished)
            )

        from app.modules.stock.services.stock_service import StockService

        await StockService(self.session).release_order(order.id)
        order.status = "delivered"
        await document_history.record(self.session, "order", order, "closed")
        await self.session.commit()
        logger.info("Vente %s clôturée (commande livrée)", order.reference)

        result = await self.session.execute(
            select(SalesOrder)
            .options(selectinload(SalesOrder.lines).selectinload(SalesOrderLine.cuts))
            .where(SalesOrder.id == order.id)
        )
        return result.scalar_one()

    async def _locked_order(self, order_id: int) -> SalesOrder | None:
        """Commande verrouillée et relue en base (lignes et produits compris)."""
        await self.session.flush()
        result = await self.session.execute(
            select(SalesOrder)
            .where(SalesOrder.id == order_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

    async def confirm_order(
        self,
        order_id: int,
        *,
        credit_override: bool = False,
        user_id: int | None = None,
        commit: bool = True,
    ) -> dict:
        """
        Confirme une commande **brouillon** et lance l'analyse de fulfillment.

        - contrôle le plafond de crédit (``credit_override`` : dérogation d'un
          responsable, tracée dans le journal d'audit) ;
        - réserve le stock disponible ;
        - calcule les besoins d'achat pour le solde.

        Le tout dans une seule transaction : un échec ne laisse aucune
        réservation. Émet ``sales.order.confirmed``.
        """
        try:
            order = await self._locked_order(order_id)
            if order is None:
                raise ValueError(f"Commande {order_id} introuvable")
            if order.status != "draft":
                raise ValueError(
                    "Seule une commande au statut « brouillon » peut être "
                    f"confirmée (statut actuel : {order.status})."
                )

            from app.modules.crm.services.credit_service import (
                CreditLimitError,
                CreditService,
            )

            try:
                await CreditService(self.session).assert_order_allowed(order)
            except CreditLimitError as exc:
                if not credit_override:
                    raise
                from app.core.services.audit_service import AuditService

                await AuditService(self.session).log(
                    "order.credit_override",
                    "sales_order",
                    order.id,
                    company_id=order.company_id,
                    user_id=user_id,
                    new_values={"reference": order.reference, "reason": str(exc)},
                )

            analysis = await self.analyze_fulfillment(order_id, commit=False)
            order.status = "confirmed"
            await document_history.record(self.session, "order", order, "confirmed")
            if commit:
                await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        await event_bus.emit(
            "sales.order.confirmed",
            {"order_id": order.id, "analysis": analysis},
        )
        return analysis

    async def analyze_fulfillment(
        self, order_id: int, *, commit: bool = True
    ) -> dict:
        """
        Analyse hybride : répartit stock disponible vs besoin d'achat.

        Pour chaque ligne :
        - quantité commandée par le client
        - quantité disponible en stock
        - quantité réservée
        - quantité à acheter
        Émet ``inventory.stock.reserved`` et/ou ``purchase.need.created``.
        """
        order = await self.get_order(order_id)
        if order is None:
            raise ValueError(f"Commande {order_id} introuvable")

        from app.modules.stock.services.stock_service import (
            StockService,
            stock_quantity,
        )

        stock_service = StockService(self.session)
        # Livraison directe : la marchandise ne passe jamais par notre stock.
        direct = (order.fulfillment_mode or "stock") == "direct"
        await stock_service.lock_products(
            [] if direct else [line.product_id for line in order.lines]
        )
        needs: list[dict] = []
        reservations: list[dict] = []

        for line in order.lines:
            available = 0.0
            # Type de produit : on_demand (production) ne touche jamais au stock
            stype = "stockable"
            if line.product_id and line.product is not None:
                stype = str(getattr(line.product, "storage_type", "") or "stockable")
            on_demand = stype == "on_demand"
            # Au mètre, le stock se compte en longueur et non en pièces.
            required = stock_quantity(line)
            if line.product_id and not on_demand and not direct:
                available = max(
                    await stock_service.get_available_stock(line.product_id), 0.0
                )

            to_purchase = max(required - available, 0.0)

            line.quantity_available = available
            line.quantity_to_purchase = to_purchase

            # Réservation réelle du stock disponible
            if available > 0 and line.product_id:
                reserved = await stock_service.reserve_across_warehouses(
                    line.product_id,
                    min(required, available),
                    order_id=order.id,
                    commit=False,
                )
                line.quantity_reserved = reserved
                if reserved > 0:
                    reservations.append({
                        "product_id": line.product_id,
                        "quantity": reserved,
                    })
            else:
                line.quantity_reserved = 0

            if to_purchase > 0:
                needs.append({
                    "product_id": line.product_id,
                    "description": line.description,
                    "quantity": to_purchase,
                    "unit": line.unit,
                    "sell_by_length": line.sell_by_length,
                })

        await self.session.flush()
        if commit:
            await self.session.commit()

        result = {
            "order_id": order.id,
            "reservations": reservations,
            "purchase_needs": needs,
        }
        if reservations:
            await event_bus.emit("inventory.stock.reserved", {"order_id": order.id})
        if needs:
            await event_bus.emit(
                "purchase.need.created", {"order_id": order.id, "needs": needs}
            )
        return result
