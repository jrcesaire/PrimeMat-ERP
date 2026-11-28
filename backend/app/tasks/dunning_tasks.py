"""Tâches Celery de relance des impayés (lot L5).

Deux modes, décidés par le paramètre `dunning_channel` :

- **file d'actions** (`queue`, défaut) : la tâche ne fait que **préparer** la
  liste — aucun message ne part sans une action humaine ;
- **automatique** (`email`, `whatsapp_cloud`) : la tâche envoie via le
  dispatcher L3 (message libre si la fenêtre de 24 h est ouverte, modèle sinon)
  et journalise la relance.

La tâche est **idempotente** : `DunningService.record` ignore une relance déjà
enregistrée pour le même palier le même jour, et `queue()` ne propose que les
paliers non encore notifiés. Un rejeu du beat ne double donc aucun envoi.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date

from celery import shared_task

from app.core.database import AsyncSessionLocal

logger = logging.getLogger(__name__)


def reminder_message(
    reference: str,
    amount_due: float,
    days_overdue: int,
    level: int,
) -> str:
    """Message de relance rédigé une seule fois, réutilisable et testable.

    Volontairement factuel et non menaçant : le but est d'obtenir un paiement,
    pas de braquer un client qui paie de bonne foi avec du retard.
    """
    montant = f"{amount_due:,.0f}".replace(",", " ")
    return (
        f"Bonjour, notre facture {reference} d'un montant de {montant} FCFA "
        f"reste impayée ({days_overdue} jours de retard, relance n°{level}). "
        "Nous restons à votre disposition pour tout justificatif ou échéancier. "
        "Merci de votre confiance."
    )


async def _run(reference_day: str | None = None) -> dict:
    from app.modules.invoicing.models.invoice import Invoice
    from app.modules.invoicing.services.dunning_service import (
        CHANNEL_WHATSAPP,
        DunningService,
    )

    day = date.fromisoformat(reference_day) if reference_day else date.today()

    async with AsyncSessionLocal() as session:
        service = DunningService(session)
        config = await service.settings()

        if not config.enabled:
            logger.info("Relances désactivées — rien à faire")
            return {"status": "disabled", "candidates": 0, "sent": 0}

        candidates = await service.queue(today=day)

        if not config.automatic:
            logger.info(
                "%s relance(s) à traiter (mode %s, canal manuel)",
                len(candidates),
                config.channel,
            )
            return {
                "status": "queue",
                "candidates": len(candidates),
                "sent": 0,
            }

        from app.core.notifications.dispatcher import DocumentDispatcher

        channel = "whatsapp" if config.channel == CHANNEL_WHATSAPP else "email"
        dispatcher = DocumentDispatcher(session)
        sent = 0
        failed = 0

        for candidate in candidates:
            invoice = await session.get(Invoice, candidate["invoice_id"])
            if invoice is None:
                continue
            message = reminder_message(
                candidate["reference"],
                candidate["amount_due"],
                candidate["days_overdue"],
                candidate["level"],
            )
            try:
                outcome = await dispatcher.send_invoice(
                    invoice,
                    channel=channel,
                    message=message,
                    send=True,
                    template_name=config.template or None,
                )
            except Exception:  # noqa: BLE001 — une facture ne doit pas bloquer le lot
                logger.exception(
                    "Relance impossible — facture %s", candidate["reference"]
                )
                failed += 1
                continue

            delivery = outcome.delivery
            if delivery is None or delivery.status in {"failed", "manual"}:
                # Le message n'est pas parti : on ne journalise pas de relance,
                # sinon la facture disparaîtrait de la file sans avoir été
                # relancée.
                logger.warning(
                    "Relance non envoyée — facture %s (statut %s)",
                    candidate["reference"],
                    getattr(delivery, "status", "absent"),
                )
                failed += 1
                continue

            await service.record(
                invoice.id,
                candidate["level"],
                channel=channel,
                delivery_id=delivery.id,
            )
            sent += 1

        await session.commit()
        logger.info(
            "Relances : %s envoyée(s), %s échec(s), %s candidate(s)",
            sent,
            failed,
            len(candidates),
        )
        return {
            "status": "sent",
            "candidates": len(candidates),
            "sent": sent,
            "failed": failed,
        }


@shared_task(bind=True, name="dunning.run")
def run_dunning(self, reference_day: str | None = None) -> dict:
    """Construit la file de relances et, si configuré, les envoie."""
    return asyncio.run(_run(reference_day))
