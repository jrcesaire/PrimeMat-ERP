"""Service de relance des impayés (lot L5).

Trois responsabilités, volontairement séparées :

1. **lire la configuration** (paliers, canal, activation) depuis les
   paramètres en base, avec repli sur les valeurs par défaut ;
2. **calculer la file de relances** : quelles factures échues méritent une
   relance aujourd'hui — la décision elle-même vit dans `dunning_rules` et est
   couverte par des tests unitaires ;
3. **journaliser** une relance, de façon idempotente.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.dunning_event import DunningEvent
from sqlalchemy.orm import selectinload

from app.core.services.setting_service import SettingService
from app.modules.invoicing.models.invoice import Invoice
from app.modules.invoicing.services.dunning_rules import (
    DEFAULT_LEVELS,
    aging_bucket,
    days_overdue,
    level_for,
    normalize_levels,
    should_remind,
)
from app.shared.enums import InvoiceStatus

logger = logging.getLogger(__name__)

#: Statuts pour lesquels une facture peut encore être relancée.
#: Un brouillon n'a pas été envoyé ; une facture annulée ou soldée n'est plus
#: un impayé. Les statuts sont énumérés (et non « tout sauf ») : ajouter un
#: statut au modèle ne doit pas créer de relances par accident.
OPEN_STATUSES: tuple[str, ...] = (
    InvoiceStatus.POSTED.value,
    InvoiceStatus.PARTIALLY_PAID.value,
)

#: Canaux acceptés pour `dunning_channel`.
CHANNEL_QUEUE = "queue"
CHANNEL_EMAIL = "email"
CHANNEL_WHATSAPP = "whatsapp_cloud"
VALID_CHANNELS = (CHANNEL_QUEUE, CHANNEL_EMAIL, CHANNEL_WHATSAPP)


def _as_bool(value: Any, default: bool = False) -> bool:
    """Interprète un paramètre pouvant être booléen ou textuel."""
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    return str(value).strip().lower() in {"1", "true", "oui", "yes", "on"}


def _as_levels(sent_level: int | None) -> tuple[int, ...]:
    """Historique au format attendu par `should_remind` (palier max envoyé)."""
    return (sent_level,) if sent_level else ()


@dataclass(frozen=True)
class DunningSettings:
    """Configuration effective des relances."""

    enabled: bool = True
    levels: tuple[int, ...] = DEFAULT_LEVELS
    channel: str = CHANNEL_QUEUE
    template: str = ""

    @property
    def automatic(self) -> bool:
        """Les relances partent-elles sans intervention humaine ?"""
        return self.enabled and self.channel in (CHANNEL_EMAIL, CHANNEL_WHATSAPP)


class DunningService:
    """Calcul de la file de relances et journalisation."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------ #
    # Configuration
    # ------------------------------------------------------------------ #
    async def settings(self) -> DunningSettings:
        """Paramètres effectifs — base, puis valeurs par défaut."""
        service = SettingService(self.session)
        enabled = await service.get("dunning_enabled", True)
        levels = await service.get("dunning_levels", "3,7,15")
        channel = await service.get("dunning_channel", CHANNEL_QUEUE)
        template = await service.get("dunning_template", "")

        normalized_channel = str(channel or CHANNEL_QUEUE).strip().lower()
        if normalized_channel not in VALID_CHANNELS:
            logger.warning(
                "Canal de relance inconnu %r — repli sur la file d'actions",
                channel,
            )
            normalized_channel = CHANNEL_QUEUE

        return DunningSettings(
            enabled=_as_bool(enabled, True),
            levels=normalize_levels(levels),
            channel=normalized_channel,
            template=str(template or "").strip(),
        )

    # ------------------------------------------------------------------ #
    # File de relances
    # ------------------------------------------------------------------ #
    async def sent_history(self, invoice_ids: list[int]) -> dict[int, dict]:
        """Palier maximal déjà envoyé et date du dernier envoi, par facture."""
        if not invoice_ids:
            return {}
        stmt = select(
            DunningEvent.invoice_id, DunningEvent.level, DunningEvent.sent_on
        ).where(DunningEvent.invoice_id.in_(invoice_ids))
        history: dict[int, dict] = {}
        for invoice_id, level, sent_on in (await self.session.execute(stmt)).all():
            entry = history.setdefault(
                invoice_id, {"max_level": 0, "last_sent_on": None}
            )
            entry["max_level"] = max(entry["max_level"], int(level))
            if entry["last_sent_on"] is None or sent_on > entry["last_sent_on"]:
                entry["last_sent_on"] = sent_on
        return history

    async def queue(self, today: date | None = None) -> list[dict]:
        """Factures échues à relancer maintenant.

        Une facture n'apparaît qu'**une fois par palier** : si la tâche n'a pas
        tourné pendant 20 jours, elle est relancée une seule fois, au palier le
        plus élevé atteint — pas trois fois d'affilée.
        """
        config = await self.settings()
        if not config.enabled:
            return []

        reference_day = today or date.today()
        # On ne charge que les factures ayant atteint le plus petit palier :
        # inutile de lire tout l'encours pour n'en garder qu'une partie.
        oldest_due = reference_day - timedelta(days=min(config.levels))

        stmt = (
            select(Invoice)
            .where(
                Invoice.status.in_(OPEN_STATUSES),
                Invoice.due_date.is_not(None),
                Invoice.due_date <= oldest_due,
                Invoice.amount_total > Invoice.paid_amount,
            )
            # Le client est nécessaire à l'écran (nom, téléphone, e-mail) : une
            # seconde requête groupée évite un accès paresseux par facture.
            .options(selectinload(Invoice.partner))
            .order_by(Invoice.due_date.asc(), Invoice.id.asc())
        )
        invoices = list((await self.session.execute(stmt)).scalars().all())
        if not invoices:
            return []

        history = await self.sent_history([invoice.id for invoice in invoices])

        candidates: list[dict] = []
        for invoice in invoices:
            days = days_overdue(invoice.due_date, reference_day)
            level = level_for(days, config.levels)
            if level is None:
                continue
            entry = history.get(invoice.id, {})
            sent_level = entry.get("max_level") or None
            if not should_remind(days, config.levels, _as_levels(sent_level)):
                continue

            amount_total = float(invoice.amount_total or 0)
            amount_due = amount_total - float(invoice.paid_amount or 0)
            partner = invoice.partner
            candidates.append(
                {
                    "invoice_id": invoice.id,
                    "reference": invoice.reference,
                    "partner_id": invoice.partner_id,
                    "partner_name": partner.name if partner else None,
                    "partner_phone": partner.phone if partner else None,
                    "partner_email": partner.email if partner else None,
                    "due_date": invoice.due_date,
                    "days_overdue": days,
                    "bucket": aging_bucket(days),
                    "amount_total": amount_total,
                    "amount_due": amount_due,
                    "level": level,
                    "sent_level": sent_level,
                    "last_sent_on": entry.get("last_sent_on"),
                }
            )
        return candidates

    # ------------------------------------------------------------------ #
    # Journal
    # ------------------------------------------------------------------ #
    async def record(
        self,
        invoice_id: int,
        level: int,
        *,
        channel: str = CHANNEL_QUEUE,
        note: str | None = None,
        user_id: int | None = None,
        delivery_id: int | None = None,
        sent_on: date | None = None,
    ) -> DunningEvent | None:
        """Journalise une relance ; ``None`` si elle existe déjà.

        L'idempotence est assurée deux fois : par une lecture préalable (cas
        normal, message clair) et par la contrainte unique de la table (cas de
        deux workers concurrents).
        """
        day = sent_on or date.today()
        existing = await self.session.scalar(
            select(DunningEvent.id).where(
                DunningEvent.invoice_id == invoice_id,
                DunningEvent.level == level,
                DunningEvent.sent_on == day,
            )
        )
        if existing:
            return None

        # La relance appartient à l'entreprise de la facture : sans elle, la base
        # refuse la ligne et l'erreur passerait pour une relance déjà faite.
        company_id = await self.session.scalar(
            select(Invoice.company_id).where(Invoice.id == invoice_id)
        )
        event = DunningEvent(
            company_id=company_id,
            invoice_id=invoice_id,
            level=level,
            sent_on=day,
            channel=channel,
            note=note,
            created_by_id=user_id,
            delivery_id=delivery_id,
        )
        self.session.add(event)
        try:
            await self.session.commit()
        except IntegrityError:
            # Rejeu concurrent : la contrainte a fait son travail.
            await self.session.rollback()
            return None
        await self.session.refresh(event)
        return event

    async def history(self, invoice_id: int) -> list[DunningEvent]:
        """Relances déjà adressées pour une facture (plus récentes d'abord)."""
        stmt = (
            select(DunningEvent)
            .where(DunningEvent.invoice_id == invoice_id)
            .order_by(DunningEvent.sent_on.desc(), DunningEvent.level.desc())
        )
        return list((await self.session.execute(stmt)).scalars().all())
