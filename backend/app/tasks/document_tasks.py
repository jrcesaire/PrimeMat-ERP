"""Envoi asynchrone des documents (file Celery).

La tâche reprend une ligne `document_deliveries` au statut `queued` créée par
la route, régénère le PDF et envoie par le canal enregistré. Elle est
**idempotente** : `send_delivery_by_id` ignore une ligne déjà envoyée, ce qui
protège d'un rejeu après retry.
"""
from __future__ import annotations

import asyncio
import logging

from celery import shared_task

from app.core.database import AsyncSessionLocal

logger = logging.getLogger(__name__)


async def _run(delivery_id: int) -> str:
    from app.core.notifications.dispatcher import DocumentDispatcher

    async with AsyncSessionLocal() as session:
        status = await DocumentDispatcher(session).send_delivery_by_id(delivery_id)
        await session.commit()
        return status


@shared_task(bind=True, name="documents.send_delivery", max_retries=3, default_retry_delay=60)
def send_document_delivery(self, delivery_id: int) -> str:
    """Envoie un document déjà journalisé (statut `queued`)."""
    try:
        status = asyncio.run(_run(delivery_id))
    except Exception as exc:  # noqa: BLE001
        logger.exception("Échec de l'envoi asynchrone %s", delivery_id)
        raise self.retry(exc=exc)
    logger.info("Envoi %s terminé : %s", delivery_id, status)
    return status
