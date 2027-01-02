"""Service Facturation — création de factures depuis les commandes."""
from __future__ import annotations

import logging
from typing import Any
from datetime import date, timedelta

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.services import document_history
from app.core.services.sequence_service import SequenceService
from app.core.tenant import get_current_actor
from app.modules.crm.models.partner import Partner
from app.modules.crm.models.site import Site
from app.modules.invoicing.models.invoice import (
    Invoice,
    InvoiceLine,
    InvoiceLineCut,
)
from app.modules.invoicing.receivables import AMOUNT_EPSILON, RECEIVABLE_STATUSES
from app.modules.invoicing.schemas import InvoiceLineCreate, InvoiceUpdate
from app.modules.sales.models.order import SalesOrder, SalesOrderLine
from app.shared.enums import InvoiceStatus, SalesOrderStatus
from app.shared.query import apply_search, apply_sort, count_query

logger = logging.getLogger(__name__)

# Statuts de commande qui interdisent définitivement la facturation.
# Tout le reste est facturable tant qu'il reste un montant à facturer : une
# commande issue d'un devis confirmé est créée en brouillon
# (``QuoteService.confirm_quote``) et doit rester facturable — c'est le
# parcours « Créer facture » de l'écran Ventes, et l'écran Facturation s'appuie
# sur la même règle pour ne pas proposer une liste vide.
NON_BILLABLE_ORDER_STATUSES: tuple[str, ...] = (
    SalesOrderStatus.CANCELLED.value,
    SalesOrderStatus.RETURNED.value,
)

#: Positions des lignes forfaitaires de pied de facture (expédition, remise).
#: Elles sont exclues de l'assiette de TVA et reconstruites à chaque édition.
FOOTER_SHIPPING_POSITION = 9999
FOOTER_DISCOUNT_POSITION = 9998
FOOTER_POSITION = FOOTER_DISCOUNT_POSITION


def compute_invoice_totals(
    lines: list[InvoiceLine], tax_percent: float
) -> tuple[float, float, float]:
    """Totaux d'une facture : ``(HT, TVA, total)``.

    Le HT sommé inclut les forfaits de pied (expédition, remise) pour rester
    égal au total des lignes. L'expédition reste **hors** assiette ; la remise
    globale, elle, réduit l'assiette — même convention que le devis
    (``TVA = (HT − remise) × taux``).
    """
    untaxed = round(sum(float(line.subtotal or 0) for line in lines), 4)
    taxable = round(
        sum(
            float(line.subtotal or 0)
            for line in lines
            if (line.position or 0) != FOOTER_SHIPPING_POSITION
        ),
        4,
    )
    tax = round(max(taxable, 0) * float(tax_percent or 0) / 100, 4)
    return untaxed, tax, round(untaxed + tax, 4)


def _clean_text(value: str | None) -> str | None:
    """Normalise un texte libre facultatif (chaîne vide → ``None``)."""
    if value is None:
        return None
    text = value.strip()
    return text or None


def partner_address_text(partner: Partner | None) -> str | None:
    """Adresse d'un client sous forme d'une ligne de texte (ou ``None``).

    Même convention que l'écran de devis : première adresse structurée
    (``line_1`` + ville), sinon le champ libre ``address``.
    """
    if partner is None:
        return None
    addresses = list(getattr(partner, "addresses", None) or [])
    if addresses:
        first = addresses[0]
        text = ", ".join(
            part
            for part in (
                getattr(first, "line_1", None),
                getattr(first, "city", None),
            )
            if part
        )
        if text:
            return text
    raw = getattr(partner, "address", None)
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return None


class InvoiceService:
    """Service des factures."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.sequences = SequenceService(session)

    # ------------------------------------------------------------------ #
    # Helpers — reste à facturer
    # ------------------------------------------------------------------ #
    async def _assert_within_order(self, invoice: Invoice) -> None:
        """Refuse de valider une facture qui dépasserait le reste à facturer.

        Plusieurs brouillons peuvent coexister pour une même commande : c'est
        donc à la **validation** que la double facturation doit être arrêtée.
        La commande est verrouillée pour que deux validations simultanées ne
        voient pas le même reste. Une facture unique, ajustée à la main, reste
        libre de s'écarter du montant commandé.
        """
        if invoice.order_id is None:
            return
        order = (
            await self.session.execute(
                select(SalesOrder.reference, SalesOrder.amount_total)
                .where(SalesOrder.id == invoice.order_id)
                .with_for_update()
            )
        ).one_or_none()
        if order is None:
            return
        reference, order_total = order
        others = await self.get_order_invoiced_total(
            invoice.order_id, exclude_invoice_id=invoice.id
        )
        remaining = max(float(order_total or 0) - others, 0.0)
        if others > AMOUNT_EPSILON and float(invoice.amount_total or 0) > remaining + 0.01:
            raise ValueError(
                f"Validation refusée : le reste à facturer de {reference} est de "
                f"{remaining:,.2f} et cette facture s'élève à "
                f"{float(invoice.amount_total or 0):,.2f}. Une autre facture "
                "couvre déjà cette commande."
            )

    @staticmethod
    def _partial_lines(
        order: SalesOrder, amount: float, description: str, tax_percent: float
    ) -> list[InvoiceLine]:
        """Ventile un acompte ou un solde **TTC** en lignes hors taxe.

        ``amount`` est un montant TTC : l'inscrire tel quel sur une ligne lui
        appliquait la TVA une seconde fois. La part d'expédition, non taxée,
        est isolée au prorata de la commande.
        """
        total = float(order.amount_total or 0)
        shipping = float(getattr(order, "shipping_amount", 0) or 0)
        untaxed_shipping = round(amount * shipping / total, 2) if total > 0 else 0.0
        goods = round(
            (amount - untaxed_shipping) / (1 + float(tax_percent or 0) / 100), 4
        )
        lines = [
            InvoiceLine(
                description=description,
                quantity=1,
                unit="forfait",
                unit_price=goods,
                subtotal=goods,
                company_id=order.company_id,
            )
        ]
        if untaxed_shipping > 0:
            lines.append(
                InvoiceLine(
                    description=f"Expédition (part) — {description}",
                    quantity=1,
                    unit="forfait",
                    unit_price=untaxed_shipping,
                    subtotal=untaxed_shipping,
                    position=FOOTER_SHIPPING_POSITION,
                    company_id=order.company_id,
                )
            )
        return lines

    async def get_order_invoiced_total(
        self, order_id: int, *, exclude_invoice_id: int | None = None
    ) -> float:
        """Total déjà facturé pour une commande (hors brouillons/avoirs/annulées).

        Un brouillon n'est pas une facture émise : il ne doit jamais consommer
        le droit de facturer la commande. Sans cette exclusion, abandonner un
        brouillon bloquait définitivement la vente.
        """
        stmt = select(Invoice.status, Invoice.amount_total).where(
            Invoice.order_id == order_id
        )
        if exclude_invoice_id is not None:
            stmt = stmt.where(Invoice.id != exclude_invoice_id)
        result = await self.session.execute(stmt)
        excluded = {
            InvoiceStatus.DRAFT.value,
            InvoiceStatus.PROFORMA.value,
            InvoiceStatus.CANCELLED.value,
            InvoiceStatus.CREDIT.value,
        }
        return float(
            sum(amount for status, amount in result.all()
                if status not in excluded)
        )

    async def list_billable_orders(self, limit: int = 100) -> list[dict]:
        """Commandes restant à facturer, les plus récentes d'abord.

        Une commande est **facturable** dès lors qu'elle n'est ni annulée ni
        retournée et qu'il reste un montant à facturer. Le statut « confirmé »
        n'est donc pas exigé seul : une commande issue d'un devis confirmé est
        créée en brouillon (``QuoteService.confirm_quote``) puis facturée par le
        parcours « Créer facture » de l'écran Ventes. Filtrer sur le seul statut
        « confirmé » vidait la liste du formulaire alors que des commandes
        restaient à facturer.

        Le filtrage et le calcul du reste sont faits en base, *avant* la limite :
        le formulaire ne dépend plus du téléchargement de toutes les commandes
        ni d'une seconde liste de factures tronquée à 100. Les ventes comptoir
        sont exclues (facturées au moment de la vente).
        """
        excluded = (
            InvoiceStatus.DRAFT.value,
            InvoiceStatus.PROFORMA.value,
            InvoiceStatus.CANCELLED.value,
            InvoiceStatus.CREDIT.value,
        )
        invoiced_amount = func.coalesce(func.sum(Invoice.amount_total), 0)
        invoiced_by_order = (
            select(
                Invoice.order_id.label("order_id"),
                invoiced_amount.label("invoiced_amount"),
            )
            .where(
                Invoice.order_id.is_not(None),
                Invoice.status.notin_(excluded),
            )
            .group_by(Invoice.order_id)
            .subquery()
        )
        order_invoiced = func.coalesce(
            invoiced_by_order.c.invoiced_amount, 0
        )
        remaining = SalesOrder.amount_total - order_invoiced
        stmt = (
            select(
                SalesOrder,
                order_invoiced.label("invoiced_amount"),
                remaining.label("remaining_amount"),
            )
            .outerjoin(
                invoiced_by_order,
                invoiced_by_order.c.order_id == SalesOrder.id,
            )
            .where(
                SalesOrder.status.notin_(NON_BILLABLE_ORDER_STATUSES),
                SalesOrder.fulfillment_mode != "pos",
                remaining > 0.005,
            )
            .order_by(SalesOrder.order_date.desc(), SalesOrder.id.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return [
            {
                "id": order.id,
                "reference": order.reference,
                "partner_id": order.partner_id,
                "status": order.status,
                "order_date": order.order_date,
                "currency_code": order.currency_code,
                "amount_total": float(order.amount_total or 0),
                "invoiced_amount": float(invoiced or 0),
                "remaining_amount": float(remaining_amount or 0),
            }
            for order, invoiced, remaining_amount in result.all()
        ]

    async def get_invoice(self, invoice_id: int) -> Invoice | None:
        return await self.session.get(Invoice, invoice_id)

    #: Colonnes triables (liste blanche du lot L7).
    SORT_COLUMNS = {
        "reference": Invoice.reference,
        "invoice_date": Invoice.invoice_date,
        "amount_total": Invoice.amount_total,
        "paid_amount": Invoice.paid_amount,
        "status": Invoice.status,
    }

    async def list_invoices(
        self,
        skip: int = 0,
        limit: int = 100,
        include_pos: bool = False,
        q: str | None = None,
        sort: str | None = None,
        order: str = "desc",
        order_id: int | None = None,
        unpaid: bool = False,
    ) -> list[Invoice]:
        """Factures, plus récentes d'abord, avec recherche et tri contrôlés.

        Les factures issues des ventes comptoir (commande
        ``fulfillment_mode="pos"``) sont exclues par défaut : elles vivent
        uniquement dans l'historique du Point de Vente.
        """
        stmt = select(Invoice).options(
            selectinload(Invoice.lines).selectinload(InvoiceLine.cuts),
            # La fiche complète de chaque article n'est pas affichée en liste.
            selectinload(Invoice.lines).lazyload(InvoiceLine.product),
            selectinload(Invoice.lines).lazyload(InvoiceLine.variant),
        )
        stmt = self._filtered(
            stmt, include_pos=include_pos, q=q, order_id=order_id, unpaid=unpaid
        )
        stmt = apply_sort(stmt, self.SORT_COLUMNS, sort, order, default_column=Invoice.id)
        stmt = stmt.offset(skip).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def summary(self, include_pos: bool = False) -> dict:
        """Indicateurs d'encours : total dû, échu, répartition par statut.

        Calculé en **SQL agrégé** (pas de boucle Python) : le coût ne dépend
        donc pas du nombre de factures.
        """
        from datetime import date

        from sqlalchemy import func

        due_expr = func.coalesce(
            func.sum(Invoice.amount_total - Invoice.paid_amount), 0
        )

        # Attention : « en cours » inclut les factures **partiellement payées**.
        # Ne compter que ``posted`` sous-estimait l'encours et l'échu — le badge
        # de la liste affichait 1 facture échue quand la file de relances en
        # montrait 2 (lot L5).
        open_filter = [
            Invoice.status.in_(RECEIVABLE_STATUSES),
            Invoice.amount_total - Invoice.paid_amount > AMOUNT_EPSILON,
        ]
        overdue_filter = [
            *open_filter,
            Invoice.due_date.is_not(None),
            Invoice.due_date < date.today(),
        ]

        def scoped(stmt):
            if include_pos:
                return stmt
            return stmt.outerjoin(
                SalesOrder, SalesOrder.id == Invoice.order_id
            ).where(
                (Invoice.order_id.is_(None))
                | (SalesOrder.fulfillment_mode != "pos")
            )

        # Une vente comptoir à crédit est une créance comme une autre : l'encours
        # ne dépend pas de ``include_pos``, qui ne règle que la liste affichée.
        total_due = await self.session.scalar(select(due_expr).where(*open_filter))
        overdue_row = (
            await self.session.execute(
                select(due_expr, func.count(Invoice.id)).where(*overdue_filter)
            )
        ).one()

        status_rows = (
            await self.session.execute(
                scoped(select(Invoice.status, func.count()).group_by(Invoice.status))
            )
        ).all()

        return {
            "total_due": float(total_due or 0),
            "overdue_amount": float(overdue_row[0] or 0),
            "overdue_count": int(overdue_row[1] or 0),
            "by_status": {status: int(count) for status, count in status_rows},
        }


    @staticmethod
    def _filtered(
        stmt: Select,
        *,
        include_pos: bool = False,
        q: str | None = None,
        order_id: int | None = None,
        unpaid: bool = False,
    ) -> Select:
        """Filtres communs à la liste et à son total."""
        if not include_pos:
            stmt = stmt.outerjoin(SalesOrder, SalesOrder.id == Invoice.order_id).where(
                (Invoice.order_id.is_(None)) | (SalesOrder.fulfillment_mode != "pos")
            )
        if order_id is not None:
            stmt = stmt.where(Invoice.order_id == order_id)
        if unpaid:
            stmt = stmt.where(
                Invoice.status.not_in(("cancelled", "credit")),
                Invoice.amount_total > func.coalesce(Invoice.paid_amount, 0),
            )
        return apply_search(stmt, [Invoice.reference], q)

    async def count_invoices(self, **filters: Any) -> int:
        """Nombre total de factures visibles (mêmes filtres que `list_invoices`)."""
        stmt = self._filtered(select(Invoice.id), **filters)
        return int((await self.session.execute(count_query(stmt))).scalar_one())


    async def create_from_order(
        self,
        order_id: int,
        due_days: int = 0,
        mode: str = "full",
        value: float | None = None,
        post: bool = False,
        *,
        commit: bool = True,
    ) -> Invoice:
        """Génère une facture depuis une commande.

        - ``mode="full"`` : toutes les lignes (coupes préservées) ; si des
          acomptes existent déjà, facture de **solde** du reste à facturer.
        - ``mode="down_payment_percent"`` : acompte de ``value`` % du total.
        - ``mode="down_payment_fixed"`` : acompte de ``value`` (montant fixe).
        - ``post=False`` → brouillon (défaut, façon Odoo) ; ``post=True`` →
          comptabilisée immédiatement.

        Lève ``ValueError`` si la commande est introuvable, annulée/retournée,
        entièrement facturée, ou si le montant d'acompte est invalide.

        Une commande **brouillon** reste facturable : c'est le cas des commandes
        générées par un devis confirmé (``QuoteService.confirm_quote``), que le
        parcours « Créer facture » de l'écran Ventes facture directement.
        """
        from app.modules.sales.models.order import SalesOrder

        result = await self.session.execute(
            select(SalesOrder)
            .options(
                selectinload(SalesOrder.lines).selectinload(SalesOrderLine.cuts),
            )
            .where(SalesOrder.id == order_id)
            .with_for_update()
        )
        order = result.scalar_one_or_none()
        if order is None:
            raise ValueError(f"Commande {order_id} introuvable")
        if order.status in NON_BILLABLE_ORDER_STATUSES:
            raise ValueError(
                "Cette commande ne peut plus être facturée "
                f"(statut « {order.status} »)."
            )

        order_total = float(order.amount_total or 0)
        invoiced = await self.get_order_invoiced_total(order.id)
        remaining = round(max(order_total - invoiced, 0.0), 2)
        if remaining <= 0.005:
            raise ValueError("Cette commande est déjà entièrement facturée")

        order_ref = getattr(order, "reference", None) or f"#{order.id}"
        # Ratio TVA proportionnel (0 si commande sans taxe)
        untaxed = float(order.amount_untaxed or 0)

        reference = await self.sequences.next_value(
            "invoice", "INV", company_id=order.company_id
        )

        # Conditions de règlement : le délai explicite prime ; à défaut, on
        # applique le délai négocié sur la fiche client.
        if not due_days:
            from app.modules.crm.models.partner import Partner

            partner = await self.session.get(Partner, order.partner_id)
            due_days = int(getattr(partner, "payment_terms_days", 0) or 0)

        invoice = Invoice(
            reference=reference,
            order_id=order.id,
            salesperson_id=getattr(order, "salesperson_id", None),
            partner_id=order.partner_id,
            status=InvoiceStatus.POSTED.value if post else InvoiceStatus.DRAFT.value,
            invoice_date=date.today(),
            due_date=(date.today() + timedelta(days=due_days)) if due_days else None,
            currency_code=order.currency_code,
            notes=order.notes,
            payment_communication=f"INV/{reference}",
            company_id=order.company_id,
        )

        # Taux de TVA hérité de la commande (en pourcentage) : il permet de
        # recalculer la taxe si la facture brouillon est éditée ensuite.
        invoice.tax_percent = await self._inherited_tax_percent(order, untaxed)
        # Adresses imprimées (instantanés) : devis/commande, sinon client.
        invoice.billing_address = getattr(order, "billing_address", None)
        invoice.delivery_address = await self._order_delivery_address(order)
        if not invoice.billing_address or not invoice.delivery_address:
            partner = (
                await self.session.execute(
                    select(Partner)
                    .options(selectinload(Partner.addresses))
                    .where(Partner.id == order.partner_id)
                )
            ).scalar_one_or_none()
            fallback = partner_address_text(partner)
            invoice.billing_address = invoice.billing_address or fallback
            invoice.delivery_address = invoice.delivery_address or fallback

        # Montant TTC d'un acompte ou d'un solde (``None`` : facture complète).
        partial_amount: float | None = None
        if float(order.tax_amount or 0) <= 0:
            invoice.tax_percent = 0.0

        # Lignes de pied de facture (forfaits) — exclues de l'assiette de TVA.
        shipping_line: InvoiceLine | None = None
        discount_line: InvoiceLine | None = None

        if mode == "down_payment_percent":
            if value is None or value <= 0 or value > 100:
                raise ValueError("Pourcentage d'acompte invalide (attendu 0–100)")
            amount = round(min(order_total * value / 100, remaining), 2)
            if amount <= 0:
                raise ValueError("Le montant de l'acompte serait nul")
            partial_amount = amount
            invoice.lines.extend(
                self._partial_lines(
                    order,
                    amount,
                    f"Acompte {value:g} % — {order_ref}",
                    invoice.tax_percent,
                )
            )
        elif mode == "down_payment_fixed":
            if value is None or value <= 0:
                raise ValueError("Montant d'acompte invalide")
            if value > remaining + 0.005:
                raise ValueError(
                    f"Le montant de l'acompte ({value:,.2f}) dépasse le reste "
                    f"à facturer ({remaining:,.2f})"
                )
            amount = round(value, 2)
            partial_amount = amount
            invoice.lines.extend(
                self._partial_lines(
                    order, amount, f"Acompte fixe — {order_ref}", invoice.tax_percent
                )
            )
        elif invoiced > 0.005:
            # mode="full" avec acomptes existants → facture de solde
            partial_amount = remaining
            invoice.lines.extend(
                self._partial_lines(
                    order, remaining, f"Solde — {order_ref}", invoice.tax_percent
                )
            )

        else:
            for oline in order.lines:
                line = InvoiceLine(
                    product_id=oline.product_id,
                    variant_id=oline.variant_id,
                    variant_name=oline.variant_name,
                    section_name=oline.section_name,
                    description=oline.description,
                    quantity=float(oline.quantity_ordered or 0),
                    unit=oline.unit,
                    sell_by_length=oline.sell_by_length,
                    unit_price=float(oline.unit_price or 0),
                    discount_percent=float(oline.discount_percent or 0),
                    total_length=float(oline.total_length or 0),
                    subtotal=float(oline.subtotal or 0),
                    position=oline.position or 0,
                    company_id=order.company_id,
                )
                if oline.cuts:
                    for cut in oline.cuts:
                        line.cuts.append(
                            InvoiceLineCut(
                                quantity=float(cut.quantity),
                                length=float(cut.length),
                                unit_price=(
                                    float(cut.unit_price) if cut.unit_price else None
                                ),
                            )
                        )
                invoice.lines.append(line)

            # Frais d'expédition de la commande : forfait non remisé, reporté
            # en pied de facture hors assiette de TVA — sans quoi la facture
            # resterait en dessous du total de la commande et celle-ci ne
            # serait jamais « entièrement facturée ».
            shipping = round(float(getattr(order, "shipping_amount", 0) or 0), 2)
            if shipping > 0:
                shipping_line = InvoiceLine(
                    description=f"Expédition — {order_ref}",
                    quantity=1,
                    unit="forfait",
                    unit_price=shipping,
                    subtotal=shipping,
                    position=9999,
                    company_id=order.company_id,
                )
                invoice.lines.append(shipping_line)

            # Remise globale du devis : reportée en ligne négative (comme sur
            # le devis) pour que la facture reflète le total réellement dû.
            # Elle n'entre pas dans l'assiette de TVA, déjà réduite par le
            # ratio de TVA hérité de la commande. Plafonnée au HT facturé,
            # comme sur le devis (le total n'y est jamais négatif).
            goods_total = round(
                sum(
                    float(l.subtotal or 0)
                    for l in invoice.lines
                    if l is not shipping_line
                ),
                2,
            )
            discount = min(
                round(float(getattr(order, "discount_amount", 0) or 0), 2),
                max(goods_total, 0),
            )
            if discount > 0:
                discount_line = InvoiceLine(
                    description=f"Remise globale — {order_ref}",
                    quantity=1,
                    unit="forfait",
                    unit_price=-discount,
                    subtotal=-discount,
                    position=9998,
                    company_id=order.company_id,
                )
                invoice.lines.append(discount_line)

        # Totaux — lignes HT + TVA proportionnelle (source de vérité : lignes).
        # Expédition et remise globale restent hors de l'assiette de TVA.
        self._recompute_totals(invoice)
        if partial_amount is not None:
            # Le client doit exactement le montant demandé : l'arrondi de la
            # ventilation (au plus 0,0001) est porté par la TVA.
            invoice.amount_total = partial_amount
            invoice.tax_amount = round(
                partial_amount - float(invoice.amount_untaxed), 4
            )

        invoice.created_by = get_current_actor()[0]
        self.session.add(invoice)
        await document_history.record_created(
            self.session, "invoice", invoice, order=order.reference
        )
        await document_history.record(
            self.session, "order", order, "invoiced",
            invoice=invoice.reference, amount=float(invoice.amount_total or 0),
        )
        if order.quote_id:
            from app.modules.sales.models.quote import Quote

            quote = await self.session.get(Quote, order.quote_id)
            if quote is not None:
                await document_history.record(
                    self.session, "quote", quote, "invoiced",
                    invoice=invoice.reference, amount=float(invoice.amount_total or 0),
                )

        if post:
            # Comptabilisation dans la **même transaction** : un échec
            # comptable annule la facture au lieu de laisser un document
            # « posted » sans écriture (C-05).
            from app.modules.accounting.services.posting_service import PostingService

            invoice.status = InvoiceStatus.POSTED.value
            try:
                await self._assert_within_order(invoice)
                await PostingService(self.session).post_invoice(invoice)
                await document_history.record(
                    self.session, "invoice", invoice, "posted"
                )
            except Exception:
                await self.session.rollback()
                raise

        if commit:
            await self.session.commit()
        else:
            await self.session.flush()

        # Recharge avec les relations (lazy-load interdit hors session sync)
        return await self._reload_invoice(invoice.id)

    # ------------------------------------------------------------------ #
    # Édition d'une facture brouillon
    # ------------------------------------------------------------------ #
    async def _inherited_tax_percent(
        self, order: SalesOrder, untaxed: float
    ) -> float:
        """Taux de TVA appliqué à la facture issue d'une commande.

        Priorité au taux **nominal** du devis d'origine (métadonnée), pour que
        la facture suive la même règle que le devis (remise globale comprise).
        À défaut, taux effectif de la commande (``TVA / HT``), qui reproduit
        exactement son montant.
        """
        if order.quote_id:
            from app.modules.sales.models.quote import Quote

            quote = await self.session.get(Quote, order.quote_id)
            rate = (quote.metadata_json or {}).get("tax_percent") if quote else None
            if rate is not None:
                return round(float(rate), 2)
        if untaxed > 0:
            return round(float(order.tax_amount or 0) / untaxed * 100, 2)
        return 0.0

    async def _order_delivery_address(self, order: SalesOrder) -> str | None:
        """Adresse du chantier de la commande (nom + ville), si renseignée."""
        if not order.site_id:
            return None
        site = await self.session.get(Site, order.site_id)
        if site is None:
            return None
        return ", ".join(part for part in (site.name, site.city) if part) or None

    def _recompute_totals(self, invoice: Invoice) -> None:
        """Met à jour HT / TVA / total à partir des lignes et du taux."""
        (
            invoice.amount_untaxed,
            invoice.tax_amount,
            invoice.amount_total,
        ) = compute_invoice_totals(invoice.lines, invoice.tax_percent)

    def _apply_footer_lines(
        self,
        invoice: Invoice,
        discount: float | None,
        shipping: float | None,
    ) -> None:
        """Reconstruit les forfaits de pied de facture.

        Expédition (position 9999) et remise globale (position 9998, montant
        négatif) restent des **lignes** : le PDF, la comptabilisation et les
        factures déjà émises gardent leur comportement d'origine.
        """
        for line in [
            line
            for line in invoice.lines
            if (line.position or 0) >= FOOTER_POSITION
        ]:
            invoice.lines.remove(line)

        goods = round(
            sum(
                float(line.subtotal or 0)
                for line in invoice.lines
                if (line.position or 0) < FOOTER_POSITION
            ),
            2,
        )

        shipping_value = round(max(float(shipping or 0), 0), 2)
        if shipping_value > 0:
            invoice.lines.append(
                InvoiceLine(
                    description="Expédition",
                    quantity=1,
                    unit="forfait",
                    unit_price=shipping_value,
                    subtotal=shipping_value,
                    position=FOOTER_SHIPPING_POSITION,
                    company_id=invoice.company_id,
                )
            )

        discount_value = min(
            round(max(float(discount or 0), 0), 2),
            max(goods, 0),
        )
        if discount_value > 0:
            invoice.lines.append(
                InvoiceLine(
                    description="Remise globale",
                    quantity=1,
                    unit="forfait",
                    unit_price=-discount_value,
                    subtotal=-discount_value,
                    position=FOOTER_DISCOUNT_POSITION,
                    company_id=invoice.company_id,
                )
            )

    async def _build_line(
        self, data: InvoiceLineCreate, company_id: int
    ) -> InvoiceLine:
        """Construit une ligne de facture validée (produit, variante, prix).

        La validation est celle du module Ventes (``prepare_line_data``) : les
        règles produit / variante / coupes restent identiques au devis.
        """
        from app.modules.sales.schemas import QuoteLineCreate
        from app.modules.sales.services.quote_service import prepare_line_data

        prepared = await prepare_line_data(
            self.session, QuoteLineCreate(**data.model_dump())
        )
        line = InvoiceLine(
            product_id=prepared.product_id,
            variant_id=prepared.variant_id,
            variant_name=prepared.variant_name,
            section_name=prepared.section_name or None,
            description=prepared.description,
            quantity=prepared.quantity,
            unit=prepared.unit,
            sell_by_length=prepared.sell_by_length,
            unit_price=prepared.unit_price,
            discount_percent=prepared.discount_percent,
            company_id=company_id,
        )
        if prepared.sell_by_length and prepared.cuts:
            for cut in prepared.cuts:
                line.cuts.append(
                    InvoiceLineCut(
                        quantity=cut.quantity,
                        length=cut.length,
                        unit_price=cut.unit_price,
                    )
                )
        line.compute_totals()
        return line

    async def update_invoice(
        self, invoice_id: int, data: InvoiceUpdate
    ) -> Invoice:
        """Édite une facture **brouillon** (lignes, remise, expédition, adresses).

        Une facture confirmée est figée : il faut d'abord la remettre en
        brouillon (``reset_to_draft``), qui annule son écriture comptable en négatif.
        Refusé dès qu'un paiement est rattaché.
        """
        invoice = await self.get_invoice(invoice_id)
        if invoice is None:
            raise ValueError(f"Facture {invoice_id} introuvable")
        if invoice.status != InvoiceStatus.DRAFT.value:
            raise ValueError(
                "Seule une facture en brouillon peut être modifiée "
                f"(statut actuel : {invoice.status}). "
                "Remettez-la en brouillon pour la corriger."
            )
        await self._assert_not_paid(invoice)
        before = await document_history.snapshot(self.session, invoice)

        fields = data.model_fields_set
        if data.partner_id is not None:
            invoice.partner_id = data.partner_id
        if data.invoice_date is not None:
            invoice.invoice_date = data.invoice_date
        if "due_date" in fields:
            invoice.due_date = data.due_date
        if data.notes is not None:
            invoice.notes = data.notes
        if "billing_address" in fields:
            invoice.billing_address = _clean_text(data.billing_address)
        if "delivery_address" in fields:
            invoice.delivery_address = _clean_text(data.delivery_address)
        if data.tax_percent is not None:
            invoice.tax_percent = max(float(data.tax_percent), 0)

        if data.lines is not None:
            invoice.lines.clear()
            await self.session.flush()
            for line_data in data.lines:
                invoice.lines.append(
                    await self._build_line(line_data, invoice.company_id)
                )

        # Les forfaits de pied suivent l'édition : reconstruits dès que les
        # lignes ou l'un des deux montants changent (0 = ligne supprimée).
        if (
            data.lines is not None
            or data.discount_amount is not None
            or data.shipping_amount is not None
        ):
            self._apply_footer_lines(
                invoice, data.discount_amount, data.shipping_amount
            )

        self._recompute_totals(invoice)
        await document_history.record_update(self.session, "invoice", invoice, before)
        await self.session.commit()
        logger.info("Facture %s modifiée (brouillon)", invoice.reference)
        return await self._reload_invoice(invoice.id)

    async def post_invoice(self, invoice_id: int) -> Invoice:
        """Confirme une facture brouillon → POSTED (+ comptabilisation).

        Le statut et l'écriture sont validés dans la même transaction : en cas
        d'échec comptable, la facture reste en brouillon (aucun document
        confirmé sans écriture).
        """
        invoice = await self._locked_invoice(invoice_id)
        if invoice.status != InvoiceStatus.DRAFT.value:
            raise ValueError(
                "Seule une facture en brouillon peut être confirmée "
                f"(statut actuel : {invoice.status})"
            )
        try:
            await self._assert_within_order(invoice)
            # Facture rouverte par le superadministrateur : ses paiements comptent encore.
            paid = float(invoice.paid_amount or 0)
            invoice.status = (
                InvoiceStatus.POSTED.value if paid <= AMOUNT_EPSILON
                else InvoiceStatus.PARTIALLY_PAID.value
                if paid < float(invoice.amount_total or 0) - AMOUNT_EPSILON
                else InvoiceStatus.PAID.value
            )
            await self.session.flush()
            from app.modules.accounting.services.posting_service import PostingService

            await PostingService(self.session).post_invoice(invoice)
            await document_history.record(self.session, "invoice", invoice, "posted")
        except Exception:
            await self.session.rollback()
            raise
        await self.session.commit()
        return await self._reload_invoice(invoice_id)

    async def _locked_invoice(self, invoice_id: int) -> Invoice:
        """Facture verrouillée et relue : deux clics ne la traitent qu'une fois."""
        invoice = (
            await self.session.execute(
                select(Invoice)
                .where(Invoice.id == invoice_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if invoice is None:
            raise ValueError(f"Facture {invoice_id} introuvable")
        return invoice

    async def _reload_invoice(self, invoice_id: int) -> Invoice:
        result = await self.session.execute(
            select(Invoice)
            .options(
                selectinload(Invoice.lines).selectinload(InvoiceLine.cuts),
            )
            .where(Invoice.id == invoice_id)
        )
        return result.scalar_one()

    # ------------------------------------------------------------------ #
    # Reprise du document — retour en brouillon / annulation
    # ------------------------------------------------------------------ #
    async def _reverse_posting(self, invoice: Invoice) -> None:
        """Annule en négatif l'écriture de la facture (elle reste au grand livre).

        Aucun commit ici : le changement de statut et l'annulation sont
        validés ensemble. Un échec est **propagé** — mieux vaut refuser la
        reprise que d'annuler un document encore comptabilisé.
        """
        from app.modules.accounting.services.posting_service import PostingService

        try:
            await PostingService(self.session).reverse_source(
                invoice.company_id, "invoice", invoice.id
            )
        except Exception:
            await self.session.rollback()
            raise

    async def _assert_not_paid(self, invoice: Invoice) -> None:
        """Refuse la reprise d'une facture déjà encaissée (même partiellement)."""
        if float(invoice.paid_amount or 0) > 0:
            raise ValueError(
                "Impossible : un paiement est déjà enregistré sur cette facture."
            )
        from app.modules.payments.models.payment import Payment

        result = await self.session.execute(
            select(Payment.id).where(Payment.invoice_id == invoice.id).limit(1)
        )
        if result.scalar_one_or_none() is not None:
            raise ValueError(
                "Impossible : des paiements sont rattachés à cette facture."
            )

    async def reset_to_draft(self, invoice_id: int) -> Invoice:
        """Remet une facture confirmée en brouillon (aucun paiement requis).

        Débloque le parcours de vente : une facture confirmée par erreur peut
        être corrigée puis re-confirmée.  Refusé dès qu'un encaissement existe.
        """
        invoice = await self._locked_invoice(invoice_id)
        if invoice.status == InvoiceStatus.DRAFT.value:
            raise ValueError("Cette facture est déjà en brouillon.")
        if invoice.status not in (
            InvoiceStatus.POSTED.value,
            InvoiceStatus.CANCELLED.value,
        ):
            raise ValueError(
                "Seule une facture confirmée ou annulée peut être remise en "
                f"brouillon (statut actuel : {invoice.status})."
            )
        await self._assert_not_paid(invoice)
        await self._reverse_posting(invoice)
        invoice.status = InvoiceStatus.DRAFT.value
        await document_history.record(self.session, "invoice", invoice, "back_to_draft")
        await self.session.commit()
        logger.info("Facture %s remise en brouillon", invoice.reference)
        return await self._reload_invoice(invoice_id)

    async def cancel(self, invoice_id: int) -> Invoice:
        """Annule une facture non payée (brouillon ou confirmée).

        Libère la commande : une facture annulée ne compte plus dans le total
        déjà facturé (``get_order_invoiced_total``), un devis bloqué par une
        facture peut donc être repris.
        """
        invoice = await self._locked_invoice(invoice_id)
        if invoice.status == InvoiceStatus.CANCELLED.value:
            raise ValueError("Cette facture est déjà annulée.")
        if invoice.status not in (
            InvoiceStatus.DRAFT.value,
            InvoiceStatus.POSTED.value,
        ):
            raise ValueError(
                "Une facture ne peut être annulée qu'en brouillon ou confirmée "
                f"(statut actuel : {invoice.status})."
            )
        await self._assert_not_paid(invoice)
        await self._reverse_posting(invoice)
        invoice.status = InvoiceStatus.CANCELLED.value
        # Détachement de la commande : la facture annulée ne doit plus
        # bloquer la remise en brouillon / la suppression de la commande
        # ni de son devis (sinon FK sales_orders.id → IntegrityError 500),
        # et la commande redevient intégralement facturable.
        order_id, invoice.order_id = invoice.order_id, None
        await document_history.record(self.session, "invoice", invoice, "cancelled")
        await document_history.record_on_order(
            self.session, order_id, "invoice_cancelled", invoice=invoice.reference
        )
        await self.session.commit()
        logger.info("Facture %s annulée", invoice.reference)
        return await self._reload_invoice(invoice_id)

    async def delete_invoice(
        self, invoice_id: int, user_id: int | None = None
    ) -> None:
        """Supprime une facture — brouillon **jamais validé** uniquement.

        Garde-fous : statut ``draft``, aucun paiement rattaché et aucune
        écriture comptable, même annulée. Une facture qui a été validée
        s'annule, elle ne disparaît pas.
        """
        result = await self.session.execute(
            select(Invoice).where(Invoice.id == invoice_id).with_for_update()
        )
        invoice = result.scalar_one_or_none()
        if invoice is None:
            raise ValueError(f"Facture {invoice_id} introuvable")
        if invoice.status != InvoiceStatus.DRAFT.value:
            raise ValueError(
                f"La facture {invoice.reference} n'est plus un brouillon : elle "
                "ne peut pas être supprimée. Annulez-la."
            )
        await self._assert_not_paid(invoice)

        from app.modules.accounting.services.posting_service import PostingService

        if invoice.company_id is not None:
            if await PostingService(self.session).was_posted(
                invoice.company_id, "invoice", invoice.id
            ):
                raise ValueError(
                    f"La facture {invoice.reference} a déjà été validée : elle "
                    "fait partie de la comptabilité et ne peut plus être "
                    "supprimée. Annulez-la."
                )

        from app.core.services.audit_service import AuditService

        await AuditService(self.session).log(
            "invoice.deleted",
            "invoice",
            invoice.id,
            company_id=invoice.company_id,
            user_id=user_id,
            old_values={
                "reference": invoice.reference,
                "status": invoice.status,
                "order_id": invoice.order_id,
                "partner_id": invoice.partner_id,
                "amount_total": float(invoice.amount_total or 0),
            },
        )
        await document_history.record_on_order(
            self.session, invoice.order_id, "invoice_deleted", invoice=invoice.reference
        )
        await self.session.delete(invoice)  # cascade lines + cuts
        await self.session.commit()
        logger.info("Facture %s supprimée", invoice.reference)

