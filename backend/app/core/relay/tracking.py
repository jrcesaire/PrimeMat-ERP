"""Suivi des saisies faites sur le poste relais et attribution de leurs numéros.

Écoute toutes les sessions : aucun service métier n'a à connaître le relais.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from weakref import WeakKeyDictionary

from sqlalchemy import delete, event, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from sqlalchemy.orm import Mapper

from app.core.models.relay import RelayCounter, RelayOutbox, RelayRow
from app.core.relay import state

_FLAG = "relay_outbox_changed"

#: Fiches créées sur le relais, et lignes citées ailleurs : identifiants
#: définitifs, dans la plage du poste.
_OWN = {
    "partners", "sites", "quotes", "sales_orders", "delivery_notes", "stock_movements",
    "sales_order_lines", "delivery_lines", "stock_reservations",
}
#: Fiches à envoyer quand elles changent.
_ROOTS = {"partners", "sites", "quotes", "sales_orders", "delivery_notes", "stock_movements"}
#: Détails créés sur le relais : identifiants provisoires.
_DETAILS = {
    "contacts", "partner_address", "partner_categories", "quote_lines",
    "quote_line_cuts", "audit_logs", "product_variants", "product_variant_properties",
    "sales_order_line_cuts", "delivery_line_cuts", "stock_levels",
}
#: Détail → fiche à renvoyer.
_PARENTS = {
    "contacts": ("partners", "partner_id"),
    "partner_address": ("partners", "partner_id"),
    "partner_categories": ("partners", "partner_id"),
    "quote_lines": ("quotes", "quote_id"),
    "sales_order_lines": ("sales_orders", "order_id"),
    "stock_reservations": ("sales_orders", "order_id"),
    "delivery_lines": ("delivery_notes", "delivery_id"),
}
#: Type noté dans l'historique → fiche.
_HISTORY = {"quote": "quotes", "sales_order": "sales_orders", "delivery": "delivery_notes"}

#: Derniers identifiants donnés, par base : le poste n'a qu'un seul processus.
_last: WeakKeyDictionary[Any, dict[str, int]] = WeakKeyDictionary()
#: Identifiants réservés d'avance à chaque démarrage, puis au fil des ventes.
_AHEAD = 1000
_ready_for: state.Link | None = None


async def reserve_ids(engine: AsyncEngine) -> None:
    """Note en base un plafond d'identifiants que les suivants dépasseront.

    Au démarrage, la numérotation reprend à ce plafond : les pièces supprimées
    avant l'arrêt ne laissent pas leur identifiant à une autre.
    """
    global _ready_for
    if state.link is None:
        return
    counters = RelayCounter.__table__
    start = state.link.slot * state.SLOT_SIZE
    last = _last.setdefault(engine.sync_engine, {})
    first = _ready_for is not state.link
    async with engine.connect() as conn:
        kept = dict((await conn.execute(
            select(counters.c.table_name, counters.c.reserved)
            .where(counters.c.reserved.between(start, start + state.SLOT_SIZE - 1))
        )).tuples().all())
    if first:
        for name in _OWN:
            last[name] = max(last.get(name, start), kept.get(name, start))
    low = [name for name in _OWN if last[name] + _AHEAD // 2 > kept.get(name, 0)]
    if low:
        async with engine.begin() as conn:
            await conn.execute(delete(counters).where(counters.c.table_name.in_(low)))
            await conn.execute(insert(counters), [
                {"table_name": name, "reserved": last[name] + _AHEAD} for name in low
            ])
    _ready_for = state.link


@event.listens_for(Mapper, "before_insert")
def _give_id(mapper, connection, target) -> None:  # noqa: ANN001
    source = mapper.local_table
    name = source.name
    if name not in _OWN and name not in _DETAILS:
        return
    if getattr(target, "id", None) is not None:
        return
    relay = state.active()
    if relay and name in _OWN:
        start = state.link.slot * state.SLOT_SIZE  # type: ignore[union-attr]
        end = start + state.SLOT_SIZE
    elif relay:
        start, end = state.LOCAL_BASE, 2**31 - 1  # plus grand entier de PostgreSQL
    elif name in _OWN and connection.dialect.name == "sqlite":
        # SQLite numérote après le plus grand identifiant présent : sans cela,
        # le serveur entrerait dans la plage d'un relais après son premier envoi.
        start, end = 0, state.SLOT_SIZE
        if (connection.scalar(select(func.max(source.c.id))) or 0) < end:
            return
    else:
        return
    last = _last.setdefault(connection.engine, {})
    top = connection.scalar(
        select(func.max(source.c.id)).where(source.c.id >= start, source.c.id < end)
    )
    last[name] = max(last.get(name, start), top or start) + 1
    target.id = last[name]


_Session = AsyncSession.sync_session_class


@event.listens_for(_Session, "after_flush")
def _queue(session, flush_context) -> None:  # noqa: ANN001
    """Note dans la boîte d'envoi chaque fiche touchée par cette écriture."""
    if not state.active():
        return
    touched: dict[tuple[str, int], None] = {}
    levels: list[str] = []
    changed = [*session.new, *session.deleted]
    changed += [item for item in session.dirty if session.is_modified(item)]
    for item in changed:
        name = getattr(type(item), "__tablename__", None)
        if name in _ROOTS:
            touched[name, item.id] = None
        elif name in _PARENTS:
            root, column = _PARENTS[name]
            parent_id = getattr(item, column, None)
            if parent_id is not None:
                touched[root, parent_id] = None
        elif name == "audit_logs" and item.entity_type in _HISTORY and item.entity_id:
            touched[_HISTORY[item.entity_type], item.entity_id] = None
        elif name == "stock_levels":
            levels.append(str(item.id))
    connection = session.connection()
    if levels:
        # Le niveau s'écarte de celui du serveur : il sera redemandé.
        rows = RelayRow.__table__
        connection.execute(
            update(rows)
            .where(rows.c.table_name == "stock_levels", rows.c.row_key.in_(levels))
            .values(hash="")
        )
    if not touched:
        return
    box = RelayOutbox.__table__
    for name, row_id in touched:
        connection.execute(
            delete(box).where(box.c.table_name == name, box.c.row_id == row_id)
        )
        connection.execute(insert(box).values(
            table_name=name, row_id=row_id, queued_at=datetime.utcnow()
        ))
    session.info[_FLAG] = True


@event.listens_for(_Session, "after_commit")
def _wake(session) -> None:  # noqa: ANN001
    if session.info.pop(_FLAG, False):
        from app.core.relay import client

        client.wake()


@event.listens_for(_Session, "after_rollback")
def _forget(session) -> None:  # noqa: ANN001
    session.info.pop(_FLAG, None)
