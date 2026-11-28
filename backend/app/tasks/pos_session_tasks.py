"""
Tâches asynchrones pour les sessions de caisse (Point de Vente).

    auto-close-pos-sessions : ferme toutes les sessions dont l'heure de
    clôture automatique est atteinte (exécuté par Celery Beat).
"""

import asyncio

from celery import shared_task

from app.core.database import AsyncSessionLocal
from app.modules.sales.services.pos_session_service import PosSessionService

__all__ = [
    "auto_close_pos_sessions",
]


@shared_task(name="pos.auto_close_sessions")
def auto_close_pos_sessions() -> list[str]:
    """Ferme les sessions dont l'heure de clôture est atteinte."""

    async def _run() -> list[str]:
        async with AsyncSessionLocal() as session:
            return await PosSessionService(session).auto_close_sessions()

    return asyncio.run(_run())
