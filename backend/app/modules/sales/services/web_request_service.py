"""Demandes de devis du site : réception, suivi et création du devis."""
from __future__ import annotations

from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenant import get_current_agency
from app.modules.catalogue.models.product import Product
from app.modules.crm.models.partner import Partner
from app.modules.crm.schemas import PartnerCreate
from app.modules.crm.services.crm_service import CrmService
from app.modules.sales.models.quote import Quote
from app.modules.sales.models.web_request import WebRequest
from app.modules.sales.schemas import QuoteCreate, QuoteLineCreate
from app.modules.sales.services.quote_service import QuoteService, prepare_line_data
from app.shared.phone import normalize_phone

#: Demandes qui attendent encore une action.
OPEN_STATUSES = ("new", "in_progress")

_CHANNELS = {"email": "e-mail", "whatsapp": "WhatsApp", "phone": "téléphone"}


class WebRequestService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def receive(self, company_id: int, data: dict[str, Any]) -> tuple[WebRequest, bool]:
        """Enregistre une demande. Déjà reçue, elle est renvoyée telle quelle.

        Même référence mais autre date : c'est une autre demande (numérotation
        du site repartie de zéro). La taire ferait perdre un client.
        """
        existing = await self._by_reference(company_id, data["reference"])
        if existing is not None:
            if existing.requested_at != data["requested_at"]:
                raise ValueError(f"La référence {data['reference']} désigne déjà une autre demande.")
            return existing, False
        request = WebRequest(company_id=company_id, status="new", **data)
        self.session.add(request)
        try:
            await self.session.commit()
        except IntegrityError:
            # Deux envois simultanés de la même demande : le premier l'emporte.
            await self.session.rollback()
            existing = await self._by_reference(company_id, data["reference"])
            if existing is None:
                raise
            return existing, False
        return request, True

    async def _by_reference(self, company_id: int, reference: str) -> WebRequest | None:
        return (await self.session.execute(
            select(WebRequest).where(
                WebRequest.company_id == company_id, WebRequest.reference == reference
            )
        )).unique().scalar_one_or_none()

    # ------------------------------------------------------------------ #
    @staticmethod
    def _filtered(statement: Select, status: str | None, q: str | None) -> Select:
        if status == "open":
            statement = statement.where(WebRequest.status.in_(OPEN_STATUSES))
        elif status:
            statement = statement.where(WebRequest.status == status)
        if q and q.strip():
            like = f"%{q.strip()}%"
            statement = statement.where(or_(
                WebRequest.reference.ilike(like), WebRequest.full_name.ilike(like),
                WebRequest.company_name.ilike(like), WebRequest.phone.ilike(like),
                WebRequest.email.ilike(like), WebRequest.city.ilike(like),
            ))
        return statement

    async def list(
        self, *, status: str | None, q: str | None, skip: int, limit: int
    ) -> tuple[list[WebRequest], int]:
        rows = await self.session.execute(
            self._filtered(select(WebRequest), status, q)
            .order_by(WebRequest.requested_at.desc(), WebRequest.id.desc())
            .offset(skip).limit(limit)
        )
        total = await self.session.scalar(
            self._filtered(select(func.count(WebRequest.id)), status, q)
        )
        return list(rows.unique().scalars()), int(total or 0)

    async def get(self, request_id: int, *, lock: bool = False) -> WebRequest:
        statement = select(WebRequest).where(WebRequest.id == request_id)
        if lock:
            statement = statement.with_for_update(of=WebRequest).execution_options(
                populate_existing=True
            )
        request = (await self.session.execute(statement)).unique().scalar_one_or_none()
        if request is None:
            raise LookupError("Demande introuvable")
        return request

    async def set_status(self, request_id: int, status: str) -> WebRequest:
        request = await self.get(request_id, lock=True)
        if request.quote is not None:
            raise ValueError("Un devis répond déjà à cette demande : suivez ce devis.")
        request.status = status
        await self.session.commit()
        return request

    # ------------------------------------------------------------------ #
    async def create_quote(self, request_id: int, user: Any) -> Quote:
        """Devis brouillon tiré de la demande ; un second appel rend le même."""
        request = await self.get(request_id)
        if request.quote is not None:
            return request.quote
        partner_id = await self._partner_id(request)
        # Verrou repris après la création éventuelle du client, qui valide.
        request = await self.get(request_id, lock=True)
        if request.quote is not None:
            return request.quote

        quote = await QuoteService(self.session).create_quote(
            QuoteCreate(
                partner_id=partner_id,
                customer_reference=request.reference,
                notes=self._notes(request),
                lines=[await self._line(request.company_id, item) for item in request.items],
            ),
            current_user=user,
            origin="site",
        )
        request.quote_id = quote.id
        request.status = "quoted"
        await self.session.commit()
        return quote

    async def _partner_id(self, request: WebRequest) -> int:
        """Client connu au même téléphone, sinon au même e-mail, sinon créé."""
        rows = (await self.session.execute(
            select(Partner.id, Partner.phone, Partner.email).where(
                Partner.company_id == request.company_id,
                Partner.role.in_(("client", "both")),
                Partner.is_active.is_(True),
            ).order_by(Partner.id)
        )).all()
        phone = normalize_phone(request.phone).value
        email = (request.email or "").strip().lower()
        for partner_id, known, _ in rows:
            if phone and known and normalize_phone(known).value == phone:
                return partner_id
        for partner_id, _, known in rows:
            if email and (known or "").strip().lower() == email:
                return partner_id

        partner = await CrmService(self.session).create_partner(
            PartnerCreate(
                name=request.company_name or request.full_name,
                role="client",
                entity_type={"company": "company", "professional": "professional"}.get(
                    request.customer_type or "", "individual"
                ),
                phone=request.phone,
                email=request.email,
            ),
            company_id=request.company_id,
        )
        return partner.id

    async def _product_by_id(self, company_id: int, product_id: int | None) -> Product | None:
        """Produit choisi sur le site, dans la version de l'établissement actif."""
        if not product_id:
            return None
        return (await self.session.execute(
            select(Product).where(
                Product.company_id == company_id,
                Product.status != "archived",
                or_(
                    Product.id == product_id,
                    (Product.override_of_id == product_id)
                    & (Product.agency_id == get_current_agency()),
                ),
            ).order_by(Product.override_of_id.is_(None)).limit(1)
        )).scalar_one_or_none()

    async def _line(self, company_id: int, item: dict[str, Any]) -> QuoteLineCreate:
        """Article demandé, sinon celui de même référence, sinon ligne libre."""
        quantity = float(item["quantity"])
        unit = item.get("unit_label") or item.get("unit_code") or ""
        asked = f"Demandé : {quantity:g} {unit}".replace(".", ",").strip()
        note = item.get("note")
        reference = (item.get("product_reference") or "").strip()
        product = await self._product_by_id(company_id, item.get("product_id"))
        if product is None and reference:
            product = (await self.session.execute(
                select(Product).where(
                    Product.company_id == company_id, Product.reference == reference,
                    Product.status != "archived",
                ).order_by(Product.id).limit(1)
            )).scalar_one_or_none()
        if product is not None:
            # Au mètre, les coupes restent à saisir : la demande est rappelée.
            by_length = product.sale_mode in ("length", "dual")
            details = [part for part in (asked if by_length else None, note) if part]
            line = QuoteLineCreate(
                product_id=product.id, quantity=quantity, sell_by_length=by_length,
                unit="ml" if by_length else None,
                description=" — ".join(details)[:500] or None,
            )
            try:
                return await prepare_line_data(self.session, line)
            except ValueError:
                pass  # article non vendable ici : ligne libre
        name = item["product_name"] + (f" (réf. {reference})" if reference else "")
        return QuoteLineCreate(
            description=" — ".join(part for part in (name, asked, note) if part)[:500], quantity=quantity,
            unit=str(unit)[:20] or None,
        )

    @staticmethod
    def _notes(request: WebRequest) -> str:
        place = " — ".join(p for p in (request.city, request.locality) if p)
        parts = [
            f"Demande du site {request.reference}",
            f"Contact : {request.full_name}, {request.phone}",
            f"Lieu : {place}" if place else None,
            f"Réponse souhaitée par {_CHANNELS[request.response_channel]}"
            if request.response_channel in _CHANNELS else None,
            f"Livraison demandée : {request.delivery_location or 'lieu à préciser'}"
            if request.delivery_requested else None,
            f"Observations : {request.notes}" if request.notes else None,
        ]
        return "\n".join(p for p in parts if p)[:2000]
