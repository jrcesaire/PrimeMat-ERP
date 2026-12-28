"""Partage public d'un devis et validation en ligne par le client.

Le lien porte un jeton aléatoire. La page n'expose que ce que le PDF montre
déjà au client : ni notes internes, ni coûts, ni marges.
"""
from __future__ import annotations

import hashlib
import json
import logging
import secrets
import shutil
import time
from contextlib import suppress
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.documents.engine import cut_label, line_qty_parts
from app.core.services import document_history
from app.core.services.audit_service import AuditService
from app.core.tenant import set_current_actor, set_current_agency, set_current_company
from app.modules.invoicing.models.invoice import Invoice
from app.modules.sales.models.order import SalesOrder
from app.modules.sales.models.quote import Quote, QuoteLine
from app.modules.sales.models.quote_share import QuoteShareLink
from app.modules.sales.services.quote_service import QuoteService

logger = logging.getLogger(__name__)

#: Durée pendant laquelle le PDF déjà produit est resservi (secondes).
_PDF_TTL = 900


class QuoteChangedError(ValueError):
    """Le devis a été modifié depuis que le client a ouvert la page."""


def quote_content(quote: Quote) -> dict[str, Any]:
    """Contenu du devis vu par le client."""
    lines = []
    for line in quote.lines:
        quantity, unit = line_qty_parts(line)
        lines.append({
            "section": line.section_name or None,
            "name": (line.product.name if line.product else line.description) or "Produit",
            "variant": line.variant_name,
            "description": line.description if line.product else None,
            "cuts": [cut_label(cut) for cut in line.cuts],
            "quantity": quantity.removesuffix(",00"),
            "unit": unit,
            "unit_price": float(line.unit_price or 0),
            "discount_percent": float(line.discount_percent or 0),
            "subtotal": float(line.subtotal or 0),
        })
    return {
        "reference": quote.reference,
        "customer": quote.partner.name if quote.partner else None,
        "quote_date": quote.quote_date.isoformat() if quote.quote_date else None,
        "valid_until": quote.valid_until.isoformat() if quote.valid_until else None,
        "terms": quote.terms,
        "lines": lines,
        "amount_untaxed": float(quote.amount_untaxed or 0),
        "discount_amount": float(quote.discount_amount or 0),
        "tax_amount": float(quote.tax_amount or 0),
        "shipping_amount": float(quote.shipping_amount or 0),
        "shipping_included": bool(quote.shipping_included),
        "amount_total": float(quote.amount_total or 0),
    }


def quote_version(content: dict[str, Any]) -> str:
    """Empreinte du contenu : l'accord porte sur ce qui a été lu."""
    return hashlib.sha256(
        json.dumps(content, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def public_state(quote: Quote, link: QuoteShareLink, version: str) -> str:
    """``open``, ``accepted`` (à finaliser), ``confirmed``, ``expired`` ou ``cancelled``."""
    if quote.status == "cancelled":
        return "cancelled"
    if quote.status != "draft":
        return "confirmed"
    if link.accepted_version == version:
        return "accepted"
    if quote.valid_until and quote.valid_until < date.today():
        return "expired"
    return "open"


class QuoteShareService:
    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------ #
    # Côté ERP
    # ------------------------------------------------------------------ #
    async def link_for(self, quote_id: int) -> QuoteShareLink | None:
        return (await self.session.execute(
            select(QuoteShareLink).where(QuoteShareLink.quote_id == quote_id)
        )).scalar_one_or_none()

    async def share(self, quote: Quote) -> QuoteShareLink:
        """Lien du devis, créé au besoin. Le repartager prolonge le même lien."""
        if not settings.public_links_enabled:
            raise ValueError("Le partage en ligne des devis est désactivé.")
        if quote.status == "cancelled":
            raise ValueError("Ce devis est annulé : remettez-le en devis avant de le partager.")
        if float(quote.amount_total or 0) <= 0:
            raise ValueError("Complétez les articles et les prix du devis avant de le partager.")
        if any(line.product_id is None for line in quote.lines):
            raise ValueError("Choisissez un article sur chaque ligne avant de partager ce devis.")
        link = await self.link_for(quote.id)
        # Prolonger un lien déjà ouvert n'est pas un événement de plus.
        opened = link is None or link.expires_at <= datetime.utcnow()
        if link is None:
            link = QuoteShareLink(
                quote_id=quote.id, company_id=quote.company_id,
                token=secrets.token_urlsafe(24),
            )
            self.session.add(link)
        link.expires_at = datetime.utcnow() + timedelta(days=settings.public_link_ttl_days)
        if opened:
            await document_history.record(self.session, "quote", quote, "shared")
        await self.session.commit()
        return link

    async def revoke(self, quote_id: int) -> None:
        """Rend l'adresse inutilisable ; un nouveau partage en crée une autre."""
        link = await self.link_for(quote_id)
        if link is None:
            return
        active = link.expires_at > datetime.utcnow()
        link.token = secrets.token_urlsafe(24)
        link.expires_at = datetime.utcnow()
        quote = await self.session.get(Quote, quote_id)
        if active and quote is not None:
            await document_history.record(self.session, "quote", quote, "share_revoked")
        await self.session.commit()

    async def pending_acceptances(self) -> list[tuple[QuoteShareLink, Quote]]:
        """Accords en ligne qui attendent encore une facture ou une correction."""
        invoiced = (
            select(Invoice.id)
            .join(SalesOrder, SalesOrder.id == Invoice.order_id)
            .where(SalesOrder.quote_id == Quote.id, Invoice.status != "cancelled")
        )
        rows = (await self.session.execute(
            select(QuoteShareLink, Quote)
            .join(Quote, Quote.id == QuoteShareLink.quote_id)
            .options(
                selectinload(Quote.lines).selectinload(QuoteLine.cuts),
                selectinload(Quote.partner),
            )
            .where(
                QuoteShareLink.accepted_at.is_not(None),
                Quote.status != "cancelled",
                ~invoiced.exists(),
            )
            .order_by(QuoteShareLink.accepted_at.desc())
            .limit(100)
        )).all()
        return [
            (link, quote) for link, quote in rows
            # Remis en préparation puis modifié : l'accord ne vaut plus.
            if quote.status != "draft"
            or link.accepted_version == quote_version(quote_content(quote))
        ]

    # ------------------------------------------------------------------ #
    # Côté client
    # ------------------------------------------------------------------ #
    async def open(self, token: str, *, lock: bool = False) -> tuple[QuoteShareLink, Quote]:
        """Lien et devis d'un jeton ; place la requête dans le bon établissement."""
        link = (await self.session.execute(
            select(QuoteShareLink).where(QuoteShareLink.token == token)
        )).scalar_one_or_none()
        if (
            not settings.public_links_enabled
            or link is None
            or link.expires_at <= datetime.utcnow()
        ):
            raise LookupError("Ce lien n'est plus valable.")
        statement = (
            select(Quote)
            .options(
                selectinload(Quote.lines).selectinload(QuoteLine.cuts),
                selectinload(Quote.partner),
                selectinload(Quote.company),
            )
            .where(Quote.id == link.quote_id)
        )
        if lock:
            statement = statement.with_for_update().execution_options(populate_existing=True)
        quote = (await self.session.execute(statement)).scalar_one_or_none()
        if quote is None:
            raise LookupError("Ce lien n'est plus valable.")
        set_current_company(quote.company_id)
        set_current_agency(quote.agency_id)
        return link, quote

    async def view(self, token: str) -> dict[str, Any]:
        link, quote = await self.open(token)
        payload = self._payload(link, quote)
        link.viewed_at = datetime.utcnow()
        await self.session.commit()
        return payload

    def _payload(self, link: QuoteShareLink, quote: Quote) -> dict[str, Any]:
        content = quote_content(quote)
        version = quote_version(content)
        state = public_state(quote, link, version)
        company = quote.company
        return {
            **content,
            "version": version,
            "state": state,
            "accepted_at": (
                link.accepted_at.isoformat() + "Z"
                if link.accepted_at and link.accepted_version == version else None
            ),
            "company": {
                "name": company.name,
                "logo": company.logo,
                "phone": company.phone,
                "email": company.email,
            },
        }

    async def pdf(self, token: str) -> tuple[Path, str]:
        """PDF du devis, gardé un quart d'heure : chaque rendu ouvre un navigateur."""
        from app.core.documents.engine import DocumentEngine

        link, quote = await self.open(token)
        engine = DocumentEngine()
        version = quote_version(quote_content(quote))
        folder = Path(engine.template_dir).parent / "generated"
        cached = folder / f"partage-{link.id}-{version[:20]}-{quote.status}.pdf"
        if not cached.exists() or time.time() - cached.stat().st_mtime > _PDF_TTL:
            rendered = await engine.arender_quote(quote.id)
            with suppress(OSError):
                for old in folder.glob(f"partage-{link.id}-*"):
                    old.unlink()
            partial = cached.with_suffix(f".{secrets.token_hex(4)}")
            shutil.copyfile(rendered, partial)
            partial.replace(cached)
        return cached, quote.reference

    async def accept(
        self, token: str, *, name: str, version: str, ip: str | None
    ) -> dict[str, Any]:
        """Enregistre l'accord du client, puis confirme le devis.

        Un blocage interne (plafond de crédit, article retiré) ne perd pas
        l'accord : il est gardé avec son motif et l'équipe termine dans l'ERP.
        """
        link, quote = await self.open(token, lock=True)
        content_version = quote_version(quote_content(quote))
        state = public_state(quote, link, content_version)
        if state in ("confirmed", "accepted"):
            return self._payload(link, quote)
        if state == "expired":
            raise ValueError("La validité de ce devis est dépassée. Demandez-nous un nouveau devis.")
        if state == "cancelled":
            raise ValueError("Ce devis a été annulé.")
        if version != content_version:
            raise QuoteChangedError("Ce devis vient d'être modifié. Relisez-le avant de le valider.")

        quote_id = quote.id
        set_current_actor(None, name[:200])
        await self._record(link, quote, name, content_version, ip)
        try:
            await QuoteService(self.session).confirm_quote(quote_id)
        except ValueError as exc:
            await self.session.rollback()
            logger.warning("Devis %s accepté en ligne, à confirmer : %s", quote_id, exc)
            link, quote = await self.open(token, lock=True)
            await self._record(link, quote, name, content_version, ip, reason=str(exc))
            await self.session.commit()
        link, quote = await self.open(token)
        return self._payload(link, quote)

    async def _record(
        self, link: QuoteShareLink, quote: Quote, name: str, version: str,
        ip: str | None, reason: str | None = None,
    ) -> None:
        link.accepted_at = datetime.utcnow()
        link.accepted_name = name
        link.accepted_ip = ip
        link.accepted_version = version
        link.blocked_reason = reason[:500] if reason else None
        await AuditService(self.session).log(
            "quote.accepted_online", "quote", quote.id, company_id=quote.company_id,
            new_values={
                "reference": quote.reference, "name": name, "ip": ip,
                "amount_total": float(quote.amount_total or 0), "blocked_reason": reason,
            },
        )
