"""Service Livraison — bons de livraison depuis les commandes."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.services import document_history
from app.core.services.sequence_service import SequenceService
from app.core.tenant import get_current_actor
from app.modules.delivery.models.delivery import (
    DeliveryLine,
    DeliveryLineCut,
    DeliveryNote,
    DeliveryReturn,
    DeliveryReturnLine,
)
from app.modules.invoicing.services.invoice_service import FOOTER_POSITION
from app.shared.enums import DeliveryStatus, SalesOrderStatus
from app.shared.query import count_query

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
        return await self._load_delivery(delivery_id)

    async def _load_delivery(self, delivery_id: int) -> DeliveryNote | None:
        result = await self.session.execute(
            select(DeliveryNote)
            .options(
                selectinload(DeliveryNote.lines).selectinload(DeliveryLine.cuts),
                selectinload(DeliveryNote.returns).selectinload(
                    DeliveryReturn.lines
                ),
                selectinload(DeliveryNote.returns).selectinload(
                    DeliveryReturn.credit_note
                ),
            )
            .where(DeliveryNote.id == delivery_id)
            .execution_options(populate_existing=True)
        )
        return result.scalar_one_or_none()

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
                # La fiche complète de chaque article n'est pas affichée en liste.
                selectinload(DeliveryNote.lines).lazyload(DeliveryLine.product),
                selectinload(DeliveryNote.lines).lazyload(DeliveryLine.variant),
                selectinload(DeliveryNote.returns).selectinload(
                    DeliveryReturn.lines
                ),
                selectinload(DeliveryNote.returns).selectinload(
                    DeliveryReturn.credit_note
                ),
            )
            .order_by(DeliveryNote.id.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count_deliveries(self, order_id: int | None = None) -> int:
        """Nombre de bons correspondant au filtre de ``list_deliveries``."""
        stmt = select(DeliveryNote.id)
        if order_id is not None:
            stmt = stmt.where(DeliveryNote.order_id == order_id)
        return int(await self.session.scalar(count_query(stmt)) or 0)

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
        from app.modules.invoicing.models.invoice import Invoice, InvoiceLine

        invoice = (
            await self.session.execute(
                select(Invoice)
                .options(
                    selectinload(Invoice.lines).selectinload(InvoiceLine.cuts)
                )
                .where(Invoice.id == invoice_id)
            )
        ).scalar_one_or_none()
        if invoice is None:
            return None

        # Une vente comptoir a déjà remis la marchandise : la régler plus tard
        # ne doit pas programmer une seconde sortie de stock.
        order = None
        if invoice.order_id is not None:
            from app.modules.sales.models.order import SalesOrder, SalesOrderLine

            order = (
                await self.session.execute(
                    select(SalesOrder)
                    .options(
                        selectinload(SalesOrder.lines).selectinload(
                            SalesOrderLine.cuts
                        )
                    )
                    .where(SalesOrder.id == invoice.order_id)
                )
            ).scalar_one_or_none()
            if order is not None and order.fulfillment_mode == "pos":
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

        if invoice.order_id is not None:
            existing_order = (
                await self.session.execute(
                    select(DeliveryNote)
                    .where(
                        DeliveryNote.order_id == invoice.order_id,
                        DeliveryNote.status != DeliveryStatus.CANCELLED.value,
                    )
                    .order_by(DeliveryNote.id)
                )
            ).scalars().first()
            if existing_order is not None:
                logger.info(
                    "Livraison %s déjà rattachée à la commande %s de la facture %s "
                    "— aucun doublon créé.",
                    existing_order.reference,
                    invoice.order_id,
                    invoice.reference,
                )
                return existing_order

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
        # On livre ce qui a été **commandé** : une facture d'acompte ou de solde
        # ne porte qu'un forfait, sans produit ni quantité. Sans commande, la
        # facture reste la seule source ; ses forfaits de pied sont ignorés.
        if order is not None and order.lines:
            for oline in order.lines:
                delivery.lines.append(self._line_from_order(oline))
            source_lines = []
        else:
            source_lines = [
                line
                for line in invoice.lines
                if (line.position or 0) < FOOTER_POSITION
            ]
        for iline in source_lines:
            line = DeliveryLine(
                product_id=iline.product_id,
                variant_id=iline.variant_id,
                variant_name=iline.variant_name,
                description=iline.description,
                quantity=float(iline.quantity or 0),
                quantity_ordered=float(iline.quantity or 0),
                unit=iline.unit,
                sell_by_length=bool(iline.sell_by_length),
                total_length=float(iline.total_length or 0),
                company_id=invoice.company_id,
            )
            for cut in iline.cuts or []:
                line.cuts.append(
                    DeliveryLineCut(
                        quantity=float(cut.quantity),
                        length=float(cut.length),
                    )
                )
            delivery.lines.append(line)

        await self._record_creation(
            delivery, order, origin="planned", invoice=invoice.reference
        )
        await self.session.commit()
        loaded = await self._load_delivery(delivery.id)
        return loaded or delivery

    async def _record_creation(self, delivery: DeliveryNote, order, **data) -> None:  # noqa: ANN001, ANN003
        """Ajoute le bon et ouvre son historique, dans la même transaction."""
        delivery.created_by = get_current_actor()[0]
        self.session.add(delivery)
        await self.session.flush()
        expected = delivery.expected_date
        await document_history.record(
            self.session, "delivery", delivery, "created",
            order=order.reference if order is not None else None,
            expected_date=expected.isoformat() if expected else None,
            **data,
        )
        await document_history.record_on_order(
            self.session, delivery.order_id, "delivery_created",
            delivery=delivery.reference,
        )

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
        loaded = await self._load_delivery(delivery_id)
        logger.info(
            "Date de livraison de %s fixée à %s",
            delivery.reference,
            expected_date or "« à préciser »",
        )
        return loaded or delivery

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

    async def update_status(
        self,
        delivery_id: int,
        status: str,
        *,
        credit_override: bool = False,
    ) -> DeliveryNote | None:
        """Fait avancer un bon de livraison selon les transitions autorisées.

        ``pending → in_progress → delivered → completed`` (ou ``cancelled``
        avant complétion). La date de livraison est horodatée dès la
        livraison (ou à la complétion si livrée directement).
        La première transition vers ``delivered``/``completed`` **sort le
        stock** des produits de la commande (réservations consommées et
        mouvements ``outbound``), une seule fois par bon. Elle exige que la
        vente soit soldée ; ``credit_override`` porte l'accord d'un responsable,
        dans la limite du plafond par client.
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
                if delivery.stock_consumed_at is not None:
                    await document_history.record(
                        self.session, "delivery", delivery, "stock_out"
                    )
                await self.session.commit()
                loaded = await self._load_delivery(delivery_id)
                return loaded or delivery
            loaded = await self._load_delivery(delivery_id)
            return loaded or delivery
        allowed = self._NEXT_STATUS.get(current, ())
        if status not in allowed:
            raise ValueError(
                f"Transition « {current} » → « {status} » impossible "
                f"(statut attendu : {', '.join(allowed) or 'aucun'})."
            )
        already_out = delivery.stock_consumed_at is not None
        done = (DeliveryStatus.DELIVERED.value, DeliveryStatus.COMPLETED.value)
        if status in done and current not in done:
            await self._check_payment(delivery, credit_override)
        if status in (DeliveryStatus.DELIVERED.value, DeliveryStatus.COMPLETED.value):
            await self._consume_stock_if_needed(delivery)
            await self._sync_delivered_quantities(delivery)
        delivery.status = status
        if (
            status
            in (DeliveryStatus.DELIVERED.value, DeliveryStatus.COMPLETED.value)
            and delivery.delivery_date is None
        ):
            delivery.delivery_date = date.today()
        await document_history.record(
            self.session, "delivery", delivery,
            "confirmed" if status == DeliveryStatus.PENDING.value else status,
            stock_out=not already_out and delivery.stock_consumed_at is not None,
        )
        # Un bon peut être terminé sans être passé par « livré ».
        if status == DeliveryStatus.CANCELLED.value:
            order_event = "delivery_cancelled"
        elif status in done and current not in done:
            order_event = "delivery_delivered"
        else:
            order_event = None
        if order_event:
            await document_history.record_on_order(
                self.session, delivery.order_id, order_event,
                delivery=delivery.reference,
            )
        await self.session.commit()
        loaded = await self._load_delivery(delivery_id)
        return loaded or delivery

    async def _check_payment(self, delivery: DeliveryNote, override: bool) -> None:
        """Solde exigé à la livraison ; un accord donné laisse une trace."""
        from app.modules.crm.services.credit_service import CreditService

        credit = await CreditService(self.session).assert_deliverable(
            delivery, override=override
        )
        if credit is None:
            return
        await document_history.record(
            self.session, "delivery", delivery, "unpaid_allowed", remaining=credit.due
        )
        await document_history.record_on_order(
            self.session, delivery.order_id, "unpaid_allowed",
            delivery=delivery.reference, remaining=credit.due,
        )

    async def _sync_delivered_quantities(self, delivery: DeliveryNote) -> None:
        """Met à jour ``quantity_delivered`` des lignes de commande.

        Appelé une seule fois, à la première validation du BL. La quantité
        livrée est plafonnée à la quantité commandée pour éviter les doubles
        comptages en cas de reprise historique.
        """
        if delivery.delivery_date is not None or delivery.order_id is None:
            return
        from app.modules.sales.models.order import SalesOrderLine

        for line in delivery.lines:
            if not line.order_line_id:
                continue
            order_line = await self.session.get(SalesOrderLine, line.order_line_id)
            if order_line is None or order_line.order_id != delivery.order_id:
                continue
            delivered = float(order_line.quantity_delivered or 0) + float(
                line.quantity or 0
            )
            ordered = float(order_line.quantity_ordered or 0)
            order_line.quantity_delivered = min(delivered, ordered)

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
        *,
        line_quantities: dict[int, float] | None = None,
        invoice_id: int | None = None,
    ) -> DeliveryNote:
        """Retourne tout ou partie d'un BL livré.

        - ``line_quantities`` absent : retour de tout le reliquat ;
        - ``line_quantities`` fourni : retour partiel ligne à ligne ;
        - le stock est réintégré dans les entrepôts d'origine ;
        - si une facture est rattachable, un **avoir client** est créé,
          comptabilisé (D 709 + TVA / C 411) puis imputé si le solde le permet.
        """
        delivery = await self._load_delivery(delivery_id)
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

        requested = self._select_return_lines(delivery, line_quantities)
        now = datetime.utcnow()
        try:
            product_quantities = await self._stock_return_quantities(
                delivery, requested
            )
            if delivery.stock_consumed_at is not None and product_quantities:
                from app.modules.stock.services.stock_service import StockService

                await StockService(self.session).return_delivery(
                    delivery,
                    reason,
                    quantities_by_product=product_quantities,
                )

            invoice, totals, line_amounts = await self._compute_return_amounts(
                delivery, requested, invoice_id
            )
            credit_note = await self._create_return_credit_note(
                delivery, invoice, totals, reason
            )

            from app.modules.sales.models.order import SalesOrderLine

            for line, quantity in requested:
                line.quantity_returned = float(line.quantity_returned or 0) + quantity
                if line.order_line_id:
                    order_line = await self.session.get(
                        SalesOrderLine, line.order_line_id
                    )
                    if order_line is not None:
                        order_line.quantity_delivered = max(
                            0.0,
                            float(order_line.quantity_delivered or 0) - quantity,
                        )

            return_record = DeliveryReturn(
                delivery_id=delivery.id,
                credit_note_id=credit_note.id if credit_note else None,
                reason=(reason or "").strip() or None,
                returned_at=now,
                amount_untaxed=totals["untaxed"],
                tax_amount=totals["tax"],
                amount_total=totals["total"],
                company_id=delivery.company_id,
                agency_id=delivery.agency_id,
            )
            for line, quantity in requested:
                unit_price, tax_rate, untaxed, tax = line_amounts.get(
                    line.id, (0.0, 0.0, 0.0, 0.0)
                )
                return_record.lines.append(
                    DeliveryReturnLine(
                        delivery_line_id=line.id,
                        quantity=quantity,
                        unit_price=unit_price,
                        tax_rate=tax_rate,
                        amount_untaxed=untaxed,
                        tax_amount=tax,
                        company_id=delivery.company_id,
                        agency_id=delivery.agency_id,
                    )
                )
            self.session.add(return_record)
            delivery.returns.append(return_record)

            fully_returned = all(
                float(line.quantity_returned or 0) >= float(line.quantity or 0) - 1e-6
                for line in delivery.lines
                if float(line.quantity or 0) > 1e-9
            )
            if fully_returned:
                delivery.stock_returned_at = now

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
                    "returned_at": now.isoformat(),
                    "amount_total": totals["total"],
                    "credit_note_id": credit_note.id if credit_note else None,
                    "credit_note": credit_note.reference if credit_note else None,
                    "lines": [
                        {"line_id": line.id, "quantity": quantity}
                        for line, quantity in requested
                    ],
                    "items": [
                        {
                            "name": " — ".join(
                                part for part in (
                                    line.product.name if line.product else line.description,
                                    line.variant_name,
                                ) if part
                            ) or "Article",
                            "quantity": quantity,
                            "unit": line.unit,
                        }
                        for line, quantity in requested
                    ],
                },
            )
            await document_history.record_on_order(
                self.session, delivery.order_id, "delivery_returned",
                delivery=delivery.reference,
                credit_note=credit_note.reference if credit_note else None,
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        loaded = await self._load_delivery(delivery_id)
        if loaded is None:  # pragma: no cover — défensif
            raise ValueError(f"Bon de livraison {delivery_id} introuvable")
        logger.info(
            "Retour %s sur le bon %s — %.2f",
            "total" if loaded.stock_returned_at else "partiel",
            loaded.reference,
            totals["total"],
        )
        return loaded

    def _select_return_lines(
        self,
        delivery: DeliveryNote,
        line_quantities: dict[int, float] | None,
    ) -> list[tuple[DeliveryLine, float]]:
        """Valide les quantités demandées et retourne les lignes à reprendre."""
        by_id = {line.id: line for line in delivery.lines}
        selected: list[tuple[DeliveryLine, float]] = []
        if line_quantities is None:
            for line in delivery.lines:
                remaining = max(
                    float(line.quantity or 0) - float(line.quantity_returned or 0),
                    0.0,
                )
                if remaining > 1e-9:
                    selected.append((line, remaining))
        else:
            for line_id, quantity in line_quantities.items():
                line = by_id.get(line_id)
                if line is None:
                    raise ValueError(
                        f"La ligne {line_id} n'appartient pas à ce bon de livraison."
                    )
                remaining = max(
                    float(line.quantity or 0) - float(line.quantity_returned or 0),
                    0.0,
                )
                if quantity <= 1e-9:
                    continue
                if quantity > remaining + 1e-6:
                    raise ValueError(
                        "Quantité retournée supérieure au reliquat de la ligne "
                        f"{line_id} : {quantity:.2f} demandé(s), "
                        f"{remaining:.2f} disponible(s)."
                    )
                selected.append((line, float(quantity)))
        if not selected:
            raise ValueError(
                "Aucune quantité retournable sur ce bon : le retour est déjà "
                "complet ou les lignes demandées sont vides."
            )
        return selected

    async def _stock_return_quantities(
        self,
        delivery: DeliveryNote,
        requested: list[tuple[DeliveryLine, float]],
    ) -> dict[int, float]:
        """Quantités à réintégrer, en ignorant les produits sans stock interne."""
        if delivery.stock_consumed_at is None:
            return {}
        from app.modules.catalogue.models.product import Product
        from app.modules.sales.models.order import SalesOrder
        from app.modules.stock.services.stock_service import stock_quantity

        if delivery.order_id:
            order = await self.session.get(SalesOrder, delivery.order_id)
            if order is not None and (order.fulfillment_mode or "stock") == "direct":
                return {}

        quantities: dict[int, float] = {}
        for line, quantity in requested:
            if not line.product_id:
                continue
            product = await self.session.get(Product, line.product_id)
            if product is None:
                continue
            if str(getattr(product, "storage_type", "") or "") == "on_demand":
                continue
            quantities[line.product_id] = quantities.get(
                line.product_id, 0.0
            ) + stock_quantity(line, quantity)
        return quantities

    @staticmethod
    def _money(value: float | Decimal) -> float:
        return float(
            Decimal(str(value or 0)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        )


    async def _resolve_return_invoice(
        self, delivery: DeliveryNote, invoice_id: int | None
    ):
        """Facture à régulariser : explicite, source du BL, ou dernière de la commande."""
        from app.modules.invoicing.models.invoice import Invoice

        valid_statuses = ("posted", "paid", "partially_paid")

        async def _load(candidate_id: int) -> Invoice | None:
            result = await self.session.execute(
                select(Invoice)
                .options(selectinload(Invoice.lines))
                .where(Invoice.id == candidate_id)
            )
            return result.scalar_one_or_none()

        explicit = invoice_id is not None
        if invoice_id is not None:
            invoice = await _load(invoice_id)
        elif delivery.source_invoice_id is not None:
            invoice = await _load(delivery.source_invoice_id)
        elif delivery.order_id is not None:
            result = await self.session.execute(
                select(Invoice)
                .options(selectinload(Invoice.lines))
                .where(
                    Invoice.order_id == delivery.order_id,
                    Invoice.company_id == delivery.company_id,
                    Invoice.status.in_(valid_statuses),
                )
                .order_by(Invoice.id.desc())
                .limit(1)
            )
            invoice = result.scalars().first()
        else:
            invoice = None

        if invoice is None:
            if explicit:
                raise ValueError(f"Facture {invoice_id} introuvable.")
            return None
        if invoice.company_id != delivery.company_id:
            if explicit:
                raise ValueError("La facture n'appartient pas à l'entreprise du BL.")
            return None
        if invoice.partner_id != delivery.partner_id:
            if explicit:
                raise ValueError("Le client de la facture diffère de celui du BL.")
            return None
        if invoice.status not in valid_statuses:
            if explicit:
                raise ValueError(
                    f"La facture {invoice.reference} n'est pas comptabilisée "
                    f"(statut : {invoice.status})."
                )
            return None
        return invoice

    @staticmethod
    def _matched_source_line(delivery_line: DeliveryLine, candidates):  # noqa: ANN001
        """Ligne de facture/commande correspondant au produit ou libellé du BL."""
        candidates = [
            line for line in candidates
            if (getattr(line, "position", 0) or 0) < 9998
            and float(
                getattr(line, "quantity", 0)
                or getattr(line, "quantity_ordered", 0)
                or 0
            ) > 0
        ]
        if delivery_line.product_id:
            for line in candidates:
                if getattr(line, "product_id", None) != delivery_line.product_id:
                    continue
                if delivery_line.variant_id:
                    if getattr(line, "variant_id", None) == delivery_line.variant_id:
                        return line
                    continue
                return line
        label = (delivery_line.description or "").strip().lower()
        if label:
            for line in candidates:
                if (getattr(line, "description", None) or "").strip().lower() == label:
                    return line
        return None


    async def _compute_return_amounts(
        self,
        delivery: DeliveryNote,
        requested: list[tuple[DeliveryLine, float]],
        invoice_id: int | None,
    ) -> tuple[object | None, dict[str, float], dict[int, tuple[float, float, float, float]]]:
        """Valorise le retour à partir de la facture, avec repli sur la commande."""
        from app.modules.sales.models.order import SalesOrder

        invoice = await self._resolve_return_invoice(delivery, invoice_id)
        order = None
        if delivery.order_id is not None:
            result = await self.session.execute(
                select(SalesOrder)
                .options(selectinload(SalesOrder.lines))
                .where(SalesOrder.id == delivery.order_id)
            )
            order = result.scalar_one_or_none()

        def tax_rate(source) -> float:  # noqa: ANN001
            untaxed = float(getattr(source, "amount_untaxed", 0) or 0)
            tax = float(getattr(source, "tax_amount", 0) or 0)
            if untaxed > 0:
                return tax / untaxed
            return float(getattr(source, "tax_percent", 0) or 0) / 100

        rate = tax_rate(invoice if invoice is not None else order) if (
            invoice is not None or order is not None
        ) else 0.0
        invoice_lines = list(getattr(invoice, "lines", []) or [])
        order_lines = list(getattr(order, "lines", []) or [])

        line_amounts: dict[int, tuple[float, float, float, float]] = {}
        untaxed_total = 0.0
        tax_total = 0.0
        for line, quantity in requested:
            source = self._matched_source_line(line, invoice_lines)
            if source is None:
                source = self._matched_source_line(line, order_lines)
            if source is None:
                line_amounts[line.id] = (0.0, 0.0, 0.0, 0.0)
                continue
            source_qty = float(
                getattr(source, "quantity", 0)
                or getattr(source, "quantity_ordered", 0)
                or 0
            )
            if source_qty <= 0:
                line_amounts[line.id] = (0.0, 0.0, 0.0, 0.0)
                continue
            unit_price = float(getattr(source, "subtotal", 0) or 0) / source_qty
            untaxed = self._money(quantity * unit_price)
            tax = self._money(untaxed * rate)
            line_amounts[line.id] = (unit_price, rate, untaxed, tax)
            untaxed_total += untaxed
            tax_total += tax

        totals = {
            "untaxed": self._money(untaxed_total),
            "tax": self._money(tax_total),
            "total": self._money(untaxed_total + tax_total),
        }
        return invoice, totals, line_amounts

    async def _create_return_credit_note(
        self,
        delivery: DeliveryNote,
        invoice,  # noqa: ANN001
        totals: dict[str, float],
        reason: str | None,
    ):
        """Crée, comptabilise et (si possible) impute l'avoir client du retour."""
        if invoice is None or totals["total"] <= 0:
            return None
        from app.modules.accounting.models.credit_note import CreditNote
        from app.modules.accounting.services.posting_service import PostingService
        from app.shared.enums import InvoiceStatus

        reference = await self.sequences.next_value(
            "credit_note", "AV", company_id=delivery.company_id
        )
        note = (
            f"Retour marchandise BL {delivery.reference}"
            + (f" — {reason.strip()}" if reason and reason.strip() else "")
        )
        credit_note = CreditNote(
            reference=reference,
            original_invoice_id=invoice.id,
            partner_id=invoice.partner_id,
            type="customer",
            amount_untaxed=totals["untaxed"],
            tax_amount=totals["tax"],
            amount_total=totals["total"],
            currency_code=invoice.currency_code or "XOF",
            status="draft",
            credit_date=date.today(),
            reason=(reason or note)[:1000],
            notes=note[:2000],
            company_id=delivery.company_id,
            agency_id=delivery.agency_id,
        )
        self.session.add(credit_note)
        await self.session.flush()

        entry, _created = await PostingService(self.session).post_credit_note(
            credit_note
        )
        if entry is None:
            return None
        credit_note.status = "issued"
        credit_note.journal_entry_id = entry.id

        due = max(
            float(invoice.amount_total or 0) - float(invoice.paid_amount or 0),
            0.0,
        )
        if due + 1e-6 >= totals["total"]:
            invoice.paid_amount = float(invoice.paid_amount or 0) + totals["total"]
            invoice.status = (
                InvoiceStatus.PAID.value
                if float(invoice.amount_total or 0)
                <= float(invoice.paid_amount or 0) + 1e-6
                else InvoiceStatus.PARTIALLY_PAID.value
            )
            credit_note.status = "applied"
        await document_history.record_settlement(
            self.session, invoice,
            "credit_applied" if credit_note.status == "applied" else "credit_issued",
            reference=credit_note.reference, amount=totals["total"],
        )
        return credit_note


    @staticmethod
    def _line_from_order(oline) -> DeliveryLine:  # noqa: ANN001
        """Ligne de BL reprise d'une ligne de commande (coupes comprises)."""
        line = DeliveryLine(
            order_line_id=oline.id,
            product_id=oline.product_id,
            variant_id=oline.variant_id,
            variant_name=oline.variant_name,
            description=oline.description,
            quantity=float(oline.quantity_ordered or 0),
            quantity_ordered=float(oline.quantity_ordered or 0),
            unit=oline.unit,
            sell_by_length=bool(oline.sell_by_length),
            total_length=float(oline.total_length or 0),
            company_id=oline.company_id,
        )
        for cut in oline.cuts or []:
            line.cuts.append(
                DeliveryLineCut(
                    quantity=float(cut.quantity),
                    length=float(cut.length),
                )
            )
        return line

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
        if order.status in (
            SalesOrderStatus.DRAFT.value,
            SalesOrderStatus.PROFORMA.value,
            SalesOrderStatus.CANCELLED.value,
            SalesOrderStatus.RETURNED.value,
        ):
            raise ValueError(
                "Un bon de livraison ne peut être créé que pour une commande "
                f"confirmée (statut actuel : {order.status})."
            )
        existing = (
            await self.session.execute(
                select(DeliveryNote)
                .where(
                    DeliveryNote.order_id == order.id,
                    DeliveryNote.status != DeliveryStatus.CANCELLED.value,
                )
                .order_by(DeliveryNote.id)
            )
        ).scalars().first()
        if existing is not None:
            raise ValueError(
                f"La commande {order.reference} possède déjà le bon de livraison "
                f"{existing.reference} (statut {existing.status})."
            )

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
            delivery.lines.append(self._line_from_order(oline))

        await self._record_creation(delivery, order)
        await self.session.commit()

        # Recharge avec les relations (lazy-load interdit hors session sync)
        loaded = await self._load_delivery(delivery.id)
        if loaded is None:  # pragma: no cover — défensif
            raise ValueError(f"Bon de livraison {delivery.id} introuvable")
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
        delivery = await self._load_delivery(delivery_id)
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
        if delivery.returns and delivery.stock_returned_at is None:
            raise ValueError(
                "Impossible : un retour partiel est en cours sur ce bon. "
                "Terminez le retour avant de le remettre au brouillon."
            )
        if any(item.credit_note_id for item in delivery.returns):
            raise ValueError(
                "Impossible : un avoir a déjà été émis pour ce bon. "
                "Créez une nouvelle vente/livraison plutôt que de réutiliser "
                "un BL déjà régularisé comptablement."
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
            # Un bon retourné peut être réutilisé : les quantités reprises
            # doivent pouvoir l'être à nouveau lors d'une nouvelle livraison.
            for line in delivery.lines:
                line.quantity_returned = 0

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
        await document_history.record_on_order(
            self.session, delivery.order_id, "delivery_back_to_draft",
            delivery=delivery.reference,
        )
        await self.session.commit()
        loaded = await self._load_delivery(delivery_id)
        logger.info("Bon de livraison %s remis en brouillon", delivery.reference)
        return loaded or delivery

    async def delete_delivery(
        self, delivery_id: int, user_id: int | None = None
    ) -> None:
        """Supprime un bon de livraison — brouillon uniquement (cascade).

        Garde-fous : statut ``draft`` (donc remise au brouillon préalable)
        et aucun paiement restant sur la facture de sa commande.
        """
        result = await self.session.execute(
            select(DeliveryNote)
            .options(selectinload(DeliveryNote.returns))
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
        if delivery.returns and delivery.stock_returned_at is None:
            raise ValueError(
                "Impossible : un retour partiel est en cours sur ce bon. "
                "Terminez le retour avant suppression."
            )
        if any(item.credit_note_id for item in delivery.returns):
            raise ValueError(
                "Impossible : un avoir a déjà été émis pour ce bon. "
                "Il ne peut pas être supprimé."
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
        await document_history.record_on_order(
            self.session, delivery.order_id, "delivery_deleted",
            delivery=delivery.reference,
        )
        await self.session.delete(delivery)  # cascade lines + cuts
        await self.session.commit()
        logger.info("Bon de livraison %s supprimé", delivery.reference)