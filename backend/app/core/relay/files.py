"""Fichiers que les documents d'un poste relais utilisent."""
from __future__ import annotations

import asyncio
import hashlib
import os
import re

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.relay import spec
from app.core.storage.local import LocalStorage

#: Filigrane, conditions de vente, fonds d'écran et photos de produits. Les
#: justificatifs et les pièces du personnel ne quittent pas le serveur.
_ALLOWED = re.compile(
    r"(watermark[\w.-]*|cgv[\w.-]*|(backgrounds|products)/\d+/[\w.-]+)"
)
#: Empreintes déjà calculées : (chemin, taille, date) → empreinte.
_known: dict[tuple[str, int, int], str] = {}


def allowed(key: str) -> bool:
    return bool(_ALLOWED.fullmatch(key)) and ".." not in key


def path(key: str) -> str:
    return os.path.join(LocalStorage().base_path, *key.split("/"))


def write(key: str, data: bytes) -> None:
    target = path(key)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(f"{target}.part", "wb") as handle:
        handle.write(data)
    os.replace(f"{target}.part", target)


def _scan(company_id: int, products: set[int]) -> dict[str, str]:
    base = LocalStorage().base_path
    out = {}
    for folder, _, names in os.walk(base):
        for name in names:
            full = os.path.join(folder, name)
            key = os.path.relpath(full, base).replace(os.sep, "/")
            if not allowed(key):
                continue
            kind, _, rest = key.partition("/")
            owner = int(rest.split("/")[0]) if rest else 0
            if kind == "backgrounds" and owner not in (0, company_id):
                continue
            if kind == "products" and owner not in products:
                continue
            info = os.stat(full)
            mark = (full, info.st_size, info.st_mtime_ns)
            if mark not in _known:
                with open(full, "rb") as handle:
                    _known[mark] = hashlib.sha256(handle.read()).hexdigest()[:16]
            out[key] = _known[mark]
    return out


async def listing(conn: AsyncConnection, company_id: int, agency_id: int) -> dict[str, str]:
    """{clé: empreinte} des fichiers utiles à cette succursale."""
    source = spec.table("products")
    products = set((await conn.execute(select(source.c.id).where(
        source.c.company_id == company_id,
        or_(source.c.agency_id.is_(None), source.c.agency_id == agency_id),
    ))).scalars())
    return await asyncio.to_thread(_scan, company_id, products)
