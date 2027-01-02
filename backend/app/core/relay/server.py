"""Côté serveur : ce qu'un poste relais vient lire et ce qu'il dépose."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any, Iterable

from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.relay import Relay, RelayConflict
from app.core.relay import spec
from app.core.relay.state import LOCAL_BASE, SLOT_SIZE
from app.core.services.setting_service import DEFAULT_SETTINGS, SettingService, as_mapping

logger = logging.getLogger(__name__)

#: Jamais modifiées par un dépôt.
_KEPT = spec.ACCOUNTS | {
    "id", "company_id", "agency_id", "override_of_id", "created_at", "created_by",
    "updated_at", "updated_by", "whatsapp_opt_in_at", "last_inbound_at",
}


class Rejected(ValueError):
    """Dépôt impossible : la fiche reste en attente sur le poste relais."""


async def relay_rules(session: AsyncSession) -> dict[str, Any]:
    """Règles en vigueur : alertes, rythme, ancienneté des devis emportés."""
    return {
        **DEFAULT_SETTINGS["relay_rules"]["value"],
        **as_mapping(await SettingService(session).get("relay_rules")),
    }


async def scope_of(session: AsyncSession, relay: Relay) -> spec.Scope:
    rules = await relay_rules(session)
    return spec.Scope(
        await session.connection(), relay.company_id, relay.agency_id,
        int(rules["quote_days"]),
    )


async def changed_tables(
    session: AsyncSession, relay: Relay, digests: dict[str, str]
) -> dict[str, dict[str, str]]:
    """Inventaire {clé: empreinte} des tables qui diffèrent de celles du relais."""
    scope = await scope_of(session, relay)
    out = {}
    for table in spec.ordered_tables():
        docs = await scope.docs(table.name)
        rows = await asyncio.to_thread(
            lambda docs=docs: {key: spec.doc_hash(doc) for key, doc in docs.items()}
        )
        if spec.manifest_digest(rows) != digests.get(table.name):
            out[table.name] = rows
    return out


async def read_rows(
    session: AsyncSession, relay: Relay, name: str, keys: list[str]
) -> list[dict[str, Any]]:
    scope = await scope_of(session, relay)
    return [
        {
            "key": key, "hash": spec.doc_hash(doc), "doc": doc,
            "base": spec.doc_base(doc, name) if name in spec.ROOTS else "",
        }
        for key, doc in (await scope.docs(name, keys)).items()
    ]


# ------------------------------------------------------------------ #
# Dépôt des saisies d'un relais
# ------------------------------------------------------------------ #
class Deposit:
    """Applique un lot de fiches, chacune indépendamment des autres."""

    def __init__(self, session: AsyncSession, relay: Relay):
        self.session = session
        self.relay = relay
        #: Fiches locales de tiers réunies avec celle que le serveur avait déjà.
        self.redirects: dict[int, int] = {}

    async def apply(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        order = list(spec.ROOTS)
        results = []
        for item in sorted(items, key=lambda i: order.index(i["table"])):
            name, doc = item["table"], item["doc"]
            sent_id = doc.get("id")
            try:
                if name == "quotes":
                    # Avant le point de reprise : créer une variante valide la
                    # transaction en cours.
                    await self._resolve_variants(doc)
                async with self.session.begin_nested():
                    result = await self._one(
                        name, doc, item.get("base") or None, item.get("sent") or None
                    )
            except OperationalError:
                raise  # base occupée ou coupée : tout le lot sera renvoyé
            except Rejected as exc:
                result = {"status": "rejected", "message": str(exc)}
            except IntegrityError:
                result = {
                    "status": "rejected",
                    "message": "Le serveur possède déjà une fiche avec ce numéro.",
                }
            except (SQLAlchemyError, LookupError, TypeError, ValueError, AttributeError):
                logger.exception("Dépôt illisible du relais %s", self.relay.id)
                result = {"status": "rejected", "message": "Fiche illisible par le serveur."}
            results.append({"table": name, "id": sent_id, **result})
        await self.session.commit()
        return results

    async def _one(
        self, name: str, doc: dict[str, Any], base: str | None, sent: str | None
    ) -> dict[str, Any]:
        """``sent`` : contenu d'un envoi précédent resté sans réponse."""
        conn = await self.session.connection()
        source = spec.table(name)
        scope = await scope_of(self.session, self.relay)
        row_id = doc["id"]
        if not isinstance(row_id, int):
            raise Rejected("Identifiant invalide.")
        result: dict[str, Any] = {"status": "ok"}

        if name == "partners" and doc.get("override_of_id"):
            existing = await conn.scalar(
                select(source.c.id).where(
                    source.c.override_of_id == doc["override_of_id"],
                    source.c.agency_id == self.relay.agency_id,
                )
            )
            if existing is not None and existing != row_id:
                # Fiche personnalisée des deux côtés : celle du serveur reste.
                self.redirects[row_id] = existing
                row_id = doc["id"] = existing
                result["moved_to"] = existing
                base = None
        if doc.get("partner_id") in self.redirects:
            doc["partner_id"] = self.redirects[doc["partner_id"]]

        current = (await scope.docs(name, [str(row_id)])).get(str(row_id))
        if current is None:
            if await conn.scalar(select(source.c.id).where(source.c.id == row_id)):
                raise Rejected("Cette fiche appartient à un autre établissement.")
            if base is not None:
                await self._conflict(name, doc, "La fiche a été supprimée sur le serveur.")
                return {"status": "conflict"}
            await self._create(name, doc, scope)
        elif spec.content(current, name) == spec.content(doc, name):
            pass  # Déjà reçue : la réponse précédente s'était perdue.
        elif spec.doc_base(current, name) not in (base, sent):
            await self._conflict(
                name, doc, "La fiche avait aussi été modifiée sur le serveur."
            )
            return {**result, "status": "conflict"}
        else:
            await self._update(name, doc, current, scope)
        if name == "quotes":
            await self._add_history(doc, current, scope)
        fresh = (await scope.docs(name, [str(row_id)]))[str(row_id)]
        return {**result, "base": spec.doc_base(fresh, name)}

    # -------------------------------------------------------------- #
    async def _conflict(self, name: str, doc: dict[str, Any], reason: str) -> None:
        label = f"{spec.LABELS[name]} {doc.get('reference') or doc.get('name') or doc['id']}"
        await self.session.execute(insert(RelayConflict).values(
            company_id=self.relay.company_id, relay_id=self.relay.id, table_name=name,
            record_id=doc["id"], label=label[:250], reason=reason, payload=doc,
        ))

    async def _checked(
        self, name: str, doc: dict[str, Any], scope: spec.Scope
    ) -> dict[str, Any]:
        """Valeurs à écrire, références vérifiées."""
        values = spec.values(name, doc)
        for column in spec.table(name).c:
            value = values.get(column.name)
            if value is None or column.name in ("company_id", "agency_id"):
                continue
            for fk in column.foreign_keys:
                if value in await scope.keys(fk.column.table.name):
                    continue
                if column.name in ("created_by", "updated_by"):
                    values[column.name] = None
                else:
                    raise Rejected(
                        "Cette fiche cite un élément que le serveur ne connaît pas "
                        f"({column.name})."
                    )
        return values

    def _owned(self, name: str, *, partner_agency: int | None = None) -> dict[str, Any]:
        """Appartenance imposée par le jeton, jamais lue dans le dépôt."""
        columns = spec.table(name).c
        out = {}
        if "company_id" in columns:
            out["company_id"] = self.relay.company_id
        if "agency_id" in columns:
            out["agency_id"] = partner_agency if name == "partners" else self.relay.agency_id
        return out

    async def _create(self, name: str, doc: dict[str, Any], scope: spec.Scope) -> None:
        start = self.relay.slot * SLOT_SIZE
        if not start <= doc["id"] < start + SLOT_SIZE:
            raise Rejected("Identifiant hors de la plage de ce poste relais.")
        if name == "quotes" and doc.get("status") != "draft":
            raise Rejected("Seul un devis au brouillon peut être envoyé.")
        values = await self._checked(name, doc, scope)
        for field in spec.ACCOUNTS:
            values.pop(field, None)
        own = self.relay.agency_id if doc.get("override_of_id") else None
        values |= self._owned(name, partner_agency=own)
        conn = await self.session.connection()
        await conn.execute(insert(spec.table(name)).values(**values))
        # La suite du lot peut citer cette fiche.
        scope._keys.pop(name, None)
        await self._insert_children(doc, doc["id"], spec.ROOTS[name], scope)
        if name == "partners":
            await self._assign_account(doc["id"], doc.get("override_of_id"))

    async def _update(
        self, name: str, doc: dict[str, Any], current: dict[str, Any], scope: spec.Scope
    ) -> None:
        if name == "quotes" and not current["status"] == doc.get("status") == "draft":
            raise Rejected("Ce devis n'est plus un brouillon sur le serveur.")
        values = await self._checked(name, doc, scope)
        # Une valeur inchangée n'est pas réécrite : le relais ne voit pas les
        # références sorties de son périmètre, il ne doit pas les effacer.
        changed = {
            key: value for key, value in values.items()
            if key not in _KEPT and spec.dump(value) != current.get(key)
        }
        changed |= {"updated_at": datetime.utcnow(), "updated_by": values.get("updated_by")}
        conn = await self.session.connection()
        source = spec.table(name)
        await conn.execute(update(source).where(source.c.id == doc["id"]).values(**changed))
        before, after = spec.content(current, name), spec.content(doc, name)
        for child in spec.ROOTS[name]:
            if child.history or before.get(child.table) == after.get(child.table):
                continue
            await self._delete_children(doc["id"], child)
            await self._insert_children(doc, doc["id"], (child,), scope)
        if name == "partners":
            await self._clear_accounts(doc["id"])

    async def _delete_children(self, parent_id: int, child: spec.Child) -> None:
        conn = await self.session.connection()
        source = spec.table(child.table)
        mine = source.c[child.parent] == parent_id
        for grandchild in child.children:
            inner = spec.table(grandchild.table)
            await conn.execute(delete(inner).where(
                inner.c[grandchild.parent].in_(select(source.c.id).where(mine))
            ))
        await conn.execute(delete(source).where(mine))

    async def _insert_children(
        self, doc: dict[str, Any], parent_id: int,
        children: Iterable[spec.Child], scope: spec.Scope,
    ) -> None:
        conn = await self.session.connection()
        for child in children:
            if child.history:
                continue
            for row in (doc.get("_children") or {}).get(child.table, []):
                bare = {k: v for k, v in row.items() if k not in ("id", child.parent)}
                values = await self._checked(child.table, bare, scope)
                values |= self._owned(child.table) | {child.parent: parent_id}
                done = await conn.execute(insert(spec.table(child.table)).values(**values))
                await self._insert_children(
                    row, done.inserted_primary_key[0], child.children, scope
                )

    async def _add_history(
        self, doc: dict[str, Any], current: dict[str, Any] | None, scope: spec.Scope
    ) -> None:
        """Ajoute les actions faites sur le relais à l'historique du devis."""
        def mark(row: dict[str, Any]) -> tuple:
            return row["action"], row["created_at"]

        known = {mark(r) for r in ((current or {}).get("_children") or {}).get("audit_logs", [])}
        conn = await self.session.connection()
        for row in (doc.get("_children") or {}).get("audit_logs", []):
            if mark(row) in known:
                continue
            values = await self._checked(
                "audit_logs",
                {k: v for k, v in row.items() if k not in ("id", "company_id", "user_id")},
                scope,
            )
            author = row.get("user_id")
            await conn.execute(insert(spec.table("audit_logs")).values(**values | {
                "company_id": self.relay.company_id, "entity_type": "quote",
                "entity_id": doc["id"],
                "user_id": author if author in await scope.keys("users") else None,
            }))

    async def _resolve_variants(self, doc: dict[str, Any]) -> None:
        """Retrouve, ou crée, les variantes composées sur le relais."""
        from app.modules.catalogue.models.product import Product
        from app.modules.catalogue.services.product_service import CatalogueService

        for line in (doc.get("_children") or {}).get("quote_lines", []):
            if (line.get("variant_id") or 0) < LOCAL_BASE:
                continue
            product = await self.session.scalar(select(Product).where(
                Product.id == line.get("product_id"),
                Product.company_id == self.relay.company_id,
            ))
            if product is None:
                raise Rejected("Un produit de ce devis n'existe plus sur le serveur.")
            try:
                variant = await CatalogueService(self.session).resolve_variant(
                    product, line.get("_variant_values") or []
                )
            except ValueError as exc:
                raise Rejected(str(exc)) from exc
            line["variant_id"] = variant.id if variant else None

    async def _clear_accounts(self, partner_id: int) -> None:
        """Un compte auxiliaire ne survit pas au rôle qui le justifiait."""
        from app.modules.crm.services.auxiliary_account_service import ROLES_BY_FIELD

        conn = await self.session.connection()
        source = spec.table("partners")
        for field, roles in ROLES_BY_FIELD.items():
            await conn.execute(
                update(source)
                .where(source.c.id == partner_id, source.c.role.not_in(roles))
                .values({field: None})
            )

    async def _assign_account(self, partner_id: int, socle_id: int | None) -> None:
        """Compte client d'un tiers créé sans internet : prochain numéro libre.

        Une fiche propre à la succursale porte le compte de la fiche commune.
        """
        from app.modules.crm.models.partner import Partner
        from app.modules.crm.services.auxiliary_account_service import (
            AuxiliaryAccountService,
        )

        partner = await self.session.get(Partner, partner_id, populate_existing=True)
        if partner is None:
            return
        if socle_id:
            common = await self.session.get(Partner, socle_id)
            for field in spec.ACCOUNTS:
                setattr(partner, field, getattr(common, field, None))
        elif partner.role in ("client", "both"):
            accounts = AuxiliaryAccountService(self.session)
            found = await accounts.suggest(self.relay.company_id, "customer")
            if found["account"]:
                await accounts.assign(partner, {"customer_account": found["account"]})
        await self.session.flush()
