"""Côté relais : échanges avec le serveur, en tâche de fond.

Ordre d'un passage : envoyer les saisies locales, puis relire ce qui a changé.
Une coupure n'interrompt jamais le travail : le passage est repris plus tard.
"""
from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from sqlalchemy import and_, delete, false, func, insert, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core import database
from app.core.config import settings
from app.core.models.relay import RelayLink, RelayOutbox, RelayRow
from app.core.relay import files, spec, state, tracking
from app.core.services.setting_service import clear_cache

logger = logging.getLogger(__name__)

API = "/api/v1/core/relay"
BATCH = 50

_rows = RelayRow.__table__
_box = RelayOutbox.__table__
_link = RelayLink.__table__

_http: httpx.AsyncClient | None = None
_wakeup: asyncio.Event | None = None
_pull_now = False
_busy = asyncio.Lock()
#: Règles reçues du serveur avec les paramètres.
_next_pull = datetime.min


class Unreachable(Exception):
    """Pas d'internet, ou serveur arrêté."""


class Refused(Exception):
    """Le serveur répond, mais refuse ce poste (révoqué, autre version)."""


def wake(pull: bool = False) -> None:
    """Demande un passage immédiat."""
    global _pull_now
    _pull_now = _pull_now or pull
    if _wakeup is not None:
        _wakeup.set()


# ------------------------------------------------------------------ #
# Dialogue
# ------------------------------------------------------------------ #
def check_url(url: str) -> str:
    """Adresse du serveur, en HTTPS sauf sur le poste lui-même."""
    url = url.strip()
    if "://" not in url:
        url = f"https://{url}"
    parts = urlsplit(url)
    local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    if not parts.hostname or parts.scheme not in ("https", "http"):
        raise ValueError("Adresse du serveur invalide.")
    if parts.scheme == "http" and not local:
        raise ValueError("L'adresse du serveur doit commencer par https://.")
    return f"{parts.scheme}://{parts.netloc}"


def _detail(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    return detail if isinstance(detail, str) else f"Réponse {response.status_code} du serveur."


def _client() -> httpx.AsyncClient:
    """Connexion gardée ouverte : la rétablir à chaque échange serait lent."""
    global _http
    if _http is None or _http.is_closed:
        _http = httpx.AsyncClient()
    return _http


async def call(
    method: str, path: str, *, timeout: float = 60, **options: Any
) -> httpx.Response:
    """Appel authentifié ; tient à jour l'état en ligne / hors ligne."""
    link = state.link
    assert link is not None
    try:
        response = await _client().request(
            method, f"{link.server_url}{API}{path}",
            headers={"Authorization": f"Bearer {link.token}"},
            timeout=httpx.Timeout(timeout, connect=5), **options,
        )
    except httpx.HTTPError as exc:
        state.online = False
        raise Unreachable(type(exc).__name__) from exc
    if response.status_code >= 500 or response.status_code == 404:
        # Serveur en redémarrage ou en maintenance : même effet qu'une coupure.
        state.online = False
        raise Unreachable(f"réponse {response.status_code}")
    if response.status_code >= 400:
        state.online = False
        raise Refused(_detail(response))
    state.online = True
    link.last_contact_at = datetime.utcnow()
    return response


async def next_number(model: str, user_id: int | None) -> str | None:
    """Prochain numéro donné par le serveur, ou ``None`` sans internet."""
    if not state.online:
        return None
    try:
        response = await call(
            "POST", "/number", timeout=5, json={"model": model, "user_id": user_id}
        )
        return response.json()["reference"]
    except (Unreachable, Refused, KeyError, ValueError):
        return None


# ------------------------------------------------------------------ #
# Rattachement
# ------------------------------------------------------------------ #
async def load_link() -> None:
    """Relit le rattachement au démarrage du poste."""
    async with database.engine.connect() as conn:
        row = (await conn.execute(select(_link))).mappings().first()
    state.link = None if row is None else state.Link(
        **{key: row[key] for key in state.Link.__dataclass_fields__}
    )
    await tracking.reserve_ids(database.engine)


async def pair(server_url: str, code: str) -> None:
    """Rattache ce poste à une succursale avec le code donné par le serveur."""
    url = check_url(server_url)
    if state.link is not None and url != state.link.server_url:
        raise ValueError("Ce poste est déjà rattaché à un autre serveur.")
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"{url}{API}/pair",
                json={"code": code.strip().upper(), "schema_id": spec.fingerprint()},
            )
    except httpx.HTTPError as exc:
        raise ValueError("Serveur injoignable : vérifiez l'adresse et internet.") from exc
    if response.status_code != 200:
        raise ValueError(_detail(response))
    data = response.json()
    if state.link is not None and data["relay_id"] != state.link.relay_id:
        raise ValueError("Ce code est celui d'un autre poste relais.")
    values = {
        **{key: data[key] for key in (
            "token", "relay_id", "relay_name", "slot", "company_id", "agency_id", "agency_name",
        )},
        "server_url": url, "last_error": None,
    }
    async with database.engine.begin() as conn:
        if state.link is None:
            await conn.execute(insert(_link).values(
                id=1, paired_at=datetime.utcnow(), **values
            ))
        else:
            await conn.execute(update(_link).values(**values))
    await load_link()
    wake(pull=True)


async def _note(**values: Any) -> None:
    for key, value in values.items():
        setattr(state.link, key, value)
    async with database.engine.begin() as conn:
        await conn.execute(update(_link).values(**values))


# ------------------------------------------------------------------ #
# Envoi
# ------------------------------------------------------------------ #
async def pending() -> int:
    async with database.engine.connect() as conn:
        return int(await conn.scalar(select(func.count()).select_from(_box)) or 0)


async def _payload(conn: AsyncConnection, entries: list[Any]) -> list[dict[str, Any]]:
    items = []
    for entry in entries:
        docs = await spec.read_docs(
            conn, entry.table_name, spec.key_clause(entry.table_name, [str(entry.row_id)])
        )
        doc = docs.get(str(entry.row_id))
        known = (await conn.execute(select(_rows).where(
            _rows.c.table_name == entry.table_name, _rows.c.row_key == str(entry.row_id)
        ))).first()
        if doc is None:
            if known is None:
                # Créée puis supprimée ici : le serveur n'en a jamais rien su.
                await conn.execute(delete(_box).where(_box.c.id == entry.id))
                continue
            doc = {"id": entry.row_id, "_deleted": True}
        elif entry.table_name in spec.LINES:
            await _describe_variants(conn, doc, spec.LINES[entry.table_name])
        if entry.table_name == "sales_orders":
            await _describe_levels(conn, doc)
        if entry.table_name == "delivery_notes" and doc.get("order_id"):
            # Commande déjà connue du serveur : s'il ne l'a plus, il l'a annulée.
            doc["_order_known"] = bool(await conn.scalar(select(_rows.c.base).where(
                _rows.c.table_name == "sales_orders", _rows.c.row_key == str(doc["order_id"])
            )))
        items.append({
            "version": entry.id, "table": entry.table_name, "doc": doc,
            "base": known.base if known else "", "sent": known.sent if known else "",
        })
    return items


async def _describe_levels(conn: AsyncConnection, doc: dict[str, Any]) -> None:
    """Réservations désignées par entrepôt et produit : le niveau a pu naître ici."""
    source = spec.table("stock_levels")
    for row in (doc.get("_children") or {}).get("stock_reservations", []):
        found = (await conn.execute(
            select(source.c.warehouse_id, source.c.product_id)
            .where(source.c.id == row["level_id"])
        )).first()
        row["_level"] = list(found) if found else None


async def _describe_variants(
    conn: AsyncConnection, doc: dict[str, Any], lines: str
) -> None:
    """Variante composée ici : le serveur la retrouve par ses valeurs."""
    source = spec.table("product_variant_properties")
    for line in doc["_children"][lines]:
        if (line.get("variant_id") or 0) >= state.LOCAL_BASE:
            line["_variant_values"] = list((await conn.execute(
                select(source.c.value_id).where(source.c.variant_id == line["variant_id"])
            )).scalars())


async def _set_row(conn: AsyncConnection, name: str, key: str, **values: str) -> None:
    mine = and_(_rows.c.table_name == name, _rows.c.row_key == key)
    done = await conn.execute(update(_rows).where(mine).values(**values))
    if not done.rowcount:
        await conn.execute(insert(_rows).values(
            **{"table_name": name, "row_key": key, "hash": "", "base": "", "sent": "", **values}
        ))


async def push(retry: bool = False) -> bool:
    """Envoie les saisies en attente ; vrai si le serveur a accepté des fiches.

    ``retry`` : représente aussi les fiches que le serveur avait refusées.
    """
    order = {name: rank for rank, name in enumerate(spec.ROOTS)}
    done: set[int] = set()
    while True:
        # La boîte est relue à chaque lot, avec les fiches, d'un seul regard : une
        # livraison enregistrée entre-temps partirait sinon avant sa commande.
        async with _snapshot() as conn:
            stmt = select(_box).order_by(_box.c.id)
            if not retry:
                stmt = stmt.where(_box.c.error.is_(None))
            entries = [row for row in await conn.execute(stmt) if row.id not in done]
            entries.sort(key=lambda entry: order[entry.table_name])
            batch = entries[:BATCH]
            items = await _payload(conn, batch)
            for item in items:
                if not item["doc"].get("_deleted"):
                    await _set_row(
                        conn, item["table"], str(item["doc"]["id"]),
                        sent=spec.doc_base(item["doc"], item["table"]),
                    )
        if not batch:
            return bool(done)
        done |= {entry.id for entry in batch}
        if not items:
            continue
        response = await call("POST", "/sync/push", json={
            "schema_id": spec.fingerprint(),
            "items": [{k: v for k, v in item.items() if k != "version"} for item in items],
        })
        versions = {(item["table"], item["doc"]["id"]): item["version"] for item in items}
        async with database.engine.begin() as conn:
            for result in response.json()["results"]:
                await _settle(conn, result, versions[result["table"], result["id"]])


@asynccontextmanager
async def _snapshot() -> AsyncIterator[AsyncConnection]:
    """Transaction où toutes les lectures voient la base au même instant."""
    async with database.engine.connect() as conn:
        if conn.dialect.name == "postgresql":
            await conn.execution_options(isolation_level="REPEATABLE READ")
        async with conn.begin():
            await _lock_sqlite(conn)
            yield conn


async def _lock_sqlite(conn: AsyncConnection) -> None:
    """SQLite : prend le verrou d'écriture avant de lire.

    Une lecture ne peut pas y devenir une écriture si une vente s'enregistre
    entre-temps.
    """
    if conn.dialect.name == "sqlite":
        await conn.execute(delete(_box).where(false()))


async def _settle(conn: AsyncConnection, result: dict[str, Any], version: int) -> None:
    """Tient compte de la réponse du serveur pour une fiche."""
    name, row_id = result["table"], result["id"]
    entry = _box.c.id == version
    if result["status"] == "rejected":
        await conn.execute(update(_box).where(entry).values(error=result["message"]))
        return
    # Modifiée pendant l'envoi : l'entrée a changé de numéro et reste à envoyer.
    await conn.execute(delete(_box).where(entry))
    key = str(row_id)
    if result.get("moved_to"):
        await _move(conn, name, row_id, result["moved_to"])
        key = str(result["moved_to"])
    # Empreinte vide : la fiche est relue juste après, telle que le serveur l'a
    # enregistrée (numéros de lignes, compte client, ou version conservée).
    await _set_row(conn, name, key, hash="", base=result.get("base", ""), sent="")


async def _move(conn: AsyncConnection, name: str, old: int, new: int) -> None:
    """Donne à une fiche locale l'identifiant de celle du serveur."""
    source = spec.table(name)
    row = (await conn.execute(select(source).where(source.c.id == old))).mappings().first()
    if row is not None:
        if await conn.scalar(select(source.c.id).where(source.c.id == new)) is None:
            if "reference" in source.c:
                # Deux pièces ne peuvent pas porter le même numéro, même un instant.
                await conn.execute(
                    update(source).where(source.c.id == old).values(reference=f"~{old}")
                )
            await conn.execute(insert(source).values(**{**row, "id": new}))
        for other in database.Base.metadata.sorted_tables:
            for column in other.c:
                if any(fk.column.table is source for fk in column.foreign_keys):
                    await conn.execute(
                        update(other).where(column == old).values({column.name: new})
                    )
        if name == "sales_orders":
            held = spec.table("stock_reservations")
            await conn.execute(delete(held).where(held.c.order_id == old))
        await conn.execute(delete(source).where(source.c.id == old))
    await conn.execute(update(_box).where(
        _box.c.table_name == name, _box.c.row_id == old
    ).values(row_id=new))
    await conn.execute(delete(_rows).where(
        _rows.c.table_name == name, _rows.c.row_key == str(old)
    ))


# ------------------------------------------------------------------ #
# Réception
# ------------------------------------------------------------------ #
async def pull() -> None:
    """Relit tout ce qui a changé sur le serveur depuis le dernier passage."""
    known: dict[str, dict[str, str]] = {item.name: {} for item in spec.ordered_tables()}
    async with database.engine.connect() as conn:
        for row in await conn.execute(select(_rows.c.table_name, _rows.c.row_key, _rows.c.hash)):
            known.setdefault(row.table_name, {})[row.row_key] = row.hash
    first = state.link is not None and state.link.last_sync_at is None
    answer = (await call("POST", "/sync/pull", json={
        "schema_id": spec.fingerprint(),
        "digests": {name: spec.manifest_digest(rows) for name, rows in known.items()},
    })).json()

    changes: dict[str, list[dict[str, Any]]] = {}
    gone: dict[str, list[str]] = {}
    for name, manifest in answer["tables"].items():
        wanted = [key for key, value in manifest.items() if known[name].get(key) != value]
        gone[name] = [key for key in known[name] if key not in manifest]
        changes[name] = []
        for keys in spec.chunks(wanted):
            rows = await call("POST", "/sync/rows", json={"table": name, "keys": keys})
            changes[name] += rows.json()["rows"]
    if changes:
        await _store(changes, gone, first)
        clear_cache()


async def _store(
    changes: dict[str, list[dict[str, Any]]], gone: dict[str, list[str]], first: bool
) -> None:
    tables = [item.name for item in spec.ordered_tables() if item.name in changes]
    async with database.engine.begin() as conn:
        await _lock_sqlite(conn)
        if first:
            # Poste neuf : ne restent que les données de départ de l'ERP.
            for name in reversed(tables):
                await conn.execute(delete(spec.table(name)))
        waiting: dict[str, list[dict[str, Any]]] = {}
        moved = await _free_variants(conn, changes.get("product_variants", []))
        await _free_levels(conn, changes.get("stock_levels", []))
        for name in tables:
            held = await _held(conn, name, [row["key"] for row in changes[name]])
            rows = [row for row in _parents_first(name, changes[name]) if row["key"] not in held]
            waiting[name] = await _write(conn, name, rows)
        for old, new in moved.items():
            await _repoint_variant(conn, old, new)
        for name in reversed(tables):
            held = await _held(conn, name, gone[name])
            await _remove(conn, name, [key for key in gone[name] if key not in held])
        # Une ligne a pu attendre qu'une autre libère son code ou sa référence.
        left = 0
        for name in tables:
            left += len(await _write(conn, name, waiting[name]))
        if left:
            logger.warning("Relais : %s ligne(s) du serveur reportées au prochain passage", left)


async def _held(conn: AsyncConnection, name: str, keys: list[str]) -> set[str]:
    """Fiches modifiées ici et pas encore envoyées : à ne pas écraser.

    Les lignes sont d'abord verrouillées : une vente en cours d'enregistrement
    se termine avant que la boîte d'envoi soit lue.
    """
    if name not in spec.ROOTS and name != "stock_levels":
        return set()
    source = spec.table(name)
    for batch in spec.chunks(keys):
        await conn.execute(
            select(source.c.id).where(spec.key_clause(name, batch))
            .order_by(source.c.id).with_for_update()
        )
    if name == "stock_levels":
        return await _held_levels(conn)
    rows = await conn.execute(select(_box.c.row_id).where(_box.c.table_name == name))
    return {str(row_id) for row_id in rows.scalars()}


async def _held_levels(conn: AsyncConnection) -> set[str]:
    """Niveaux touchés par une commande ou un mouvement encore à envoyer."""
    levels, moves = spec.table("stock_levels"), spec.table("stock_movements")
    booked = spec.table("stock_reservations")

    def waiting(name: str) -> Any:
        return select(_box.c.row_id).where(_box.c.table_name == name)

    found = set((await conn.execute(
        select(booked.c.level_id).where(booked.c.order_id.in_(waiting("sales_orders")))
    )).scalars())
    for place in (moves.c.warehouse_id, moves.c.target_warehouse_id):
        found |= set((await conn.execute(
            select(levels.c.id)
            .join(moves, and_(moves.c.product_id == levels.c.product_id,
                              place == levels.c.warehouse_id))
            .where(moves.c.id.in_(waiting("stock_movements")))
        )).scalars())
    return {str(level_id) for level_id in found}


def _parents_first(name: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Une catégorie avant ses sous-catégories, une fiche avant ses versions."""
    links = [
        column.name for column in spec.table(name).c
        for fk in column.foreign_keys if fk.column.table.name == name
    ]
    if not links:
        return rows
    todo = {row["doc"]["id"]: row for row in rows}
    out: list[dict[str, Any]] = []

    def add(row: dict[str, Any]) -> None:
        for column in links:
            parent = todo.pop(row["doc"].get(column), None)
            if parent is not None:
                add(parent)
        out.append(row)

    while todo:
        add(todo.pop(next(iter(todo))))
    return out


async def _write(
    conn: AsyncConnection, name: str, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Écrit les lignes reçues ; retourne celles que la base a refusées."""
    refused = []
    for batch in spec.chunks(rows):
        try:
            async with conn.begin_nested():
                await _write_batch(conn, name, batch)
        except IntegrityError:
            for row in batch:
                try:
                    async with conn.begin_nested():
                        await _write_batch(conn, name, [row])
                except IntegrityError as exc:
                    logger.info("Relais : %s %s refusé (%s)", name, row["key"], exc.orig)
                    refused.append(row)
    return refused


async def _write_batch(conn: AsyncConnection, name: str, rows: list[dict[str, Any]]) -> None:
    source = spec.table(name)
    pk = list(source.primary_key)
    found = await conn.execute(
        select(*pk).where(spec.key_clause(name, [row["key"] for row in rows])).with_for_update()
    )
    present = {"|".join(str(part) for part in row) for row in found}
    new = []
    for row in rows:
        values = spec.values(name, row["doc"])
        if row["key"] not in present:
            new.append(values)
            continue
        rest = {k: v for k, v in values.items() if k not in {c.name for c in pk}}
        if rest:
            await conn.execute(
                update(source).where(spec.key_clause(name, [row["key"]])).values(**rest)
            )
    if new:
        await conn.execute(insert(source), new)
    for child in spec.DOCS.get(name, ()):
        await _replace_children(conn, [row["doc"] for row in rows], child)
    keys = [row["key"] for row in rows]
    await conn.execute(delete(_rows).where(_rows.c.table_name == name, _rows.c.row_key.in_(keys)))
    await conn.execute(insert(_rows), [
        {"table_name": name, "row_key": row["key"], "hash": row["hash"],
         "base": row["base"], "sent": ""}
        for row in rows
    ])


async def _replace_children(
    conn: AsyncConnection, docs: list[dict[str, Any]], child: spec.Child
) -> None:
    source = spec.table(child.table)
    mine = source.c[child.parent].in_([doc["id"] for doc in docs])
    if child.history:
        mine = and_(mine, source.c.entity_type == child.history)
    for inner in child.children:
        nested = spec.table(inner.table)
        await conn.execute(delete(nested).where(
            nested.c[inner.parent].in_(select(source.c.id).where(mine))
        ))
    rows = [row for doc in docs for row in doc["_children"][child.table]]
    present: set[int] = set()
    if child.fixed:
        # Une ligne citée par un autre document est corrigée sur place.
        present = set((await conn.execute(select(source.c.id).where(mine))).scalars())
        kept = {row["id"] for row in rows}
        for batch in spec.chunks(present - kept):
            await conn.execute(delete(source).where(source.c.id.in_(batch)))
    else:
        await conn.execute(delete(source).where(mine))
    if not rows:
        return
    new = []
    for row in rows:
        values = spec.values(child.table, row)
        if row["id"] in present:
            await conn.execute(update(source).where(source.c.id == row["id"]).values(**values))
        else:
            new.append(values)
    if new:
        await conn.execute(insert(source), new)
    for inner in child.children:
        await _replace_children(conn, rows, inner)


async def _remove(conn: AsyncConnection, name: str, keys: list[str]) -> None:
    for key in keys:
        try:
            async with conn.begin_nested():
                if spec.DOCS.get(name):
                    empty = {"id": int(key), "_children": {
                        child.table: [] for child in spec.DOCS[name]
                    }}
                    for child in spec.DOCS[name]:
                        await _replace_children(conn, [empty], child)
                await conn.execute(delete(spec.table(name)).where(spec.key_clause(name, [key])))
                await conn.execute(delete(_rows).where(
                    _rows.c.table_name == name, _rows.c.row_key == key
                ))
        except IntegrityError:
            logger.info("Relais : %s %s encore cité, conservé", name, key)


async def _free_variants(
    conn: AsyncConnection, rows: list[dict[str, Any]]
) -> dict[int, int]:
    """Variante composée ici puis créée par le serveur : la locale s'efface."""
    source = spec.table("product_variants")
    local = (await conn.execute(
        select(source.c.id, source.c.product_id, source.c.name_suffix)
        .where(source.c.id >= state.LOCAL_BASE)
    )).all()
    ours = {(row.product_id, row.name_suffix): row.id for row in local}
    moved = {}
    for row in rows:
        old = ours.get((row["doc"]["product_id"], row["doc"]["name_suffix"]))
        if old is not None:
            moved[old] = row["doc"]["id"]
            await conn.execute(
                update(source).where(source.c.id == old).values(name_suffix=f"local {old}")
            )
    return moved


async def _free_levels(conn: AsyncConnection, rows: list[dict[str, Any]]) -> None:
    """Niveau de stock né ici puis créé par le serveur : il prend son identifiant."""
    source, booked = spec.table("stock_levels"), spec.table("stock_reservations")
    local = (await conn.execute(select(source).where(source.c.id >= state.LOCAL_BASE))).mappings()
    ours = {(row["warehouse_id"], row["product_id"]): dict(row) for row in local}
    for row in rows:
        mine = ours.get((row["doc"]["warehouse_id"], row["doc"]["product_id"]))
        if mine is None:
            continue
        # Un seul niveau par entrepôt et produit : l'ancien s'efface d'abord, et
        # ses réservations sont remises sur le nouveau.
        old, new = mine["id"], row["doc"]["id"]
        kept = [dict(item) for item in (await conn.execute(
            select(booked).where(booked.c.level_id == old)
        )).mappings()]
        await conn.execute(delete(booked).where(booked.c.level_id == old))
        await conn.execute(delete(source).where(source.c.id == old))
        await conn.execute(insert(source).values(**{**mine, "id": new}))
        if kept:
            await conn.execute(insert(booked), [{**item, "level_id": new} for item in kept])


async def _repoint_variant(conn: AsyncConnection, old: int, new: int) -> None:
    values, source = spec.table("product_variant_properties"), spec.table("product_variants")
    for name in spec.LINES.values():
        lines = spec.table(name)
        await conn.execute(update(lines).where(lines.c.variant_id == old).values(variant_id=new))
    await conn.execute(delete(values).where(values.c.variant_id == old))
    await conn.execute(delete(source).where(source.c.id == old))


# ------------------------------------------------------------------ #
# Fichiers joints aux documents (filigrane, conditions, photos)
# ------------------------------------------------------------------ #
async def pull_files() -> None:
    wanted = {
        item["key"]: item["hash"] for item in (await call("GET", "/files")).json()["files"]
    }
    async with database.engine.connect() as conn:
        assert state.link is not None
        mine = await files.listing(conn, state.link.company_id, state.link.agency_id)
    for key, digest in wanted.items():
        if mine.get(key) != digest and files.allowed(key):
            data = (await call("GET", f"/files/{quote(key)}")).content
            await asyncio.to_thread(files.write, key, data)
    for key in mine.keys() - wanted.keys():
        await asyncio.to_thread(os.remove, files.path(key))


# ------------------------------------------------------------------ #
# Boucle
# ------------------------------------------------------------------ #
def rules_of(value: Any) -> dict[str, Any]:
    from app.core.services.setting_service import DEFAULT_SETTINGS, as_mapping

    return {**DEFAULT_SETTINGS["relay_rules"]["value"], **as_mapping(value)}


async def rules() -> dict[str, Any]:
    """Règles reçues du serveur avec ses paramètres."""
    source = spec.table("settings")
    async with database.engine.connect() as conn:
        value = await conn.scalar(
            select(source.c.value).where(source.c.key == "relay_rules")
            .order_by(source.c.agency_id.is_(None), source.c.company_id.is_(None)).limit(1)
        )
    return rules_of(value)


async def run_once(force_pull: bool = False) -> None:
    """Un passage : envoi, puis relecture si c'est le moment."""
    global _next_pull
    async with _busy:
        if state.link is None:
            return
        due = force_pull or state.link.last_sync_at is None or datetime.utcnow() >= _next_pull
        try:
            sent = await push(retry=due)
            if due or sent:
                await pull()
                await pull_files()
                minutes = int((await rules())["sync_minutes"])
                _next_pull = datetime.utcnow() + timedelta(minutes=minutes)
                await call("POST", "/ping", json={
                    "pending": await pending(), "synced": True,
                })
                now = datetime.utcnow()
                await _note(last_sync_at=now, last_contact_at=now, last_error=None)
            else:
                await call("POST", "/ping", json={"pending": await pending()})
                await _note(last_contact_at=datetime.utcnow(), last_error=None)
        except Unreachable as exc:
            logger.info("Relais hors ligne : %s", exc)
        except Refused as exc:
            await _note(last_error=str(exc))


async def run_forever() -> None:
    """Tâche de fond du poste relais."""
    global _wakeup, _pull_now
    _wakeup = asyncio.Event()
    while True:
        pull_now, _pull_now = _pull_now, False
        _wakeup.clear()
        try:
            await tracking.reserve_ids(database.engine)
            await run_once(pull_now)
        except (SQLAlchemyError, OSError, LookupError, TypeError, ValueError) as exc:
            logger.exception("Synchronisation interrompue")
            if state.link is not None:
                await _note(last_error=f"Synchronisation interrompue ({type(exc).__name__}).")
        try:
            await asyncio.wait_for(_wakeup.wait(), settings.relay_ping_seconds)
        except TimeoutError:
            pass
