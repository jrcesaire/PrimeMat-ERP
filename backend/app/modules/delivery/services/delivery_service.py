"""Service Livraison — bons de livraison depuis les commandes."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.services.sequence_service import SequenceService
from app.modules.delivery.models.delivery import (
    DeliveryLine,
    DeliveryLineCut,
    DeliveryNote,
)
from app.shared.enums import DeliveryStatus

logger = logging.getLogger(__name__)

#: Délai par défaut entre l'encaissement et la livraison prévue (heures).
PLANNING_DELAY_HOURS = 72


def _delivery_address(invoice, partner) -> str | None:  # noqa: ANN001
    """Adresse de livraison : celle figée sur la facture, sinon celle du client."""
    if getattr(invoice, "delivery_address", None):
        return invoice.delivery_address
    for address in getattr(partner, "addresses", None) or []:
        label = ", ".join(
            part
            for part in (getattr(address, "street", None), getattr(address, "city", None))
            if part
        )
        if label:
            return label
    return None


class DeliveryService:
    """Service des bons de livraison."""

    #: Transitions autorisées entre statuts (un bon complété n'est plus modifiable).
    _NEXT_STATUS: dict[str, tuple[str, ...]] = {
        DeliveryStatus.DRAFT.value: (
            DeliveryStatus.PENDING.value,
            DeliveryStatus.IN_PROGRESS.value,
            DeliveryStatus.CANCELLED.value,
        ),
        DeliveryStatus.PENDING.value: (
            DeliveryStatus.IN_PROGRESS.value,
            DeliveryStatus.DELIVERED.value,
            DeliveryStatus.COMPLETED.value,
            DeliveryStatus.CANCELLED.value,
        ),
        DeliveryStatus.IN_PROGRESS.value: (
            DeliveryStatus.DELIVERED.value,
            DeliveryStatus.COMPLETED.value,
            DeliveryStatus.CANCELLED.value,
        ),
        DeliveryStatus.DELIVERED.value: (
            DeliveryStatus.COMPLETED.value,
        ),
        DeliveryStatus.COMPLETED.value: (),
        DeliveryStatus.CANCELLED.value: (),
    }

    def __init__(self, session: AsyncSession):
        self.session = session
        self.sequences = SequenceService(session)

    async def get_delivery(self, delivery_id: int) -> DeliveryNote | None:
        return await self.session.get(DeliveryNote, delivery_id)

    async def list_deliveries(
        self, skip: int = 0, limit: int = 100, order_id: int | None = None
    ) -> list[DeliveryNote]:
        """Bons de livraison (plus récents d'abord), filtrables par commande."""
        stmt = select(DeliveryNote)
        if order_id is not None:
            stmt = stmt.where(DeliveryNote.order_id == order_id)
        result = await self.session.execute(
            stmt.options(
                selectinload(DeliveryNote.lines).selectinload(DeliveryLine.cuts),
            )
            .order_by(DeliveryNote.id.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def list_planned(self, limit: int = 8) -> list[DeliveryNote]:
        """Livraisons **planifiées** encore ouvertes, les plus proches d'abord.

        Un bon livré ou annulé quitte le programme. Les retards restent en tête
        de liste (tri par date attendue), pour ne rien laisser passer.
        """
        stmt = (
            select(DeliveryNote)
            .where(
                DeliveryNote.is_planned.is_(True),
                DeliveryNote.status.in_(
                    (
                        DeliveryStatus.PENDING.value,
                        DeliveryStatus.IN_PROGRESS.value,
                    )
                ),
            )
            .options(
                selectinload(DeliveryNote.lines),
                selectinload(DeliveryNote.partner),
            )
            .order_by(
                # Les bons « à préciser » (date nulle) ferment la marche, mais
                # restent visibles : ils ne doivent jamais passer pour du retard.
                DeliveryNote.expected_date.is_(None),
                DeliveryNote.expected_date.asc(),
                DeliveryNote.id.asc(),
            )
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def plan_from_invoice(
        self, invoice_id: int, paid_at: datetime | None = None
    ) -> DeliveryNote | None:
        """Programme la livraison d'une facture lors de son **premier** encaissement.

        Règle métier :

        - le **premier** encaissement (acompte) ouvre le bon et fixe la date
          attendue à ``paiement + 72 h``, délai lu dans le paramètre
          ``delivery_planning_delay_hours`` (donc surchargeable par
          établissement, cf. D-07) ;
        - les encaissements **suivants** (solde, complément) ne touchent plus à
          la date : le solde est fréquemment réglé **à la livraison**, il ne
          doit donc jamais repousser l'échéance. Le bon est simplement renvoyé
          tel quel, sans doublon ;
        - la date reste **modifiable à tout moment** via
          :meth:`set_expected_date`, y compris pour la basculer en
          **« à préciser »** (``None``) — client pas encore prêt à réceptionner,
          marchandise indisponible, paiement d'avance…

        Un bon livré ou annulé n'est pas réutilisé : une nouvelle
        planification est créée au paiement suivant.
        """
        from app.modules.crm.models.partner import Partner
        from app.modules.invoicing.models.invoice import Invoice

        invoice = (
            await self.session.execute(
                select(Invoice)
                .options(selectinload(Invoice.lines))
                .where(Invoice.id == invoice_id)
            )
        ).scalar_one_or_none()
        if invoice is None:
            return None

        delay_hours = await self._planning_delay_hours()
        paid_at = paid_at or datetime.utcnow()
        expected = (paid_at + timedelta(hours=delay_hours)).date()

        open_statuses = (
            DeliveryStatus.PENDING.value,
            DeliveryStatus.IN_PROGRESS.value,
        )
        existing = (
            await self.session.execute(
                select(DeliveryNote)
                .where(
                    DeliveryNote.source_invoice_id == invoice.id,
                    DeliveryNote.is_planned.is_(True),
                    DeliveryNote.status.in_(open_statuses),
                )
                .order_by(DeliveryNote.id)
            )
        ).scalars().first()
        if existing is not None:
            # Un encaissement ultérieur ne déplace **plus** l'échéance : c'est
            # le premier paiement (acompte) qui a déclenché le processus, et le
            # solde peut très bien être réglé à la livraison. La date ne change
            # que sur décision explicite — `set_expected_date` (PATCH …/schedule).
            logger.info(
                "Livraison %s déjà planifiée pour la facture %s — date conservée "
                "(%s)",
                existing.reference,
                invoice.reference,
                existing.expected_date or "à préciser",
            )
            return existing

        partner = (
            await self.session.execute(
                select(Partner)
                .options(selectinload(Partner.addresses))
                .where(Partner.id == invoice.partner_id)
            )
        ).scalar_one_or_none()
        reference = await self.sequences.next_value(
            "delivery", "BL", company_id=invoice.company_id
        )

        delivery = DeliveryNote(
            reference=reference,
            order_id=invoice.order_id,
            partner_id=invoice.partner_id,
            status=DeliveryStatus.PENDING.value,
            expected_date=expected,
            shipping_address=_delivery_address(invoice, partner),
            notes=(
                f"Livraison prévue après encaissement de la facture "
                f"{invoice.reference}"
            ),
            is_planned=True,
            planned_at=paid_at,
            source_invoice_id=invoice.id,
            source_invoice_reference=invoice.reference,
            company_id=invoice.company_id,
        )
        for iline in invoice.lines:
            delivery.lines.append(
                DeliveryLine(
                    product_id=iline.product_id,
                    variant_id=iline.variant_id,
                    variant_name=iline.variant_name,
                    description=iline.description,
                    quantity=float(iline.quantity or 0),
                    quantity_ordered=float(iline.quantity or 0),
                    unit=iline.unit,
                    sell_by_length=bool(iline.sell_by_length),
                    company_id=invoice.company_id,
                )
            )

        self.session.add(delivery)
        await self.session.commit()
        await self.session.refresh(delivery)
        return delivery

    async def set_expected_date(
        self,
        delivery_id: int,
        expected_date: date | None,
        user_id: int | None = None,
    ) -> DeliveryNote:
        """Fixe — ou efface — la date de livraison prévue d'un bon.

        ``expected_date=None`` bascule le bon en **« à préciser »** : le client a
        payé mais n'est pas encore prêt à réceptionner, ou la marchandise n'est
        pas disponible sur-le-champ. Le bon reste dans le programme du tableau
        de bord, simplement sans échéance — il n'est donc jamais compté en
        retard, et un encaissement ultérieur ne le redate pas.

        Lève ``ValueError`` si le bon est livré, complété ou annulé.
        """
        delivery = await self.session.get(DeliveryNote, delivery_id)
        if delivery is None:
            raise ValueError(f"Bon de livraison {delivery_id} introuvable")
        if delivery.status in (
            DeliveryStatus.DELIVERED.value,
            DeliveryStatus.COMPLETED.value,
            DeliveryStatus.CANCELLED.value,
        ):
            raise ValueError(
                "La date prévue d'un bon livré, complété ou annulé n'est plus "
                f"modifiable (statut actuel : {delivery.status})."
            )

        previous = delivery.expected_date
        if previous == expected_date:
            return delivery
        delivery.expected_date = expected_date
        from app.core.services.audit_service import AuditService

        await AuditService(self.session).log(
            "delivery.schedule",
            "delivery",
            delivery.id,
            company_id=delivery.company_id,
            user_id=user_id,
            old_values={
                "expected_date": previous.isoformat() if previous else None
            },
            new_values={
                "expected_date": (
                    expected_date.isoformat() if expected_date else None
                )
            },
        )
        await self.session.commit()
        await self.session.refresh(delivery)
        logger.info(
            "Date de livraison de %s fixée à %s",
            delivery.reference,
            expected_date or "« à préciser »",
        )
        return delivery

    async def _planning_delay_hours(self) -> int:
        """Délai (heures) entre l'encaissement et la livraison prévue."""
        from app.core.services.setting_service import SettingService

        try:
            value = await SettingService(self.session).get(
                "delivery_planning_delay_hours", PLANNING_DELAY_HOURS
            )
            hours = int(value)
        except (TypeError, ValueError):
            return PLANNING_DELAY_HOURS
        # Bornes de sécurité : 1 h à 30 jours.
        return max(1, min(hours, 24 * 30))

    async def update_status(self, delivery_id: int, status: str) -> DeliveryNote | None:
        """Fait avancer un bon de livraison selon les transitions autorisées.

        ``pending → in_progress → delivered → completed`` (ou ``cancelled``
        avant complétion). La date de livraison est horodatée dès la
        livraison (ou à la complétion si livrée directement).
        La première transition vers ``delivered``/``completed`` **sort le
        stock** des produits de la commande (réservations consommées et
        mouvements ``outbound``), une seule fois par bon.
        Lève ``ValueError`` si la transition demandée est interdite ou si le
        stock est insuffisant.
        """
        delivery = await self.session.get(DeliveryNote, delivery_id)
        if delivery is None:
            return None
        current = delivery.status or DeliveryStatus.PENDING.value
        if status == current:
            # Reprise d'un bon historique livré avant l'ajout de la sortie de
            # stock : la validation idempotente régularise le stock.
            if (
                status
                in (DeliveryStatus.DELIVERED.value, DeliveryStatus.COMPLETED.value)
                and delivery.stock_consumed_at is None
            ):
                await self._consume_stock_if_needed(delivery)
                await self.session.commit()
                await self.session.refresh(delivery)
            return delivery
        allowed = self._NEXT_STATUS.get(current, ())
        if status not in allowed:
            raise ValueError(
                f"Transition « {current} » → « {status} » impossible "
                f"(statut attendu : {', '.join(allowed) or 'aucun'})."
            )
        if status in (DeliveryStatus.DELIVERED.value, DeliveryStatus.COMPLETED.value):
            await self._consume_stock_if_needed(delivery)
        delivery.status = status
        if (
            status
            in (DeliveryStatus.DELIVERED.value, DeliveryStatus.COMPLETED.value)
            and delivery.delivery_date is None
        ):
            delivery.delivery_date = date.today()
        await self.session.commit()
        await self.session.refresh(delivery)
        return delivery

    async def _consume_stock_if_needed(self, delivery: DeliveryNote) -> None:
        """Sort le stock du bon et horodate l'opération (une seule fois)."""
        if delivery.stock_consumed_at is not None:
            return
        from app.modules.stock.services.stock_service import StockService

        try:
            consumed = await StockService(self.session).consume_delivery(delivery)
        except Exception:
            await self.session.rollback()
            raise
        # Un bon sans stock interne (vente directe, produit à la demande) reste
        # remis en brouillon possible : on ne fige l'horodatage que si une
        # sortie réelle a eu lieu.
        if consumed > 0:
            delivery.stock_consumed_at = datetime.utcnow()

    async def return_delivery(
        self,
        delivery_id: int,
        reason: str | None = None,
        user_id: int | None = None,
    ) -> DeliveryNote:
        """Retourne la marchandise d'un BL livré et réintègre le stock.

        Le retour est total, idempotent et tracé (audit + mouvement
        ``delivery_return``). Après retour, la remise en brouillon devient
        possible si aucun paiement ne bloque la suppression.
        """
        delivery = await self.session.get(DeliveryNote, delivery_id)
        if delivery is None:
            raise ValueError(f"Bon de livraison {delivery_id} introuvable")
        if delivery.status not in (
            DeliveryStatus.DELIVERED.value,
            DeliveryStatus.COMPLETED.value,
        ):
            raise ValueError(
                "Seul un bon livré ou complété peut faire l'objet d'un retour "
                f"(statut actuel : {delivery.status})."
            )

        from app.modules.stock.services.stock_service import StockService

        try:
            await StockService(self.session).return_delivery(delivery, reason)
        except Exception:
            await self.session.rollback()
            raise
        delivery.stock_returned_at = datetime.utcnow()

        from app.core.services.audit_service import AuditService

        await AuditService(self.session).log(
            "delivery.returned",
            "delivery",
            delivery.id,
            company_id=delivery.company_id,
            user_id=user_id,
            new_values={
                "reference": delivery.reference,
                "reason": (reason or "").strip() or None,
                "stock_returned_at": delivery.stock_returned_at.isoformat(),
            },
        )
        await self.session.commit()
        await self.session.refresh(delivery)
        logger.info("Stock du bon de livraison %s retourné", delivery.reference)
        return delivery

    async def create_from_order(
        self, order_id: int, expected_date=None, notes: str | None = None
    ) -> DeliveryNote:
        """Crée un bon de livraison depuis une commande (coupes préservées)."""
        from app.modules.sales.models.order import SalesOrder, SalesOrderLine

        result = await self.session.execute(
            select(SalesOrder)
            .options(
                selectinload(SalesOrder.lines).selectinload(SalesOrderLine.cuts),
            )
            .where(SalesOrder.id == order_id)
        )
        order = result.scalar_one_or_none()
        if order is None:
            raise ValueError(f"Commande {order_id} introuvable")

        reference = await self.sequences.next_value(
            "delivery", "BL", company_id=order.company_id
        )

        delivery = DeliveryNote(
            reference=reference,
            order_id=order.id,
            partner_id=order.partner_id,
            status=DeliveryStatus.PENDING.value,
            expected_date=expected_date or order.delivery_date_planned,
            notes=notes,
            company_id=order.company_id,
        )

        for oline in order.lines:
            line = DeliveryLine(
                product_id=oline.product_id,
                variant_id=oline.variant_id,
                variant_name=oline.variant_name,
                description=oline.description,
                quantity=float(oline.quantity_ordered or 0),
                quantity_ordered=float(oline.quantity_ordered or 0),
                unit=oline.unit,
                sell_by_length=oline.sell_by_length,
                total_length=float(oline.total_length or 0),
                company_id=order.company_id,
            )
            if oline.cuts:
                for cut in oline.cuts:
                    line.cuts.append(
                        DeliveryLineCut(
                            quantity=float(cut.quantity),
                            length=float(cut.length),
                        )
                    )
            delivery.lines.append(line)

        self.session.add(delivery)
        await self.session.commit()

        # Recharge avec les relations (lazy-load interdit hors session sync)
        result = await self.session.execute(
            select(DeliveryNote)
            .options(
                selectinload(DeliveryNote.lines).selectinload(DeliveryLine.cuts),
            )
            .where(DeliveryNote.id == delivery.id)
        )
        loaded = result.scalar_one()
        return loaded

    # ------------------------------------------------------------------ #
    # Reprise du document — retour en brouillon / suppression (cascade)
    # ------------------------------------------------------------------ #
    async def back_to_draft(
        self, delivery_id: int, user_id: int | None = None
    ) -> DeliveryNote:
        """Remet un bon de livraison au brouillon (tout statut → draft).

        Étape préalable à la suppression (les BL naissent en ``pending``).
        Refusé si le stock est déjà sorti : la remise en brouillon ne doit
        jamais laisser une sortie de stock orpheline. Utilisez un retour /
        une réception pour réintégrer la marchandise.
        """
        delivery = await self.session.get(DeliveryNote, delivery_id)
        if delivery is None:
            raise ValueError(f"Bon de livraison {delivery_id} introuvable")
        if (
            delivery.stock_consumed_at is not None
            and delivery.stock_returned_at is None
        ):
            raise ValueError(
                "Impossible : le stock de ce bon de livraison est déjà sorti. "
                "Enregistrez un retour de marchandise pour l'annuler."
            )
        if delivery.status == DeliveryStatus.DRAFT.value:
            raise ValueError("Ce bon de livraison est déjà en brouillon.")

        old_status = delivery.status
        delivery.status = DeliveryStatus.DRAFT.value
        delivery.delivery_date = None
        # Un bon retourné peut être réutilisé : la prochaine livraison doit
        # pouvoir ressortir le stock. Les mouvements `delivery_return` restent
        # la trace de l'aller-retour.
        if delivery.stock_returned_at is not None:
            delivery.stock_consumed_at = None
            delivery.stock_returned_at = None

        from app.core.services.audit_service import AuditService

        await AuditService(self.session).log(
            "delivery.back_to_draft",
            "delivery",
            delivery.id,
            company_id=delivery.company_id,
            user_id=user_id,
            old_values={"status": old_status},
            new_values={"status": DeliveryStatus.DRAFT.value},
        )
        await self.session.commit()
        await self.session.refresh(delivery)
        logger.info("Bon de livraison %s remis en brouillon", delivery.reference)
        return delivery

    async def delete_delivery(
        self, delivery_id: int, user_id: int | None = None
    ) -> None:
        """Supprime un bon de livraison — brouillon uniquement (cascade).

        Garde-fous : statut ``draft`` (donc remise au brouillon préalable)
        et aucun paiement restant sur la facture de sa commande.
        """
        result = await self.session.execute(
            select(DeliveryNote)
            .where(DeliveryNote.id == delivery_id)
            .with_for_update()
        )
        delivery = result.scalar_one_or_none()
        if delivery is None:
            raise ValueError(f"Bon de livraison {delivery_id} introuvable")
        if delivery.status != DeliveryStatus.DRAFT.value:
            raise ValueError(
                "Seul un bon de livraison au statut « brouillon » peut être "
                "supprimé — remettez-le d'abord au brouillon "
                f"(statut actuel : {delivery.status})."
            )
        if (
            delivery.stock_consumed_at is not None
            and delivery.stock_returned_at is None
        ):
            raise ValueError(
                "Impossible : le stock de ce bon de livraison est déjà sorti. "
                "Enregistrez un retour de marchandise avant suppression."
            )

        # Cascade : les paiements de la facture de cette commande doivent
        # avoir été supprimés avant le BL.
        if delivery.order_id:
            from app.modules.invoicing.models.invoice import Invoice
            from app.modules.payments.models.payment import Payment

            rows = (await self.session.execute(
                select(Payment.reference)
                .join(Invoice, Payment.invoice_id == Invoice.id)
                .where(Invoice.order_id == delivery.order_id)
                .limit(5)
            )).scalars().all()
            if rows:
                raise ValueError(
                    "Impossible : des paiements sont encore rattachés à la "
                    "facture de cette vente ("
                    + ", ".join(rows)
                    + ") — supprimez-les d'abord."
                )

        from app.core.services.audit_service import AuditService

        await AuditService(self.session).log(
            "delivery.deleted",
            "delivery",
            delivery.id,
            company_id=delivery.company_id,
            user_id=user_id,
            old_values={
                "reference": delivery.reference,
                "status": delivery.status,
                "order_id": delivery.order_id,
                "partner_id": delivery.partner_id,
            },
        )
        await self.session.delete(delivery)  # cascade lines + cuts
        await self.session.commit()
        logger.info("Bon de livraison %s supprimé", delivery.reference)