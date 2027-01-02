"""Crédit client : ce qui reste dû quand la marchandise part.

Règle de l'entreprise : une vente est soldée au plus tard à la livraison. Par
exception, un responsable peut laisser partir la marchandise tant que le client
ne doit pas plus que le plafond (paramètre ``delivery_credit_ceiling``), toutes
succursales confondues.

Une commande confirmée mais pas encore livrée n'est pas un crédit : rien n'est
sorti. C'est pourquoi la confirmation n'est pas contrôlée.
"""
from __future__ import annotations

from dataclasses import dataclass

from typing import Any

from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.core.models.relay import RelayBalance
from app.core.relay import state as relay_state
from app.core.tenant import INCLUDE_ALL_AGENCIES
from app.modules.crm.models.partner import Partner
from app.modules.delivery.models.delivery import DeliveryNote
from app.modules.invoicing.models.invoice import Invoice
from app.modules.invoicing.receivables import AMOUNT_EPSILON, RECEIVABLE_STATUSES
from app.modules.sales.models.order import SalesOrder
from app.shared.enums import DeliveryStatus

CEILING_KEY = "delivery_credit_ceiling"

_BILLED = (*RECEIVABLE_STATUSES, "paid")
_GONE = (DeliveryStatus.DELIVERED.value, DeliveryStatus.COMPLETED.value)
_CLOSED_ORDERS = ("draft", "proforma", "cancelled", "returned")
#: Le client est le même dans toutes les succursales : aucun filtre de site.
_EVERYWHERE = {INCLUDE_ALL_AGENCIES: True}


def _amount(value: float) -> str:
    """Montant lisible : ``1 250 000`` (décimales seulement si utiles)."""
    value = round(float(value), 2)
    decimals = 0 if value.is_integer() else 2
    return f"{value:,.{decimals}f}".replace(",", " ")


class CreditLimitError(ValueError):
    """Livraison non soldée. ``can_override`` : un responsable peut l'autoriser."""

    def __init__(self, message: str, *, can_override: bool) -> None:
        super().__init__(message)
        self.can_override = can_override


@dataclass(frozen=True)
class DeliveryCredit:
    """Situation du client au moment de livrer."""

    partner_name: str
    #: Reste à payer sur la vente livrée.
    due: float
    #: Déjà livré et non payé sur ses autres ventes.
    other_due: float
    ceiling: float

    @property
    def settled(self) -> bool:
        return self.due <= AMOUNT_EPSILON

    @property
    def can_override(self) -> bool:
        return self.due + self.other_due <= self.ceiling + AMOUNT_EPSILON

    @property
    def message(self) -> str:
        text = f"Il reste {_amount(self.due)} FCFA à payer sur cette vente."
        if self.other_due > AMOUNT_EPSILON:
            text += (
                f" « {self.partner_name} » doit déjà {_amount(self.other_due)} FCFA "
                "sur des marchandises livrées."
            )
        if self.can_override:
            return f"{text} L'accord d'un responsable est nécessaire pour livrer."
        if self.ceiling <= 0:
            return f"{text} La vente doit être soldée avant la livraison."
        return (
            f"{text} Le total dépasse le plafond de {_amount(self.ceiling)} FCFA par "
            "client : encaissez la différence avant de livrer."
        )


def _delivered() -> Any:
    """Commande dont la marchandise est partie (ou vendue au comptoir)."""
    gone = exists().where(
        DeliveryNote.order_id == SalesOrder.id,
        DeliveryNote.status.in_(_GONE),
        DeliveryNote.stock_returned_at.is_(None),
    )
    return or_(gone, SalesOrder.fulfillment_mode == "pos")


def _awaiting_delivery() -> Any:
    """Facture sans commande dont la livraison reste à faire."""
    return exists().where(
        DeliveryNote.source_invoice_id == Invoice.id,
        DeliveryNote.status.not_in((*_GONE, DeliveryStatus.CANCELLED.value)),
    )


async def unpaid_everywhere(
    conn: AsyncConnection, company_id: int
) -> list[tuple[str, int, int, float]]:
    """Chaque vente livrée et non payée : ``(type, identifiant, client, reste dû)``.

    Le client est désigné par sa fiche commune. Sert au poste relais, qui ne
    connaît pas les ventes des autres succursales.
    """
    root = func.coalesce(Partner.override_of_id, Partner.id)
    invoiced = func.coalesce(func.sum(Invoice.amount_total), 0)
    paid = func.coalesce(func.sum(Invoice.paid_amount), 0)
    orders = await conn.execute(
        select(SalesOrder.id, root, SalesOrder.amount_total, invoiced, paid)
        .join(Partner, Partner.id == SalesOrder.partner_id)
        .outerjoin(
            Invoice, (Invoice.order_id == SalesOrder.id) & Invoice.status.in_(_BILLED)
        )
        .where(
            SalesOrder.company_id == company_id,
            SalesOrder.status.not_in(_CLOSED_ORDERS), _delivered(),
        )
        .group_by(SalesOrder.id, root, SalesOrder.amount_total)
        .having(or_(SalesOrder.amount_total - paid > AMOUNT_EPSILON,
                    invoiced - paid > AMOUNT_EPSILON))
    )
    found = [
        ("order", row_id, partner, max(float(total or 0), float(billed)) - float(settled))
        for row_id, partner, total, billed, settled in orders
    ]
    invoices = await conn.execute(
        select(Invoice.id, root, Invoice.amount_total - Invoice.paid_amount)
        .join(Partner, Partner.id == Invoice.partner_id)
        .where(
            Invoice.company_id == company_id, Invoice.order_id.is_(None),
            Invoice.status.in_(RECEIVABLE_STATUSES), ~_awaiting_delivery(),
        )
    )
    return found + [("invoice", row_id, partner, float(due)) for row_id, partner, due in invoices]


class CreditService:
    """Reste dû d'un client et contrôle avant livraison."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _cards(self, partner_id: int) -> list[Partner]:
        """Toutes les fiches d'un même client, fiche commune en tête.

        Modifier un client partagé depuis un établissement crée une fiche
        locale. C'est pourtant le même client, avec un seul compte.
        """
        root_id = await self.session.scalar(
            select(func.coalesce(Partner.override_of_id, Partner.id))
            .where(Partner.id == partner_id)
            .execution_options(**_EVERYWHERE)
        )
        if root_id is None:
            return []
        cards = await self.session.execute(
            select(Partner)
            .where(or_(Partner.id == root_id, Partner.override_of_id == root_id))
            .order_by(Partner.override_of_id.is_not(None), Partner.id)
            .execution_options(**_EVERYWHERE)
        )
        return list(cards.scalars())

    async def order_dues(self, orders: dict[int, float]) -> float:
        """Reste à payer sur des commandes (``identifiant: total``).

        Par commande : le reste dû de ses factures, plus la part du total qui
        n'est pas encore facturée.
        """
        if not orders:
            return 0.0
        rows = await self.session.execute(
            select(
                Invoice.order_id,
                func.sum(Invoice.amount_total),
                func.sum(Invoice.paid_amount),
            )
            .where(Invoice.order_id.in_(orders), Invoice.status.in_(_BILLED))
            .group_by(Invoice.order_id)
            .execution_options(**_EVERYWHERE)
        )
        billed = {order_id: (float(t or 0), float(p or 0)) for order_id, t, p in rows}
        due = 0.0
        for order_id, total in orders.items():
            invoiced, paid = billed.get(order_id, (0.0, 0.0))
            due += max(max(float(total or 0), invoiced) - paid, 0.0)
        return round(due, 2)

    async def delivered_unpaid(
        self,
        partner_id: int,
        *,
        exclude_order_id: int | None = None,
        exclude_invoice_id: int | None = None,
    ) -> float:
        """Marchandise déjà partie et non payée, toutes succursales confondues."""
        partner_ids = [card.id for card in await self._cards(partner_id)]
        orders = select(SalesOrder.id, SalesOrder.amount_total).where(
            SalesOrder.partner_id.in_(partner_ids),
            SalesOrder.status.not_in(_CLOSED_ORDERS),
            _delivered(),
        )
        if exclude_order_id is not None:
            orders = orders.where(SalesOrder.id != exclude_order_id)
        rows = (
            await self.session.execute(orders.execution_options(**_EVERYWHERE))
        ).tuples()
        total = await self.order_dues(dict(rows.all()))

        # Facture sans commande : due dès son émission, sauf si sa livraison
        # est encore à faire.
        invoices = select(
            func.coalesce(func.sum(Invoice.amount_total - Invoice.paid_amount), 0)
        ).where(
            Invoice.partner_id.in_(partner_ids),
            Invoice.status.in_(RECEIVABLE_STATUSES),
            Invoice.order_id.is_(None),
            ~_awaiting_delivery(),
        )
        if exclude_invoice_id is not None:
            invoices = invoices.where(Invoice.id != exclude_invoice_id)
        total += float(
            await self.session.scalar(invoices.execution_options(**_EVERYWHERE)) or 0
        )
        if relay_state.active():
            # Sur un poste relais : ce que le client doit ailleurs, d'après le
            # dernier échange avec le serveur.
            total += float(await self.session.scalar(
                select(func.coalesce(func.sum(RelayBalance.amount), 0))
                .where(RelayBalance.partner_id.in_(partner_ids))
            ) or 0)
        return round(total, 2)

    async def _ceiling(self, cards: list[Partner]) -> float:
        """Plafond général, abaissé par celui de la fiche client s'il existe."""
        from app.core.services.setting_service import SettingService

        value = await SettingService(self.session).get(CEILING_KEY)
        try:
            ceiling = max(float(value or 0), 0.0)
        except (TypeError, ValueError):
            ceiling = 0.0
        own = [float(card.credit_limit) for card in cards if (card.credit_limit or 0) > 0]
        return min([ceiling, *own])

    async def delivery_credit(self, delivery: DeliveryNote) -> DeliveryCredit:
        """Ce que le client doit si ce bon est livré maintenant."""
        cards = await self._cards(delivery.partner_id)
        invoice_id = None
        if delivery.order_id is not None:
            total = await self.session.scalar(
                select(SalesOrder.amount_total)
                .where(SalesOrder.id == delivery.order_id)
                .execution_options(**_EVERYWHERE)
            )
            due = await self.order_dues({delivery.order_id: float(total or 0)})
        else:
            invoice_id = delivery.source_invoice_id
            due = float(
                await self.session.scalar(
                    select(Invoice.amount_total - Invoice.paid_amount)
                    .where(
                        Invoice.id == invoice_id,
                        Invoice.status.in_(RECEIVABLE_STATUSES),
                    )
                    .execution_options(**_EVERYWHERE)
                )
                or 0
            )
        return DeliveryCredit(
            partner_name=cards[0].name if cards else "Ce client",
            due=max(round(due, 2), 0.0),
            other_due=await self.delivered_unpaid(
                delivery.partner_id,
                exclude_order_id=delivery.order_id,
                exclude_invoice_id=invoice_id,
            ),
            ceiling=await self._ceiling(cards),
        )

    async def assert_deliverable(
        self, delivery: DeliveryNote, *, override: bool = False
    ) -> DeliveryCredit | None:
        """Refuse de livrer une vente non soldée.

        Renvoie la situation si la livraison ne passe que grâce à l'accord d'un
        responsable (``override``), ``None`` si tout est payé.
        """
        credit = await self.delivery_credit(delivery)
        if credit.settled:
            return None
        if not (override and credit.can_override):
            raise CreditLimitError(credit.message, can_override=credit.can_override)
        return credit
