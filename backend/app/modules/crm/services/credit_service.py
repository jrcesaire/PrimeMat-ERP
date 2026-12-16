"""Contrôle du plafond de crédit client (P1).

L'encours est composé des commandes non soldées (confirmées à livrées) et des
factures hors commande. Les factures rattachées à une commande ne sont pas
comptées deux fois : la commande porte déjà l'encours.
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.crm.models.partner import Partner
from app.modules.invoicing.models.invoice import Invoice
from app.modules.sales.models.order import SalesOrder

_OPEN_ORDER_STATUSES = ("confirmed", "reserved", "shipped", "delivered")
_OPEN_INVOICE_STATUSES = ("posted", "partially_paid", "credit")


class CreditService:
    """Vérifie qu'une commande ne dépasse pas le plafond de crédit client."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def outstanding(self, partner_id: int, exclude_order_id: int | None = None) -> float:
        """Encours client : commandes ouvertes + factures sans commande."""
        order_stmt = select(
            func.coalesce(
                func.sum(SalesOrder.amount_total - SalesOrder.paid_amount), 0
            )
        ).where(
            SalesOrder.partner_id == partner_id,
            SalesOrder.status.in_(_OPEN_ORDER_STATUSES),
        )
        if exclude_order_id is not None:
            order_stmt = order_stmt.where(SalesOrder.id != exclude_order_id)
        orders_total = float(await self.session.scalar(order_stmt) or 0)

        invoice_total = float(
            await self.session.scalar(
                select(
                    func.coalesce(
                        func.sum(Invoice.amount_total - Invoice.paid_amount), 0
                    )
                ).where(
                    Invoice.partner_id == partner_id,
                    Invoice.status.in_(_OPEN_INVOICE_STATUSES),
                    Invoice.order_id.is_(None),
                )
            )
            or 0
        )
        return round(orders_total + invoice_total, 2)

    async def assert_order_allowed(self, order: SalesOrder) -> None:
        """Refuse la confirmation si le plafond serait dépassé."""
        partner = await self.session.get(Partner, order.partner_id)
        if partner is None or partner.credit_limit is None:
            return
        limit = float(partner.credit_limit)
        if limit <= 0:
            return
        exposure = await self.outstanding(order.partner_id, exclude_order_id=order.id)
        requested = float(order.amount_total or 0)
        if exposure + requested > limit + 0.01:
            raise ValueError(
                f"Plafond de crédit dépassé pour « {partner.name} » : "
                f"encours {exposure:.2f} + commande {requested:.2f} > "
                f"plafond {limit:.2f}."
            )
