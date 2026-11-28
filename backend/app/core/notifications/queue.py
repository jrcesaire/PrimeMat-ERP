"""Mise en file des envois documentaires (Celery).

Point unique d'entrée : les routes n'appellent jamais `delay()` directement,
ce qui permet de **replier sur un envoi synchrone** si le broker est
indisponible — un message ne doit jamais être perdu parce que Redis est
momentanément absent.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def enqueue_delivery(delivery_id: int) -> bool:
    """Met un envoi en file. Retourne False si la file est indisponible."""
    try:
        from app.tasks.document_tasks import send_document_delivery

        send_document_delivery.delay(delivery_id)
        return True
    except Exception:  # noqa: BLE001 — broker absent : on replie sur le synchrone
        logger.exception(
            "File Celery indisponible — envoi %s traité en synchrone", delivery_id
        )
        return False
