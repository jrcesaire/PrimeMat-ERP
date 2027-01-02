"""Postes relais : gestion sur le serveur, échanges, et état côté relais.

- ``/relay/posts…`` et ``/relay/conflicts…`` : écran Paramètres > Postes relais ;
- ``/relay/pair``, ``/relay/sync…``, ``/relay/number``, ``/relay/files…`` :
  appelés par un poste relais, avec son jeton ;
- ``/relay/local…`` : sur le poste relais lui-même.
"""
from __future__ import annotations

import hashlib
import logging
import secrets
import time
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.permissions import require_superuser
from app.core.models.company import Agency
from app.core.models.relay import Relay, RelayConflict, RelayOutbox
from app.core.models.user import User
from app.core.relay import client, files, spec, state
from app.core.relay.server import Deposit, changed_tables, read_rows, relay_rules
from app.core.services.audit_service import AuditService
from app.core.services.sequence_service import SequenceService
from app.core.tenant import (
    INCLUDE_ALL_TENANTS,
    set_current_actor,
    set_current_agency,
    set_current_company,
)

logger = logging.getLogger(__name__)

router = APIRouter()

#: Sans 0/O ni 1/I : le code se recopie à la main.
_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
_CODE_LENGTH = 10
_CODE_LIFETIME = timedelta(hours=1)

_attempts: dict[str, list[float]] = {}


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def _server_only() -> None:
    if state.is_relay():
        raise HTTPException(404, "Cet ERP est un poste relais.")


def _relay_only() -> None:
    if not state.is_relay():
        raise HTTPException(404, "Cet ERP n'est pas un poste relais.")


# ------------------------------------------------------------------ #
# Gestion des postes (serveur)
# ------------------------------------------------------------------ #
class RelayCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    agency_id: int


def _new_code(relay: Relay) -> str:
    code = "".join(secrets.choice(_ALPHABET) for _ in range(_CODE_LENGTH))
    relay.pairing_hash = _hash(code)
    relay.pairing_expires_at = datetime.utcnow() + _CODE_LIFETIME
    return f"{code[:5]}-{code[5:]}"


def _view(relay: Relay, agency: str, conflicts: int) -> dict[str, Any]:
    return {
        "id": relay.id, "name": relay.name, "agency_id": relay.agency_id,
        "agency_name": agency, "paired_at": relay.paired_at,
        "last_seen_at": relay.last_seen_at, "last_sync_at": relay.last_sync_at,
        "pending_count": relay.pending_count, "same_version": relay.same_version,
        "revoked_at": relay.revoked_at, "conflicts": conflicts,
    }


@router.get("/posts", dependencies=[Depends(_server_only)])
async def list_relays(
    session: SessionDep, _: User = Depends(require_superuser)
) -> dict[str, Any]:
    """Postes déclarés et règles d'alerte."""
    conflicts = dict((await session.execute(
        select(RelayConflict.relay_id, func.count())
        .where(RelayConflict.resolved_at.is_(None)).group_by(RelayConflict.relay_id)
    )).tuples().all())
    rows = await session.execute(
        select(Relay, Agency.name).join(Agency, Agency.id == Relay.agency_id).order_by(Relay.slot)
    )
    return {
        "posts": [_view(relay, name, conflicts.get(relay.id, 0)) for relay, name in rows],
        "rules": await relay_rules(session),
    }


@router.post("/posts", status_code=201, dependencies=[Depends(_server_only)])
async def create_relay(
    body: RelayCreate, session: SessionDep, user: User = Depends(require_superuser)
) -> dict[str, Any]:
    """Déclare un poste et donne son code de rattachement, affiché une seule fois."""
    agency = await session.get(Agency, body.agency_id)
    if agency is None or agency.company_id != user.company_id or agency.is_archived:
        raise HTTPException(404, "Établissement introuvable")
    used = await session.scalar(
        select(func.max(Relay.slot)).execution_options(**{INCLUDE_ALL_TENANTS: True})
    )
    slot = (used or 0) + 1
    if slot > state.MAX_SLOT:
        raise HTTPException(409, "Le nombre maximal de postes relais est atteint.")
    relay = Relay(
        name=body.name.strip(), agency_id=agency.id, slot=slot,
        company_id=user.company_id, created_by=user.id,
    )
    code = _new_code(relay)
    session.add(relay)
    await session.flush()
    await AuditService(session).log(
        "relay.created", "relay", relay.id, company_id=user.company_id,
        new_values={"name": relay.name, "agency": agency.name},
    )
    await session.commit()
    return {**_view(relay, agency.name, 0), "code": code}


async def _own_relay(session: SessionDep, relay_id: int, user: User) -> Relay:
    relay = await session.get(Relay, relay_id)
    if relay is None or relay.company_id != user.company_id:
        raise HTTPException(404, "Poste relais introuvable")
    return relay


@router.post("/posts/{relay_id}/code", dependencies=[Depends(_server_only)])
async def renew_code(
    relay_id: int, session: SessionDep, user: User = Depends(require_superuser)
) -> dict[str, str]:
    """Nouveau code, pour un poste neuf, réinstallé ou révoqué."""
    relay = await _own_relay(session, relay_id, user)
    code = _new_code(relay)
    await AuditService(session).log(
        "relay.code", "relay", relay.id, company_id=user.company_id,
        new_values={"name": relay.name},
    )
    await session.commit()
    return {"code": code}


@router.post("/posts/{relay_id}/revoke", dependencies=[Depends(_server_only)])
async def revoke_relay(
    relay_id: int, session: SessionDep, user: User = Depends(require_superuser)
) -> dict[str, bool]:
    """Coupe l'accès d'un poste (perdu, volé, remplacé)."""
    relay = await _own_relay(session, relay_id, user)
    relay.token_hash = relay.pairing_hash = None
    relay.revoked_at = datetime.utcnow()
    await AuditService(session).log(
        "relay.revoked", "relay", relay.id, company_id=user.company_id,
        new_values={"name": relay.name},
    )
    await session.commit()
    return {"revoked": True}


@router.get("/conflicts", dependencies=[Depends(_server_only)])
async def list_conflicts(
    session: SessionDep, _: User = Depends(require_superuser)
) -> list[dict[str, Any]]:
    """Saisies écartées, à reprendre à la main si elles sont utiles."""
    rows = await session.execute(
        select(RelayConflict, Relay.name)
        .join(Relay, Relay.id == RelayConflict.relay_id)
        .where(RelayConflict.resolved_at.is_(None))
        .order_by(RelayConflict.id.desc()).limit(200)
    )
    return [
        {
            "id": item.id, "relay_name": name, "table": item.table_name,
            "record_id": item.record_id, "label": item.label, "reason": item.reason,
            "created_at": item.created_at, "payload": item.payload,
        }
        for item, name in rows
    ]


@router.post("/conflicts/{conflict_id}/resolve", dependencies=[Depends(_server_only)])
async def resolve_conflict(
    conflict_id: int, session: SessionDep, user: User = Depends(require_superuser)
) -> dict[str, bool]:
    conflict = await session.get(RelayConflict, conflict_id)
    if conflict is None or conflict.company_id != user.company_id:
        raise HTTPException(404, "Écart introuvable")
    conflict.resolved_at = datetime.utcnow()
    conflict.updated_by = user.id
    await session.commit()
    return {"resolved": True}


# ------------------------------------------------------------------ #
# Échanges avec un poste relais
# ------------------------------------------------------------------ #
def _limit(request: Request) -> None:
    """Dix essais de code par adresse et par quart d'heure."""
    forwarded = request.headers.get("x-forwarded-for")
    address = (
        forwarded.split(",")[0].strip() if forwarded
        else request.client.host if request.client else "?"
    )
    now = time.monotonic()
    recent = [stamp for stamp in _attempts.get(address, []) if now - stamp < 900]
    if len(recent) >= 10:
        raise HTTPException(429, "Trop d'essais. Réessayez dans un quart d'heure.")
    _attempts[address] = [*recent, now]


async def current_relay(
    session: SessionDep, authorization: str = Header(default="")
) -> Relay:
    """Poste porteur du jeton ; fixe l'entreprise et la succursale de la requête."""
    _server_only()
    token = authorization.removeprefix("Bearer ").strip()
    relay = None
    if token:
        relay = await session.scalar(select(Relay).where(Relay.token_hash == _hash(token)))
    if relay is None or relay.revoked_at is not None:
        raise HTTPException(401, "Ce poste relais n'est plus autorisé par le serveur.")
    set_current_company(relay.company_id)
    set_current_agency(relay.agency_id)
    set_current_actor(None, relay.name)
    relay.last_seen_at = datetime.utcnow()
    return relay


async def _same_version(session: SessionDep, relay: Relay | None, schema_id: str) -> None:
    same = schema_id == spec.fingerprint()
    if relay is not None and relay.same_version != same:
        relay.same_version = same
        await session.commit()
    if not same:
        raise HTTPException(
            409, "Version différente de celle du serveur : mettez à jour le poste relais."
        )


class PairRequest(BaseModel):
    code: str = Field(max_length=40)
    schema_id: str = Field(max_length=40)


@router.post("/pair", dependencies=[Depends(_server_only)])
async def pair_relay(
    body: PairRequest, request: Request, session: SessionDep
) -> dict[str, Any]:
    """Échange un code contre un jeton. Le code ne sert qu'une fois."""
    _limit(request)
    code = "".join(char for char in body.code.upper() if char.isalnum())
    relay = await session.scalar(
        select(Relay).where(Relay.pairing_hash == _hash(code)).with_for_update()
    )
    if (
        relay is None or relay.pairing_expires_at is None
        or relay.pairing_expires_at < datetime.utcnow()
    ):
        raise HTTPException(400, "Code inconnu ou expiré. Demandez-en un nouveau.")
    await _same_version(session, relay, body.schema_id)
    token = secrets.token_urlsafe(48)
    relay.token_hash = _hash(token)
    relay.pairing_hash = relay.pairing_expires_at = relay.revoked_at = None
    relay.paired_at = relay.last_seen_at = datetime.utcnow()
    agency = await session.get(Agency, relay.agency_id)
    await session.commit()
    return {
        "token": token, "relay_id": relay.id, "relay_name": relay.name,
        "slot": relay.slot, "company_id": relay.company_id,
        "agency_id": relay.agency_id, "agency_name": agency.name if agency else "",
    }


class PingRequest(BaseModel):
    pending: int = Field(ge=0)
    synced: bool = False


@router.post("/ping")
async def ping(
    body: PingRequest, session: SessionDep, relay: Relay = Depends(current_relay)
) -> dict[str, bool]:
    relay.pending_count = body.pending
    if body.synced:
        relay.last_sync_at = datetime.utcnow()
    await session.commit()
    return {"ok": True}


class PullRequest(BaseModel):
    schema_id: str
    digests: dict[str, str]


@router.post("/sync/pull")
async def sync_pull(
    body: PullRequest, session: SessionDep, relay: Relay = Depends(current_relay)
) -> dict[str, Any]:
    await _same_version(session, relay, body.schema_id)
    return {"tables": await changed_tables(session, relay, body.digests)}


class RowsRequest(BaseModel):
    table: str
    keys: list[str] = Field(max_length=spec.CHUNK)


@router.post("/sync/rows")
async def sync_rows(
    body: RowsRequest, session: SessionDep, relay: Relay = Depends(current_relay)
) -> dict[str, Any]:
    if body.table not in {item.name for item in spec.ordered_tables()}:
        raise HTTPException(400, "Table inconnue")
    return {"rows": await read_rows(session, relay, body.table, body.keys)}


class PushItem(BaseModel):
    table: str
    doc: dict[str, Any]
    base: str = ""
    sent: str = ""


class PushRequest(BaseModel):
    schema_id: str
    items: list[PushItem] = Field(max_length=client.BATCH)


@router.post("/sync/push")
async def sync_push(
    body: PushRequest, session: SessionDep, relay: Relay = Depends(current_relay)
) -> dict[str, Any]:
    await _same_version(session, relay, body.schema_id)
    if any(item.table not in spec.ROOTS for item in body.items):
        raise HTTPException(400, "Table non modifiable depuis un poste relais")
    try:
        results = await Deposit(session, relay).apply([item.model_dump() for item in body.items])
    except OperationalError as exc:
        # Panne passagère : ce n'est pas un refus, le relais renverra le lot.
        await session.rollback()
        logger.warning("Dépôt d'un relais à refaire : %s", type(exc.orig).__name__)
        raise HTTPException(503, "Le serveur est occupé, nouvel essai automatique.") from exc
    return {"results": results}


#: Pièces numérotées par le serveur pour un poste en ligne, et préfixe de repli.
_NUMBERED = {"quote": "DEV", "order": "COM", "delivery": "BL"}


class NumberRequest(BaseModel):
    model: str = Field(max_length=40)
    user_id: int | None = None


@router.post("/number")
async def give_number(
    body: NumberRequest, session: SessionDep, relay: Relay = Depends(current_relay)
) -> dict[str, str]:
    """Numéro de la série normale, tant que le poste est en ligne."""
    prefix = _NUMBERED.get(body.model)
    if prefix is None:
        raise HTTPException(400, "Ce type de document se fait en ligne")
    set_current_actor(body.user_id, None)
    reference = await SequenceService(session).next_value(
        body.model, prefix, company_id=relay.company_id
    )
    await session.commit()
    return {"reference": reference}


@router.get("/files")
async def list_files(
    session: SessionDep, relay: Relay = Depends(current_relay)
) -> dict[str, Any]:
    found = await files.listing(await session.connection(), relay.company_id, relay.agency_id)
    return {"files": [{"key": key, "hash": digest} for key, digest in found.items()]}


@router.get("/files/{key:path}")
async def get_file(
    key: str, session: SessionDep, relay: Relay = Depends(current_relay)
) -> FileResponse:
    found = await files.listing(await session.connection(), relay.company_id, relay.agency_id)
    if key not in found:
        raise HTTPException(400, "Fichier non disponible")
    return FileResponse(files.path(key))


# ------------------------------------------------------------------ #
# Sur le poste relais
# ------------------------------------------------------------------ #
class LocalPair(BaseModel):
    server_url: str = Field(min_length=3, max_length=300)
    code: str = Field(min_length=5, max_length=40)


@router.post("/local/pair", dependencies=[Depends(_relay_only)])
async def local_pair(body: LocalPair, session: SessionDep) -> dict[str, str]:
    """Rattache ce poste (écran de première installation)."""
    if state.link is None and await session.scalar(select(func.count()).select_from(User)):
        raise HTTPException(409, "Cet ERP contient déjà des comptes : repartez d'une base vide.")
    try:
        await client.pair(body.server_url, body.code)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    assert state.link is not None
    return {"agency_name": state.link.agency_name, "relay_name": state.link.relay_name}


@router.get("/local/status")
async def local_status(
    session: SessionDep, _: User = Depends(get_current_active_user)
) -> dict[str, Any]:
    """État affiché dans l'en-tête ; ``relay`` faux sur un serveur."""
    link = state.link
    if not state.active() or link is None:
        return {"relay": False}
    rows = (await session.execute(
        select(RelayOutbox).order_by(RelayOutbox.id).limit(200)
    )).scalars().all()
    labels: dict[tuple[str, int], str] = {}
    for name in spec.ROOTS:
        ids = [row.row_id for row in rows if row.table_name == name]
        if ids:
            source = spec.table(name)
            title = next(
                source.c[key] for key in ("reference", "name", "notes") if key in source.c
            )
            for row_id, text in await session.execute(
                select(source.c.id, title).where(source.c.id.in_(ids))
            ):
                labels[name, row_id] = text or ""
    rules = await relay_rules(session)
    # Sans contact depuis le rattachement, la dernière relecture fait foi.
    last = link.last_sync_at or link.last_contact_at
    days = (datetime.utcnow() - last).days if last else 0
    return {
        "relay": True, "online": state.online, "name": link.relay_name,
        "agency_name": link.agency_name, "server_url": link.server_url,
        "last_contact_at": link.last_contact_at, "last_sync_at": link.last_sync_at,
        "last_error": link.last_error, "days_offline": days,
        "alert": any(days >= int(step) for step in rules["alert_days"]),
        "max_days": int(rules["max_days"]),
        "pending": [
            {
                "label": f"{spec.LABELS[row.table_name]} "
                f"{labels.get((row.table_name, row.row_id), 'supprimée')}".strip(),
                "queued_at": row.queued_at, "error": row.error,
            }
            for row in rows
        ],
    }


@router.post("/local/sync", dependencies=[Depends(_relay_only)])
async def local_sync(_: User = Depends(get_current_active_user)) -> dict[str, bool]:
    """« Synchroniser maintenant »."""
    client.wake(pull=True)
    return {"started": True}
