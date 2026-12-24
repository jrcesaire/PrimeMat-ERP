"""Contrôle du plafond de crédit client (P1).

L'encours est composé des commandes non soldées (confirmées à livrées) et des
factures ouvertes qui n'en dépendent pas. Les factures d'une commande ouverte ne
sont pas comptées deux fois : la commande porte l'encours, diminué de ce que ses
factures ont déjà encaissé.
"""
from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenant import get_current_agency
from app.modules.crm.models.partner import Partner
from app.modules.invoicing.models.invoice import Invoice
from app.modules.invoicing.receivables import RECEIVABLE_STATUSES
from app.modules.sales.models.order import SalesOrder

_OPEN_ORDER_STATUSES = ("confirmed", "reserved", "shipped", "delivered")


def _amount(value: float) -> str:
    """Montant lisible : ``1 250 000`` (décimales seulement si utiles)."""
    decimals = 0 if float(value).is_integer() else 2
    return f"{value:,.{decimals}f}".replace(",", " ")


class CreditLimitError(ValueError):
    """Plafond de crédit dépassé — un responsable peut y déroger."""


class CreditService:
    """Vérifie qu'une commande ne dépasse pas le plafond de crédit client."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _cards(self, partner_id: int) -> list[Partner]:
        """Toutes les fiches visibles d'un même client, fiche commune en tête.

        Modifier un client partagé depuis un établissement crée une fiche
        locale. Les pièces plus anciennes restent sur la fiche commune : c'est
        pourtant le même client, avec un seul encours.
        """
        partner = await self.session.get(Partner, partner_id)
        if partner is None:
            return []
        root_id = partner.override_of_id or partner.id
        cards = await self.session.execute(
            select(Partner)
            .where(or_(Partner.id == root_id, Partner.override_of_id == root_id))
            .order_by(Partner.override_of_id.is_not(None), Partner.id)
        )
        return list(cards.scalars()) or [partner]

    async def outstanding(self, partner_id: int, exclude_order_id: int | None = None) -> float:
        """Encours client : commandes ouvertes non réglées + autres factures dues."""
        partner_ids = [card.id for card in await self._cards(partner_id)]
        paid = (
            select(
                Invoice.order_id.label("order_id"),
                func.sum(Invoice.paid_amount).label("paid"),
            )
            .where(
                Invoice.order_id.is_not(None),
                Invoice.status.in_((*RECEIVABLE_STATUSES, "paid")),
            )
            .group_by(Invoice.order_id)
            .subquery()
        )
        order_stmt = (
            select(SalesOrder.amount_total, func.coalesce(paid.c.paid, 0))
            .outerjoin(paid, paid.c.order_id == SalesOrder.id)
            .where(
                SalesOrder.partner_id.in_(partner_ids),
                SalesOrder.status.in_(_OPEN_ORDER_STATUSES),
            )
        )
        if exclude_order_id is not None:
            order_stmt = order_stmt.where(SalesOrder.id != exclude_order_id)
        orders_total = sum(
            max(float(total or 0) - float(settled or 0), 0.0)
            for total, settled in (await self.session.execute(order_stmt)).all()
        )

        open_orders = select(SalesOrder.id).where(
            SalesOrder.partner_id.in_(partner_ids),
            SalesOrder.status.in_(_OPEN_ORDER_STATUSES),
        )
        invoice_stmt = select(
            func.coalesce(func.sum(Invoice.amount_total - Invoice.paid_amount), 0)
        ).where(
            Invoice.partner_id.in_(partner_ids),
            Invoice.status.in_(RECEIVABLE_STATUSES),
            or_(Invoice.order_id.is_(None), Invoice.order_id.notin_(open_orders)),
        )
        if exclude_order_id is not None:
            invoice_stmt = invoice_stmt.where(
                or_(
                    Invoice.order_id.is_(None),
                    Invoice.order_id != exclude_order_id,
                )
            )
        invoice_total = float(await self.session.scalar(invoice_stmt) or 0)
        return round(orders_total + invoice_total, 2)

    async def assert_order_allowed(self, order: SalesOrder) -> None:
        """Refuse la confirmation si le plafond serait dépassé."""
        cards = await self._cards(order.partner_id)
        if not cards:
            return
        # La fiche de l'établissement prime sur la fiche commune.
        agency_id = order.agency_id or get_current_agency()
        partner = next(
            (c for c in cards if agency_id is not None and c.agency_id == agency_id),
            next((c for c in cards if c.id == order.partner_id), cards[0]),
        )
        if partner.credit_limit is None:
            return
        limit = float(partner.credit_limit)
        if limit <= 0:
            return
        exposure = await self.outstanding(order.partner_id, exclude_order_id=order.id)
        requested = float(order.amount_total or 0)
        if exposure + requested > limit + 0.01:
            raise CreditLimitError(
                f"Plafond de crédit dépassé pour « {partner.name} » : "
                f"encours {_amount(exposure)} + commande {_amount(requested)}, "
                f"pour un plafond de {_amount(limit)}."
            )
