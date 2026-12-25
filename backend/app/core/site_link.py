"""Liaison avec le site web : signature des échanges et signal de catalogue.

Le site va chercher le catalogue (``/public/site/catalogue``) ; l'ERP ne fait que
le prévenir dès qu'un produit change, pour que la mise à jour soit immédiate. Un
signal perdu (site arrêté) n'a pas de conséquence : le site repasse de lui-même.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import time

import httpx
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings

logger = logging.getLogger(__name__)

#: Modèles dont un changement peut se voir sur le site.
_WATCHED = {
    "Product", "ProductCategory", "ProductUnit", "ProductAgency",
    "ProductProperty", "ProductPropertyValue", "ProductPropertyLink", "Agency",
}
_FLAG = "site_catalogue_changed"
#: Regroupe les changements rapprochés (import, photo envoyée après la fiche).
_DELAY = 1.0
#: Attentes avant de réessayer un signal non reçu.
_RETRIES = (5, 20)

_waiting = False
#: Référence gardée : une tâche sans référence peut être supprimée en route.
_tasks: set[asyncio.Task] = set()


def sign(body: bytes, timestamp: str) -> str:
    """Signature commune aux deux sens : HMAC-SHA256 de « horodatage.corps »."""
    return hmac.new(
        (settings.site_api_secret or "").encode(),
        timestamp.encode() + b"." + body,
        hashlib.sha256,
    ).hexdigest()


def _enabled() -> bool:
    return bool(settings.site_url and settings.site_api_secret)


async def _send_signal() -> None:
    global _waiting
    try:
        await asyncio.sleep(_DELAY)
    finally:
        # Un changement survenu après ce point mérite un nouveau signal.
        _waiting = False
    url = f"{str(settings.site_url).rstrip('/')}/api/erp/catalogue"
    body = b"{}"
    for pause in (*_RETRIES, None):
        timestamp = str(int(time.time()))
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(url, content=body, headers={
                    "Content-Type": "application/json",
                    "X-GEA-Timestamp": timestamp,
                    "X-GEA-Signature": sign(body, timestamp),
                })
            if response.is_success:
                return
            problem = f"réponse {response.status_code}"
        except httpx.HTTPError as exc:
            problem = type(exc).__name__
        if pause is None:
            logger.warning("Site non prévenu d'un changement de catalogue : %s", problem)
            return
        await asyncio.sleep(pause)


def notify_catalogue_changed() -> None:
    """Prévient le site, sans faire attendre l'utilisateur de l'ERP."""
    global _waiting
    if _waiting or not _enabled():
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return  # script hors boucle : le passage régulier du site suffit
    _waiting = True
    task = loop.create_task(_send_signal())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


# --------------------------------------------------------------------------- #
# Détection des changements, quel que soit l'écran ou le service à l'origine
# --------------------------------------------------------------------------- #
_Session = AsyncSession.sync_session_class


@event.listens_for(_Session, "before_flush")
def _flag_flush(session, flush_context, instances):  # noqa: ANN001
    if session.info.get(_FLAG) or not _enabled():
        return
    changed = [*session.new, *session.deleted]
    changed += [obj for obj in session.dirty if session.is_modified(obj)]
    if any(type(obj).__name__ in _WATCHED for obj in changed):
        session.info[_FLAG] = True


@event.listens_for(_Session, "do_orm_execute")
def _flag_bulk(state):  # noqa: ANN001
    if not (state.is_update or state.is_delete or state.is_insert) or not _enabled():
        return
    mapper = state.bind_mapper
    if mapper is not None and mapper.class_.__name__ in _WATCHED:
        state.session.info[_FLAG] = True


@event.listens_for(_Session, "after_commit")
def _after_commit(session):  # noqa: ANN001
    if session.info.pop(_FLAG, False):
        notify_catalogue_changed()


@event.listens_for(_Session, "after_rollback")
def _after_rollback(session):  # noqa: ANN001
    session.info.pop(_FLAG, None)
