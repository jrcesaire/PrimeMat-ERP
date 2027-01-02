"""Ce qui est échangé entre le serveur et un poste relais.

Chaque ligne voyage sous la forme d'un **document** : un dictionnaire JSON des
colonnes, avec ses lignes de détail imbriquées (``_children``) pour les fiches
que le relais peut modifier (tiers, chantiers, devis).
"""
from __future__ import annotations

import asyncio
import enum
import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Iterable

from sqlalchemy import Table, and_, false, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.database import Base
from app.core.services.setting_service import SECRET_KEYS

CHUNK = 400

#: Colonnes jamais échangées, par table.
HIDDEN: dict[str, set[str]] = {"users": {"last_login_at"}}
#: Hors empreinte : leur seul changement ne justifie pas un envoi.
_TECHNICAL = {"updated_at", "updated_by"}
#: Comptes auxiliaires : attribués par le serveur seul.
ACCOUNTS = {"customer_account", "supplier_account", "other_account"}
#: Hors contenu : ne révèlent pas une modification faite par quelqu'un.
_NOT_CONTENT = (
    _TECHNICAL | ACCOUNTS
    | {"id", "company_id", "agency_id", "created_at", "created_by",
       "whatsapp_opt_in_at", "last_inbound_at"}
)


@dataclass(frozen=True)
class Child:
    """Lignes de détail d'une fiche."""

    table: str
    parent: str
    children: tuple["Child", ...] = ()
    #: Historique : on ajoute, on ne remplace pas.
    history: str | None = None


#: Fiches que le relais peut créer ou modifier, dans l'ordre d'envoi.
ROOTS: dict[str, tuple[Child, ...]] = {
    "partners": (
        Child("contacts", "partner_id"),
        Child("partner_address", "partner_id"),
        Child("partner_categories", "partner_id"),
    ),
    "sites": (),
    "quotes": (
        Child("quote_lines", "quote_id", (Child("quote_line_cuts", "line_id"),)),
        Child("audit_logs", "entity_id", history="quote"),
    ),
}

#: Libellé d'une fiche dans les listes d'attente et d'écarts.
LABELS = {"partners": "Tiers", "sites": "Chantier", "quotes": "Devis"}

#: Tables de référence, reçues du serveur et jamais renvoyées.
REFERENCES = (
    "currencies", "module_infos", "companies", "agencies", "company_currencies",
    "settings", "users", "document_templates", "permissions", "product_categories",
    "product_properties", "product_units", "roles", "taxes", "user_agencies",
    "user_codes", "warehouses", "product_property_values", "products",
    "roles_permissions", "users_roles", "product_agencies", "product_price_lines",
    "product_property_links", "product_related", "product_suppliers", "product_taxes",
    "product_units_link", "product_variants", "product_variant_properties", "stock_levels",
)


def table(name: str) -> Table:
    return Base.metadata.tables[name]


def ordered_tables() -> list[Table]:
    """Tables échangées, une table venant après celles qu'elle cite."""
    wanted = {*REFERENCES, *ROOTS}
    return [item for item in Base.metadata.sorted_tables if item.name in wanted]


def _columns(name: str) -> list:
    return [c for c in table(name).c if c.name not in HIDDEN.get(name, ())]


def fingerprint() -> str:
    """Empreinte du format d'échange : deux versions différentes ne se parlent pas."""
    shape: list[str] = []

    def add(name: str) -> None:
        shape.extend(f"{name}.{c.name}:{type(c.type).__name__}" for c in _columns(name))

    def walk(children: Iterable[Child]) -> None:
        for child in children:
            add(child.table)
            walk(child.children)

    for item in ordered_tables():
        add(item.name)
    for children in ROOTS.values():
        walk(children)
    return hashlib.sha256("\n".join(sorted(shape)).encode()).hexdigest()[:16]


# ------------------------------------------------------------------ #
# Valeurs
# ------------------------------------------------------------------ #
def dump(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, enum.Enum):
        return value.name
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def load(column: Any, value: Any) -> Any:
    if value is None:
        return None
    try:
        kind = column.type.python_type
    except NotImplementedError:
        return value
    if kind is Decimal:
        return Decimal(str(value))
    if kind is datetime:
        return datetime.fromisoformat(value)
    if kind is date:
        return date.fromisoformat(value)
    if isinstance(kind, type) and issubclass(kind, enum.Enum):
        return kind[value]
    return value


def values(name: str, doc: dict[str, Any]) -> dict[str, Any]:
    """Valeurs de colonnes d'un document (clés inconnues ignorées)."""
    return {c.name: load(c, doc[c.name]) for c in _columns(name) if c.name in doc}


def key_of(name: str, row: dict[str, Any]) -> str:
    return "|".join(str(row[c.name]) for c in table(name).primary_key)


def key_clause(name: str, keys: Iterable[str]) -> Any:
    """Condition sélectionnant les lignes de ces clés."""
    columns = list(table(name).primary_key)
    keys = list(keys)
    if not keys:
        return false()
    if len(columns) == 1:
        column = columns[0]
        return column.in_([column.type.python_type(key) for key in keys])
    return or_(*(
        and_(*(c == c.type.python_type(part) for c, part in zip(columns, key.split("|"))))
        for key in keys
    ))


# ------------------------------------------------------------------ #
# Empreintes
# ------------------------------------------------------------------ #
def _digest(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _strip(doc: dict[str, Any], hidden: set[str], history: bool) -> dict[str, Any]:
    out = {k: v for k, v in doc.items() if k not in hidden and not k.startswith("_")}
    for name, rows in (doc.get("_children") or {}).items():
        if name == "audit_logs" and not history:
            continue
        out[name] = [_strip(row, hidden, history) for row in rows]
    return out


def doc_hash(doc: dict[str, Any]) -> str:
    """Empreinte complète : elle change dès que le relais doit relire la ligne."""
    return _digest(_strip(doc, _TECHNICAL, True))


def content(doc: dict[str, Any], name: str) -> dict[str, Any]:
    """Contenu saisi par quelqu'un, sans identifiants ni dates techniques."""
    parents = {child.parent for child in ROOTS.get(name, ())} | {"line_id"}
    return _strip(doc, _NOT_CONTENT | parents, False) | {
        "partner_id": doc.get("partner_id")
    }


def doc_base(doc: dict[str, Any], name: str) -> str:
    """Empreinte du contenu : deux valeurs différentes = quelqu'un a modifié."""
    return _digest(content(doc, name))


def manifest_digest(rows: dict[str, str]) -> str:
    return hashlib.sha256(
        "\n".join(f"{key}:{rows[key]}" for key in sorted(rows)).encode()
    ).hexdigest()[:16]


# ------------------------------------------------------------------ #
# Lecture
# ------------------------------------------------------------------ #
def chunks(items: Iterable[Any], size: int = CHUNK) -> Iterable[list[Any]]:
    items = list(items)
    for start in range(0, len(items), size):
        yield items[start:start + size]


async def attach_children(
    conn: AsyncConnection, docs: dict[int, dict[str, Any]], children: Iterable[Child]
) -> None:
    """Complète des documents (par identifiant) avec leurs lignes de détail."""
    for child in children:
        source = table(child.table)
        parent = source.c[child.parent]
        for doc in docs.values():
            doc.setdefault("_children", {})[child.table] = []
        found: dict[int, dict[str, Any]] = {}
        for ids in chunks(docs):
            stmt = select(*_columns(child.table)).where(parent.in_(ids))
            if child.history:
                stmt = stmt.where(source.c.entity_type == child.history)
            order = [source.c[n] for n in ("position", "id") if n in source.c]
            for row in (await conn.execute(stmt.order_by(*order))).mappings():
                doc = {key: dump(value) for key, value in row.items()}
                docs[doc[child.parent]]["_children"][child.table].append(doc)
                found[doc["id"]] = doc
        if child.children:
            await attach_children(conn, found, child.children)


async def read_docs(
    conn: AsyncConnection, name: str, where: Any = None
) -> dict[str, dict[str, Any]]:
    """Documents d'une table, sans contrôle de périmètre."""
    stmt = select(*_columns(name))
    if where is not None:
        stmt = stmt.where(where)
    docs = {}
    for row in (await conn.execute(stmt)).mappings():
        doc = {key: dump(value) for key, value in row.items()}
        docs[key_of(name, doc)] = doc
    if docs and ROOTS.get(name):
        await attach_children(conn, {doc["id"]: doc for doc in docs.values()}, ROOTS[name])
    return docs


# ------------------------------------------------------------------ #
# Périmètre d'une succursale (côté serveur)
# ------------------------------------------------------------------ #
class Scope:
    """Lignes du serveur qu'un poste relais a le droit de connaître.

    Une référence vers une ligne hors périmètre est effacée si la colonne
    l'accepte ; sinon la ligne elle-même est écartée. Le relais reçoit donc
    toujours un ensemble cohérent.
    """

    def __init__(
        self, conn: AsyncConnection, company_id: int, agency_id: int, quote_days: int
    ):
        self.conn = conn
        self.company_id = company_id
        self.agency_id = agency_id
        self.quote_days = quote_days
        self._keys: dict[str, set[Any]] = {}
        self._staff: set[int] | None = None

    def _where(self, name: str) -> Any:
        source = table(name)
        if name in ("currencies", "module_infos", "permissions"):
            return None
        if name == "companies":
            return source.c.id == self.company_id
        if name == "roles":
            return or_(
                source.c.company_id == self.company_id,
                source.c.is_system.is_(True), source.c.is_global.is_(True),
            )
        if name == "settings":
            return and_(
                or_(source.c.company_id.is_(None), source.c.company_id == self.company_id),
                or_(source.c.agency_id.is_(None), source.c.agency_id == self.agency_id),
                source.c.key.not_in(SECRET_KEYS),
                *(~source.c.key.like(f"%{word}%") for word in ("password", "secret", "token")),
            )
        if name == "user_agencies":
            return source.c.agency_id == self.agency_id
        clauses = []
        if "company_id" in source.c:
            clauses.append(source.c.company_id == self.company_id)
        # Établissements et entrepôts : tous, le document cite aussi le siège.
        if "agency_id" in source.c and name not in ("users", "warehouses"):
            clauses.append(
                or_(source.c.agency_id.is_(None), source.c.agency_id == self.agency_id)
            )
        if name == "quotes":
            clauses[-1] = source.c.agency_id == self.agency_id
            since = date.today() - timedelta(days=self.quote_days)
            clauses.append(or_(source.c.status == "draft", source.c.quote_date >= since))
        return and_(*clauses) if clauses else None

    async def staff(self) -> set[int]:
        """Comptes qui peuvent se connecter sur le poste de la succursale.

        Le superadministrateur n'en fait pas partie : son mot de passe, même
        chiffré, ne quitte pas le serveur.
        """
        if self._staff is None:
            users, links = table("users"), table("user_agencies")
            rows = await self.conn.execute(
                select(users.c.id).where(
                    users.c.company_id == self.company_id,
                    users.c.is_active.is_(True),
                    users.c.is_superuser.is_(False),
                    or_(
                        users.c.agency_id == self.agency_id,
                        users.c.id.in_(
                            select(links.c.user_id).where(links.c.agency_id == self.agency_id)
                        ),
                    ),
                )
            )
            self._staff = set(rows.scalars())
        return self._staff

    async def keys(self, name: str) -> set[Any]:
        """Identifiants visibles d'une table citée par d'autres."""
        if name in self._keys:
            return self._keys[name]
        source = table(name)
        pk = next(iter(source.primary_key))
        required = [
            (c, fk.column.table.name) for c in source.c for fk in c.foreign_keys
            if not c.nullable and fk.column.table.name != name
            and not (name in ("roles", "permissions") and c.name == "company_id")
        ]
        stmt = select(pk, *(c for c, _ in required))
        where = self._where(name)
        if where is not None:
            stmt = stmt.where(where)
        targets = [await self.keys(target) for _, target in required]
        self._keys[name] = {
            row[0] for row in await self.conn.execute(stmt)
            if all(value in allowed for value, allowed in zip(row[1:], targets))
        }
        return self._keys[name]

    async def _close(self, name: str, doc: dict[str, Any]) -> bool:
        """Efface les références hors périmètre ; faux si la ligne ne tient plus."""
        for column in _columns(name):
            for fk in column.foreign_keys:
                value = doc.get(column.name)
                if value is None or value in await self.keys(fk.column.table.name):
                    continue
                if not column.nullable:
                    return False
                doc[column.name] = None
        return True

    async def _adjust(self, name: str, doc: dict[str, Any]) -> bool:
        if name in ("roles", "permissions"):
            doc["company_id"] = self.company_id
        if name == "users" and doc["id"] not in await self.staff():
            doc["password_hash"] = "!"
        if name == "users_roles" and doc["user_id"] not in await self.staff():
            return False
        return True

    async def _close_children(
        self, doc: dict[str, Any], children: Iterable[Child]
    ) -> None:
        for child in children:
            kept = []
            for row in doc["_children"][child.table]:
                parent = row.pop(child.parent)
                if not await self._close(child.table, row):
                    continue
                row[child.parent] = parent
                if child.children:
                    await self._close_children(row, child.children)
                kept.append(row)
            doc["_children"][child.table] = kept

    async def docs(
        self, name: str, keys: Iterable[str] | None = None
    ) -> dict[str, dict[str, Any]]:
        """Documents visibles d'une table, tous ou seulement ces clés."""
        where = self._where(name)
        if keys is not None:
            picked = key_clause(name, keys)
            where = picked if where is None else and_(where, picked)
        out = {}
        for rank, (key, doc) in enumerate((await read_docs(self.conn, name, where)).items()):
            if rank % 100 == 0:
                await asyncio.sleep(0)  # les autres utilisateurs n'attendent pas
            if not await self._adjust(name, doc) or not await self._close(name, doc):
                continue
            await self._close_children(doc, ROOTS.get(name, ()))
            out[key] = doc
        return out
