"""
Service Ventes — devis.

Logique clé :
- lignes standard et lignes tôle BAC multi-longueurs (sous-lignes longueur + qté)
- vente à la pièce standard (mode dual) convertie en coupe de longueur standard,
  facturée au prorata du ml : montant = qty × unit_length × prix/ml
- validation croisée ligne ↔ produit (mode de vente dérivé de la catégorie)
- conversion devis → commande (coupes BAC préservées)
- événements : sales.quote.created / sales.quote.confirmed
"""
from __future__ import annotations

import calendar
import logging
from datetime import date, datetime
from typing import Any

from sqlalchemy import Select, select, update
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
from app.modules.crm.models.partner import Partner
from app.modules.sales.models.order import OrderLineCut, SalesOrder, SalesOrderLine
from app.modules.sales.models.quote import Quote, QuoteLine, QuoteLineCut
from app.modules.sales.schemas import QuoteCreate, QuoteLineCreate, QuoteUpdate
from app.modules.sales.services.listing import light_lines, search_documents
from app.shared.query import count_query

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ #
# Contact commercial (vendeur)
# ------------------------------------------------------------------ #
_COMMERCIAL_ROLE_CODES = {"vendeur", "commercial", "sales", "salesperson"}


def _user_role_codes(user: Any) -> set[str]:
    """Codes des rôles de l'utilisateur (insensible à la casse)."""
    codes: set[str] = set()
    for ur in getattr(user, "user_roles", None) or []:
        role = getattr(ur, "role", None)
        code = (getattr(role, "code", None) or "").strip().lower()
        if code:
            codes.add(code)
    return codes


def _is_privileged_seller_chooser(user: Any) -> bool:
    """True si l'utilisateur peut choisir le commercial (admin/manager)."""
    if getattr(user, "is_superuser", False):
        return True
    codes = _user_role_codes(user)
    return bool(codes & {"admin", "manager", "administrateur"})


def _is_commercial(user: Any) -> bool:
    """True si l'utilisateur a des privilèges de commercial."""
    if getattr(user, "is_superuser", False):
        return True
    codes = _user_role_codes(user)
    if codes & {"admin", "manager", "administrateur"}:
        return True
    return bool(codes & _COMMERCIAL_ROLE_CODES)


async def _resolve_salesperson_id(
    session: AsyncSession, requested_id: int | None, current_user: Any | None
) -> int | None:
    """Résout le commercial du devis.

    - compte commercial → commercial = créateur (valeur fournie ignorée)
    - admin/manager → utilise ``requested_id`` si fourni, sinon créateur
    - le user désigné doit exister, être actif et avoir un rôle commercial
    """
    from app.core.models.user import User, UserRole

    if current_user is None:
        target_id = requested_id
    elif _is_privileged_seller_chooser(current_user):
        target_id = requested_id if requested_id is not None else current_user.id
    else:
        target_id = current_user.id

    if target_id is None:
        return None
    # Eager : _is_commercial() lit user_roles[].role — lazy-load interdit en async.
    user = await session.get(
        User,
        target_id,
        options=(selectinload(User.user_roles).selectinload(UserRole.role),),
    )
    if user is None:
        raise ValueError(f"Commercial {target_id} introuvable")
    if not user.is_active:
        raise ValueError("Le commercial désigné est inactif")
    if not _is_commercial(user):
        raise ValueError("L'utilisateur désigné n'a pas de privilèges commerciaux")
    return user.id


def _clean_text(value: str | None) -> str | None:
    """Normalise un texte libre facultatif (chaîne vide → ``None``)."""
    if value is None:
        return None
    text = value.strip()
    return text or None


def _plus_one_month(d: date) -> date:
    """Date + 1 mois (jour clampé à la fin du mois cible : 31/01 → 28/02)."""
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


async def prepare_line_data(
    session: AsyncSession, data: QuoteLineCreate
) -> QuoteLineCreate:
    """Valide la cohérence ligne ↔ produit et normalise la ligne.

    Règles (mode de vente dérivé de la catégorie du produit) :
    - produit ``unit``  : vente à l'unité uniquement — coupes refusées
    - produit ``length``: vente au ml uniquement — ``sell_by_length`` forcé,
      sous-lignes (qty pièces × longueur) attendues (ou qty en mètres)
    - produit ``dual``  : au ml (coupes) OU à la pièce standard → convertie
      en coupe ``{quantity: qty, length: unit_length}`` (facturation au
      prorata du ml)
    - prix par défaut repris du produit si non fourni
    """
    if data.product_id is None:
        return data  # ligne libre (description seule)

    product = await session.get(Product, data.product_id)
    if product is None:
        raise ValueError(f"Produit {data.product_id} introuvable")

    # T-6.5 : un produit retiré de l'établissement ne se vend pas, même en
    # forgeant l'identifiant (la liste ne le propose déjà plus).
    await assert_available(session, product, get_current_agency())

    sells_length = bool(product.sell_by_length)
    payload = data.model_dump()

    # Variante (optionnelle) : doit appartenir au produit et être active.
    variant: ProductVariant | None = None
    #: Valeurs cochées sur la ligne (cases à cocher) — produit scalaire.
    value_ids: list[int] = list(getattr(data, "variant_value_ids", None) or [])
    if value_ids:
        # Le vendeur coche « 0,30 mm » + « Bleu » : la combinaison est résolue
        # (ou créée) côté serveur, elle n'a pas besoin d'avoir été générée.
        variant = await CatalogueService(session).resolve_variant(product, value_ids)
        payload["variant_id"] = variant.id if variant is not None else None
    elif data.variant_id is not None:
        variant = await session.get(ProductVariant, data.variant_id)
        if variant is None or variant.product_id != product.id:
            raise ValueError(
                f"La variante {data.variant_id} n'appartient pas au produit "
                f"« {product.name} »."
            )
        if not variant.is_active:
            raise ValueError(f"La variante « {variant.name_suffix} » est inactive.")
    # Le libellé de variante est toujours recalculé côté serveur.
    payload["variant_name"] = variant.name_suffix if variant else None

    if data.sell_by_length and not sells_length:
        raise ValueError(
            f"Le produit « {product.name} » ne se vend pas au mètre linéaire."
        )
    if sells_length and not data.sell_by_length:
        if product.sale_mode != "dual":
            raise ValueError(
                f"Le produit « {product.name} » se vend au mètre linéaire : "
                "fournissez les longueurs (sous-lignes quantité × longueur)."
            )
        # Vente à la pièce standard (dual) → coupe de longueur standard,
        # facturée au prorata du ml.
        if not product.unit_length:
            raise ValueError(
                f"Le produit « {product.name} » n'a pas de longueur standard "
                "(unit_length) définie : vente à la pièce impossible."
            )
        payload["sell_by_length"] = True
        payload["cuts"] = [
            {"quantity": float(data.quantity or 1), "length": float(product.unit_length)}
        ]

    # Prix : base + écarts des valeurs cochées, sauf prix absolu posé sur la
    # combinaison (exception commerciale). Sans attribut coché, prix de base.
    price_values: list[ProductPropertyValue] = []
    if value_ids:
        price_values = list((await session.execute(
            select(ProductPropertyValue).where(ProductPropertyValue.id.in_(value_ids))
        )).scalars().all())
    resolved = resolve_prices(
        base_unit_price=product.selling_price,
        base_price_per_meter=product.price_per_meter,
        base_purchase_price=product.purchase_price,
        values=price_values,
        override_unit_price=variant.selling_price if variant else None,
        override_price_per_meter=variant.price_per_meter if variant else None,
    )
    if not payload.get("unit_price"):
        default_price = (
            resolved.price_per_meter if payload["sell_by_length"] else resolved.unit_price
        )
        payload["unit_price"] = float(default_price or 0)

    # Validations des sous-lignes de coupe
    if payload["sell_by_length"]:
        for cut in payload.get("cuts", []):
            if float(cut.get("length", 0)) <= 0:
                raise ValueError(
                    f"Longueur invalide pour « {product.name} » : "
                    "chaque sous-ligne doit avoir une longueur > 0."
                )
            if float(cut.get("quantity", 0)) < 1:
                raise ValueError(
                    f"Quantité invalide pour « {product.name} » : "
                    "au moins 1 pièce par longueur."
                )

    return QuoteLineCreate(**payload)


def build_quote_line(data: QuoteLineCreate) -> QuoteLine:
    """Construit une ligne de devis (standard ou BAC) avec totaux calculés."""
    line = QuoteLine(
        product_id=data.product_id,
        variant_id=data.variant_id,
        variant_name=data.variant_name,
        section_name=data.section_name or None,
        description=data.description,
        quantity=data.quantity,
        unit=data.unit,
        sell_by_length=data.sell_by_length,
        unit_price=data.unit_price,
        discount_percent=data.discount_percent,
    )
    if data.sell_by_length and data.cuts:
        for cut in data.cuts:
            line.cuts.append(
                QuoteLineCut(
                    quantity=cut.quantity,
                    length=cut.length,
                    unit_price=cut.unit_price,
                )
            )
    line.compute_totals()
    return line


def build_order_line_from_quote(ql: QuoteLine) -> SalesOrderLine:
    """Devis → commande : le détail des longueurs n'est jamais perdu."""
    ol = SalesOrderLine(
        product_id=ql.product_id,
        variant_id=ql.variant_id,
        variant_name=ql.variant_name,
        section_name=ql.section_name,
        description=ql.description,
        quantity_ordered=float(ql.total_length or ql.quantity),
        unit=ql.unit,
        sell_by_length=ql.sell_by_length,
        unit_price=ql.unit_price,
        discount_percent=ql.discount_percent,
        total_length=ql.total_length,
        subtotal=ql.subtotal,
    )
    for cut in ql.cuts:
        ol.cuts.append(
            OrderLineCut(
                quantity=cut.quantity,
                length=cut.length,
                unit_price=cut.unit_price,
            )
        )
    return ol


class QuoteService:
    """Service des devis."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.sequences = SequenceService(session)

    def _recompute_totals(
        self,
        quote: Quote,
        tax_percent: float = 0,
        global_discount: float | None = None,
        shipping: float | None = None,
        shipping_included: bool | None = None,
    ) -> None:
        """Calcule les totaux du devis.

        - ``amount_untaxed`` : somme des sous-totaux de lignes (après
          remises par ligne)
        - ``discount_amount`` : remise globale (montant fixe)
        - ``tax_amount``     : TVA appliquée sur (HT − remise globale)
        - ``shipping_included``: expédition offerte → ``shipping_amount`` = 0
        - ``shipping_amount``: frais d'expédition forfaitaires
        - ``amount_total``   : HT − remise globale + TVA + expédition

        L'expédition est ajoutée **après** la remise globale : elle n'est donc
        jamais remisée (et n'entre pas dans l'assiette de TVA), ce qui la place
        juste avant le total sur le document. Quand elle est « incluse »
        (port offert), le montant est forcé à 0 : le document imprime
        « Expédition : Incluse » sans rien ajouter au total.
        """
        untaxed = sum(float(l.subtotal or 0) for l in quote.lines)
        discount = max(float(global_discount or 0), 0)
        included = bool(
            shipping_included
            if shipping_included is not None
            else getattr(quote, "shipping_included", False)
        )
        shipping_cost = (
            0.0
            if included
            else max(
                float(
                    shipping if shipping is not None else quote.shipping_amount or 0
                ),
                0,
            )
        )
        base = max(untaxed - discount, 0)
        tax = base * float(tax_percent or 0) / 100

        quote.amount_untaxed = untaxed
        quote.discount_amount = discount
        quote.shipping_included = included
        quote.shipping_amount = shipping_cost
        quote.tax_amount = tax
        quote.amount_total = base + tax + shipping_cost

    @staticmethod
    def _merge_metadata(
        quote: Quote,
        payment_term: str | None,
        customer_reference: str | None,
    ) -> None:
        """Stocke payment_term / customer_reference dans metadata_json."""
        meta = dict(quote.metadata_json or {})
        if payment_term is not None:
            meta["payment_term"] = payment_term
        if customer_reference is not None:
            meta["customer_reference"] = customer_reference
        quote.metadata_json = meta

    async def create_quote(
        self,
        data: QuoteCreate,
        current_user: Any | None = None,
        *,
        origin: str | None = None,
    ) -> Quote:
        """Crée un devis. ``origin`` : ``ai`` ou ``site`` (historique)."""
        reference = await self.sequences.next_value("quote", "DEV")
        quote_date = data.quote_date or date.today()
        valid_until = data.valid_until
        if valid_until is None:
            # Validité par défaut : 1 mois après la date d'émission.
            valid_until = _plus_one_month(quote_date)
        quote = Quote(
            reference=reference,
            partner_id=data.partner_id,
            site_id=data.site_id,
            billing_address=_clean_text(data.billing_address),
            salesperson_id=await _resolve_salesperson_id(
                self.session, data.salesperson_id, current_user
            ),
            quote_date=quote_date,
            valid_until=valid_until,
            currency_code=data.currency_code,
            notes=data.notes,
            terms=data.terms,
        )
        for line_data in data.lines:
            prepared = await prepare_line_data(self.session, line_data)
            quote.lines.append(build_quote_line(prepared))
        self._merge_metadata(quote, data.payment_term, data.customer_reference)
        # Le taux de TVA pilote le recalcul des totaux à chaque réouverture :
        # stocké comme lors d'une mise à jour, sinon un devis rouvert
        # repartirait à 0 % — et l'enregistrement automatique effacerait la TVA.
        meta = dict(quote.metadata_json or {})
        meta["tax_percent"] = data.tax_percent
        quote.metadata_json = meta
        self._recompute_totals(
            quote,
            data.tax_percent,
            data.discount_amount,
            data.shipping_amount,
            data.shipping_included,
        )

        # Le document hérite du tenant de son partenaire
        if quote.company_id is None:
            partner = await self.session.get(Partner, data.partner_id)
            if partner is None:
                raise ValueError(f"Client {data.partner_id} introuvable")
            quote.company_id = partner.company_id
        for line in quote.lines:
            line.company_id = quote.company_id

        quote.created_by = getattr(current_user, "id", None)
        self.session.add(quote)
        await document_history.record_created(
            self.session, "quote", quote, origin=origin
        )
        await self.session.commit()

        # Recharge avec lignes + coupes (évite les lazy-loads async non awaités)
        result = await self.session.execute(
            select(Quote)
            .options(
                selectinload(Quote.lines).selectinload(QuoteLine.cuts)
            )
            .where(Quote.id == quote.id)
        )
        quote = result.scalar_one()

        await event_bus.emit(
            "sales.quote.created", {"quote_id": quote.id, "reference": reference}
        )
        return quote

    async def get_quote(self, quote_id: int) -> Quote | None:
        return await self.session.get(Quote, quote_id)

    async def update_quote(
        self,
        quote_id: int,
        data: QuoteUpdate,
        current_user: Any | None = None,
        *,
        origin: str | None = None,
    ) -> Quote:
        """Met à jour un devis — autorisé uniquement au statut brouillon.

        Si ``data.lines`` est fourni, toutes les lignes existantes sont
        remplacées (coupes BAC comprises) et les totaux recalculés.
        """
        quote = await self.session.get(Quote, quote_id)
        if quote is None:
            raise ValueError(f"Devis {quote_id} introuvable")
        if quote.status != "draft":
            raise ValueError(
                "Seul un devis au statut « brouillon » peut être modifié."
            )
        before = await document_history.snapshot(self.session, quote)

        if data.partner_id is not None:
            quote.partner_id = data.partner_id
        if data.site_id is not None:
            quote.site_id = data.site_id
        if "billing_address" in data.model_fields_set:
            quote.billing_address = _clean_text(data.billing_address)
        if data.quote_date is not None:
            quote.quote_date = data.quote_date
        if data.valid_until is not None:
            quote.valid_until = data.valid_until
        if data.currency_code is not None:
            quote.currency_code = data.currency_code
        if data.notes is not None:
            quote.notes = data.notes
        if data.terms is not None:
            quote.terms = data.terms
        if data.salesperson_id is not None:
            quote.salesperson_id = await _resolve_salesperson_id(
                self.session, data.salesperson_id, current_user
            )
        if data.payment_term is not None or data.customer_reference is not None:
            self._merge_metadata(
                quote, data.payment_term, data.customer_reference
            )

        recompute = False
        if data.lines is not None:
            # Remplace l'ensemble des lignes (cascade delete-orphan sur coupes)
            quote.lines.clear()
            await self.session.flush()
            for line_data in data.lines:
                prepared = await prepare_line_data(self.session, line_data)
                line = build_quote_line(prepared)
                line.company_id = quote.company_id
                quote.lines.append(line)
            recompute = True

        # Remise globale / TVA / expédition modifiables seules
        if (
            data.discount_amount is not None
            or data.tax_percent is not None
            or data.shipping_amount is not None
            or data.shipping_included is not None
            or recompute
        ):
            self._recompute_totals(
                quote,
                data.tax_percent
                if data.tax_percent is not None
                else (quote.metadata_json or {}).get("tax_percent", 0),
                data.discount_amount
                if data.discount_amount is not None
                else float(quote.discount_amount or 0),
                data.shipping_amount
                if data.shipping_amount is not None
                else float(quote.shipping_amount or 0),
                data.shipping_included
                if data.shipping_included is not None
                else bool(quote.shipping_included),
            )
            if data.tax_percent is not None:
                meta = dict(quote.metadata_json or {})
                meta["tax_percent"] = data.tax_percent
                quote.metadata_json = meta

        await document_history.record_update(
            self.session, "quote", quote, before, origin=origin
        )
        await self.session.commit()

        result = await self.session.execute(
            select(Quote)
            .options(selectinload(Quote.lines).selectinload(QuoteLine.cuts))
            .where(Quote.id == quote.id)
        )
        return result.scalar_one()

    async def delete_quote(
        self, quote_id: int, user_id: int | None = None
    ) -> None:
        """Supprime un devis — brouillon uniquement (cascade).

        Garde-fous :
        - statut ``draft`` (après retour en brouillon du devis confirmé) ;
        - aucune commande rattachée (FK ``sales_orders.quote_id``) ;
        - donc, si confirmé, facture annulée/détachée ou supprimée et
          bons de livraison supprimés avant (vérification active ici).
        """
        quote = await self.session.get(Quote, quote_id)
        if quote is None:
            raise ValueError(f"Devis {quote_id} introuvable")
        if quote.status != "draft":
            raise ValueError(
                "Seul un devis au statut « brouillon » peut être supprimé."
            )

        from app.modules.invoicing.models.invoice import Invoice

        orders = list((await self.session.execute(
            select(SalesOrder).where(SalesOrder.quote_id == quote.id)
        )).scalars().all())
        if orders:
            active = (await self.session.execute(
                select(Invoice.reference)
                .where(
                    Invoice.order_id.in_([o.id for o in orders]),
                    Invoice.status.notin_(["cancelled", "credit"]),
                )
                .limit(5)
            )).scalars().all()
            if active:
                raise ValueError(
                    "Impossible : une facture active est rattachée à ce "
                    "devis (" + ", ".join(active) + ") — annulez-la d'abord."
                )
            raise ValueError(
                "Impossible : des commandes sont encore rattachées à ce "
                "devis — supprimez-les d'abord."
            )

        from app.core.services.audit_service import AuditService

        await AuditService(self.session).log(
            "quote.deleted",
            "quote",
            quote.id,
            company_id=quote.company_id,
            user_id=user_id,
            old_values={
                "reference": quote.reference,
                "status": quote.status,
                "partner_id": quote.partner_id,
                "amount_total": float(quote.amount_total or 0),
            },
        )
        await self.session.delete(quote)  # cascade lines + cuts
        await self.session.commit()

    async def cancel_quote(self, quote_id: int) -> Quote:
        """Annule un devis confirmé et pas encore facturé (stock libéré).

        Le devis annulé garde son contenu : ``back_to_draft`` le rouvre.
        """
        quote = await self.session.get(Quote, quote_id)
        if quote is None:
            raise ValueError(f"Devis {quote_id} introuvable")
        if quote.status != "confirmed":
            raise ValueError("Seul un devis confirmé peut être annulé.")
        await self._undo_confirmation(quote)
        quote.status = "cancelled"
        await document_history.record(self.session, "quote", quote, "cancelled")
        await self.session.commit()
        await event_bus.emit("sales.quote.cancelled", {"quote_id": quote.id})
        return await self._reload(quote.id)

    async def back_to_draft(self, quote_id: int) -> Quote:
        """Remet au brouillon un devis annulé, ou confirmé (alors défait)."""
        quote = await self.session.get(Quote, quote_id)
        if quote is None:
            raise ValueError(f"Devis {quote_id} introuvable")
        if quote.status == "confirmed":
            await self._undo_confirmation(quote)
        elif quote.status != "cancelled":
            raise ValueError(
                "Seul un devis annulé ou confirmé peut être remis au brouillon."
            )
        quote.status = "draft"
        await document_history.record(self.session, "quote", quote, "back_to_draft")
        await self.session.commit()
        await event_bus.emit("sales.quote.back_to_draft", {"quote_id": quote.id})
        return await self._reload(quote.id)

    async def _undo_confirmation(self, quote: Quote) -> None:
        """Défait la confirmation d'un devis, sans valider la transaction.

        - annule la commande générée à la confirmation et libère le stock
          qu'elle réservait
        - annule le bon de commande fournisseur s'il n'est pas encore confirmé
        - refuse si une facture / un bon de livraison y est déjà rattaché, ou
          si la commande a dépassé le stade « confirmée »
        """
        from app.modules.delivery.models.delivery import DeliveryNote
        from app.modules.invoicing.models.invoice import Invoice

        # Commandes générées depuis ce devis
        result = await self.session.execute(
            select(SalesOrder).where(SalesOrder.quote_id == quote.id)
        )
        orders = list(result.scalars().all())

        for order in orders:
            if order.status not in ("draft", "confirmed"):
                raise ValueError(
                    "Impossible : la commande liée à ce devis est déjà "
                    f"avancée (statut : {order.status})."
                )
            inv = await self.session.execute(
                select(Invoice).where(Invoice.order_id == order.id).limit(1)
            )
            if inv.scalar_one_or_none() is not None:
                raise ValueError(
                    "Impossible : une facture est liée à ce devis. "
                    "Annulez d'abord la facture."
                )
            dlv = await self.session.execute(
                select(DeliveryNote).where(DeliveryNote.order_id == order.id).limit(1)
            )
            if dlv.scalar_one_or_none() is not None:
                raise ValueError(
                    "Impossible : un bon de livraison est lié à ce devis. "
                    "Annulez d'abord le bon de livraison."
                )

        # Libère le stock réservé puis supprime la commande (cascade lines+cuts)
        from app.modules.stock.services.stock_service import StockService

        stock_service = StockService(self.session)
        for order in orders:
            await stock_service.release_order(order.id)
            await self.session.delete(order)

        # Un bon de commande encore en préparation ne correspond plus au devis.
        from app.modules.purchases.models import PurchaseOrder

        await self.session.execute(
            update(PurchaseOrder)
            .where(
                PurchaseOrder.origin_quote_id == quote.id,
                PurchaseOrder.status.in_(("draft", "pending")),
            )
            .values(status="cancelled", cancelled_at=datetime.utcnow())
        )

    async def _reload(self, quote_id: int) -> Quote:
        result = await self.session.execute(
            select(Quote)
            .options(selectinload(Quote.lines).selectinload(QuoteLine.cuts))
            .where(Quote.id == quote_id)
        )
        return result.scalar_one()


    @staticmethod
    def _filtered(
        stmt: Select,
        partner_id: int | None = None,
        q: str | None = None,
        status: str | None = None,
    ) -> Select:
        if partner_id:
            stmt = stmt.where(Quote.partner_id == partner_id)
        if status:
            stmt = stmt.where(Quote.status == status)
        return search_documents(stmt, Quote, q)

    async def list_quotes(
        self, skip: int = 0, limit: int = 100, **filters: Any
    ) -> list[Quote]:
        """Devis, plus récents d'abord. Filtres : ``partner_id``, ``q``, ``status``."""
        stmt = (
            self._filtered(select(Quote), **filters)
            .options(*light_lines(Quote.lines, QuoteLine))
            .order_by(Quote.id.desc())
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_quotes(self, **filters: Any) -> int:
        """Nombre de devis correspondant aux mêmes filtres."""
        stmt = self._filtered(select(Quote.id), **filters)
        return int(await self.session.scalar(count_query(stmt)) or 0)

    async def _find_order_for_quote(self, quote_id: int) -> SalesOrder | None:
        """Commande déjà générée par ce devis (la plus récente, hors annulée)."""
        result = await self.session.execute(
            select(SalesOrder)
            .options(
                selectinload(SalesOrder.lines).selectinload(SalesOrderLine.cuts)
            )
            .where(SalesOrder.quote_id == quote_id, SalesOrder.status != "cancelled")
            .order_by(SalesOrder.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _confirm_pending_order(
        self, order: SalesOrder, *, credit_override: bool, user_id: int | None
    ) -> SalesOrder:
        """Confirme la commande d'un devis restée au brouillon.

        Cas d'une commande remise au brouillon pour correction. Une commande
        déjà facturée ou livrée (parcours antérieur) n'est pas touchée : sa
        marchandise a pu sortir, la réserver maintenant fausserait le stock.
        """
        from app.modules.sales.services.order_service import OrderService

        orders = OrderService(self.session)
        try:
            await orders.assert_no_linked_document(order)
        except ValueError:
            return order
        await orders.confirm_order(
            order.id, credit_override=credit_override, user_id=user_id
        )
        return order

    async def confirm_quote(
        self,
        quote_id: int,
        *,
        credit_override: bool = False,
        user_id: int | None = None,
    ) -> SalesOrder:
        """Convertit un devis en commande client **confirmée**.

        La validation du devis est l'engagement du client : la commande est
        confirmée dans la même transaction (plafond de crédit, réservation du
        stock, besoins d'achat). Si le plafond est dépassé, rien n'est créé et
        le devis reste au brouillon.

        **Idempotent** : un devis déjà confirmé conserve sa commande — un
        second appel renvoie la commande existante au lieu d'en créer une
        nouvelle.  Le bouton « Confirmer » peut donc être recliqué sans risque
        et le parcours « Créer facture » réutilise toujours la même commande.
        """
        quote = (
            await self.session.execute(
                select(Quote)
                .where(Quote.id == quote_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        if quote is None:
            raise ValueError(f"Devis {quote_id} introuvable")
        if quote.status == "cancelled":
            raise ValueError(
                "Ce devis est annulé. Remettez-le en devis avant de le confirmer."
            )

        if quote.status != "draft":
            existing = await self._find_order_for_quote(quote.id)
            if existing is not None:
                if existing.status == "draft":
                    return await self._confirm_pending_order(
                        existing, credit_override=credit_override, user_id=user_id
                    )
                return existing

        order = SalesOrder(
            reference=await self.sequences.next_value("order", "COM"),
            partner_id=quote.partner_id,
            site_id=quote.site_id,
            billing_address=quote.billing_address,
            quote_id=quote.id,
            currency_code=quote.currency_code,
            salesperson_id=quote.salesperson_id,
        )
        for ql in quote.lines:
            order.lines.append(build_order_line_from_quote(ql))

        order.amount_untaxed = quote.amount_untaxed
        order.discount_amount = quote.discount_amount
        order.tax_amount = quote.tax_amount
        # Les frais d'expédition suivent le devis : le total de la commande
        # reste cohérent avec celui du devis (HT − remise + TVA + expédition).
        # Une expédition « incluse » n'ajoute rien : aucun frais à reporter.
        order.shipping_amount = (
            0.0 if quote.shipping_included else float(quote.shipping_amount or 0)
        )
        order.amount_total = quote.amount_total
        # La commande hérite du tenant du devis
        order.company_id = quote.company_id
        for line in order.lines:
            line.company_id = order.company_id

        quote.status = "confirmed"
        order.created_by = get_current_actor()[0]
        self.session.add(order)
        await self.session.flush()
        await document_history.record(
            self.session, "quote", quote, "confirmed", order=order.reference
        )
        await document_history.record_created(
            self.session, "order", order, quote=quote.reference
        )

        from app.modules.sales.services.order_service import OrderService

        await OrderService(self.session).confirm_order(
            order.id, credit_override=credit_override, user_id=user_id
        )

        # Recharge la commande avec lignes + coupes
        result = await self.session.execute(
            select(SalesOrder)
            .options(
                selectinload(SalesOrder.lines).selectinload(SalesOrderLine.cuts)
            )
            .where(SalesOrder.id == order.id)
        )
        order = result.scalar_one()

        await event_bus.emit(
            "sales.quote.confirmed", {"quote_id": quote.id}
        )
        await event_bus.emit(
            "sales.order.created",
            {"order_id": order.id, "reference": order.reference},
        )
        return order