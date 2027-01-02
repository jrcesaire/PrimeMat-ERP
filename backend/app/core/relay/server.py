"""Côté serveur : ce qu'un poste relais vient lire et ce qu'il dépose.

Une pièce modifiée des deux côtés garde la version du serveur, sauf quand le
poste rapporte un fait : un client qui a confirmé, une marchandise qui est
partie. Le stock sorti sur le poste l'est aussi sur le serveur, même si son
niveau doit devenir négatif ; l'écart est alors signalé.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any, Iterable

from sqlalchemy import delete, func, insert, or_, select, update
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
#: Statuts qu'un poste relais peut donner à une pièce.
_STATUSES = {
    "quotes": {"draft", "confirmed", "cancelled"},
    "sales_orders": {"draft", "confirmed"},
    "delivery_notes": {
        "draft", "pending", "in_progress", "delivered", "completed", "cancelled",
    },
}
_GONE = {"delivered", "completed"}
#: Liens effacés, sans refuser la pièce, si le serveur ne les connaît plus.
_OPTIONAL = {"quote_id", "source_invoice_id", "order_line_id"}
#: Effet d'un mouvement sur le stock de son entrepôt.
_SIGNS = {"inbound": 1, "return": 1, "outbound": -1, "loss": -1, "damage": -1, "transfer": -1}


class Rejected(ValueError):
    """Dépôt impossible : la fiche reste en attente sur le poste relais."""


class Overruled(Exception):
    """Le serveur garde sa version ; la saisie du poste est mise de côté."""

    def __init__(self, reason: str, moved_to: int | None = None):
        super().__init__(reason)
        self.reason = reason
        self.moved_to = moved_to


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
        #: Fiches du poste réunies avec celle que le serveur avait déjà.
        self.redirects: dict[str, dict[int, int]] = {"partners": {}, "sales_orders": {}}
        self.scope: spec.Scope | None = None

    async def apply(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        order = list(spec.ROOTS)
        results = []
        for item in sorted(items, key=lambda i: order.index(i["table"])):
            name, doc = item["table"], item["doc"]
            sent_id = doc.get("id")
            try:
                if name in spec.LINES and not doc.get("_deleted"):
                    # Avant le point de reprise : créer une variante valide la
                    # transaction en cours.
                    await self._resolve_variants(doc, spec.LINES[name])
                async with self.session.begin_nested():
                    result = await self._one(
                        name, doc, item.get("base") or None, item.get("sent") or None
                    )
                # Pièce par pièce : garder les verrous de tout un lot bloquerait
                # les ventes en cours sur les mêmes articles.
                await self.session.commit()
            except OperationalError:
                raise  # base occupée ou coupée : le lot sera renvoyé
            except Rejected as exc:
                result = {"status": "rejected", "message": str(exc)}
            except IntegrityError as exc:
                logger.warning("Dépôt refusé : %s %s", name, doc.get("id"), exc_info=exc)
                taken = any(word in str(exc.orig) for word in ("reference", "code"))
                result = {
                    "status": "rejected",
                    "message": "Le serveur possède déjà une fiche avec ce numéro."
                    if taken else "Le serveur n'a pas pu enregistrer cette fiche.",
                }
            except (SQLAlchemyError, LookupError, TypeError, ValueError, AttributeError):
                logger.exception("Dépôt illisible du relais %s", self.relay.id)
                result = {"status": "rejected", "message": "Fiche illisible par le serveur."}
            finally:
                # La suite du lot peut citer cette fiche, ou ne plus la trouver.
                self._forget(name)
            results.append({"table": name, "id": sent_id, **result})
        return results

    async def _scope(self) -> spec.Scope:
        if self.scope is None:
            self.scope = await scope_of(self.session, self.relay)
        self.scope.conn = await self.session.connection()
        return self.scope

    def _forget(self, name: str) -> None:
        if self.scope is not None:
            for table in (name, "stock_levels", *(c.table for c in spec.ROOTS[name])):
                self.scope._keys.pop(table, None)

    async def _one(
        self, name: str, doc: dict[str, Any], base: str | None, sent: str | None
    ) -> dict[str, Any]:
        """``sent`` : contenu d'un envoi précédent resté sans réponse."""
        conn = await self.session.connection()
        source = spec.table(name)
        scope = await self._scope()
        row_id = doc["id"]
        if not isinstance(row_id, int):
            raise Rejected("Identifiant invalide.")
        result: dict[str, Any] = {"status": "ok"}
        if doc.get("_deleted"):
            return await self._remove(name, row_id, (base, sent), scope)
        if name == "stock_movements":
            return await self._move_stock(doc, scope)
        if name in _STATUSES and doc.get("status") not in _STATUSES[name]:
            raise Rejected("Ce statut ne se donne pas depuis un poste relais.")
        if name == "sales_orders" and doc.get("fulfillment_mode") == "pos":
            raise Rejected("Une vente de caisse se fait dans l'ERP en ligne.")

        if name == "partners" and doc.get("override_of_id"):
            existing = await conn.scalar(
                select(source.c.id).where(
                    source.c.override_of_id == doc["override_of_id"],
                    source.c.agency_id == self.relay.agency_id,
                )
            )
            if existing is not None and existing != row_id:
                # Fiche personnalisée des deux côtés : celle du serveur reste.
                self.redirects["partners"][row_id] = existing
                row_id = doc["id"] = existing
                result["moved_to"] = existing
                base = None
        for column, table in (("partner_id", "partners"), ("order_id", "sales_orders")):
            doc_value = doc.get(column)
            if doc_value in self.redirects[table]:
                doc[column] = self.redirects[table][doc_value]

        if name == "delivery_notes" and doc.get("order_id"):
            await self._match_lines(doc)
        current = (await scope.docs(name, [str(row_id)])).get(str(row_id))
        if current is None:
            if await conn.scalar(select(source.c.id).where(source.c.id == row_id)):
                raise Rejected("Cette fiche appartient à un autre établissement.")
            try:
                if name == "sales_orders":
                    await self._only_order(doc)
                await self._recreate(name, doc, base, scope)
            except Overruled as exc:
                if exc.moved_to:
                    self.redirects[name][row_id] = doc["id"] = exc.moved_to
                    result["moved_to"] = exc.moved_to
                await self._conflict(name, doc, exc.reason)
                return {**result, "status": "conflict"}
        elif spec.content(current, name) == spec.content(doc, name):
            pass  # Déjà reçue : la réponse précédente s'était perdue.
        else:
            if spec.doc_base(current, name) not in (base, sent):
                fact = self._fact(name, doc, current)
                if fact is None:
                    await self._conflict(
                        name, doc, "La fiche avait aussi été modifiée sur le serveur."
                    )
                    return {**result, "status": "conflict"}
                await self._conflict(name, current, fact)
            try:
                await self._update(name, doc, current, scope)
            except Overruled as exc:
                await self._conflict(name, doc, exc.reason)
                return {**result, "status": "conflict"}
        for child in spec.ROOTS[name]:
            if child.history:
                await self._add_history(doc, current, scope, child.history)
        fresh = (await scope.docs(name, [str(row_id)])).get(str(row_id))
        return {**result, "base": spec.doc_base(fresh, name) if fresh else ""}

    @staticmethod
    def _fact(name: str, doc: dict[str, Any], current: dict[str, Any]) -> str | None:
        """Motif pour lequel la version du poste l'emporte, s'il y en a un."""
        status, known = doc.get("status"), current.get("status")
        if name == "delivery_notes" and status in _GONE and known not in _GONE:
            return "Marchandise livrée sur le poste : la version du serveur a été remplacée."
        if name in ("quotes", "sales_orders") and status == "confirmed" and known == "draft":
            return "Confirmé sur le poste : la version du serveur a été remplacée."
        return None

    # -------------------------------------------------------------- #
    def _is_ours(self, row_id: int) -> bool:
        """Identifiant donné par ce poste."""
        start = self.relay.slot * SLOT_SIZE
        return start <= row_id < start + SLOT_SIZE

    async def _logged(self, name: str, row_id: Any) -> bool:
        """Cette fiche du poste a-t-elle déjà été mise de côté ?"""
        conflict = spec.table("relay_conflicts")
        return bool(await (await self.session.connection()).scalar(
            select(conflict.c.id).where(
                conflict.c.table_name == name, conflict.c.record_id == row_id,
                conflict.c.relay_id == self.relay.id,
            ).limit(1)
        ))

    async def _conflict(self, name: str, doc: dict[str, Any], reason: str) -> None:
        title = next(
            (doc[key] for key in ("reference", "name", "notes") if doc.get(key)), doc["id"]
        )
        label = f"{spec.LABELS[name]} {title}"
        # Un envoi répété, après une réponse perdue, ne redonne pas le même avis.
        known = await self.session.execute(select(RelayConflict.payload).where(
            RelayConflict.relay_id == self.relay.id, RelayConflict.table_name == name,
            RelayConflict.record_id == doc["id"],
        ))
        if doc in known.scalars().all():
            return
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
                if column.name in ("created_by", "updated_by", *_OPTIONAL):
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

    async def _recreate(
        self, name: str, doc: dict[str, Any], base: str | None, scope: spec.Scope
    ) -> None:
        """Ajoute une fiche absente du serveur, sauf s'il l'avait supprimée.

        Une commande dont la marchandise est partie est rétablie malgré tout.
        """
        if base is not None or await self._logged(name, doc["id"]):
            shipped = name == "sales_orders" and any(
                float(line.get("quantity_delivered") or 0) > 0
                for line in (doc.get("_children") or {}).get("sales_order_lines", [])
            )
            if not shipped:
                raise Overruled("La fiche a été supprimée sur le serveur.")
            await self._conflict(name, doc, (
                "Annulée sur le serveur, mais la marchandise est partie du poste : "
                "la commande a été rétablie."
            ))
        elif not self._is_ours(doc["id"]):
            raise Rejected("Identifiant hors de la plage de ce poste relais.")
        await self._create(name, doc, scope)

    async def _create(self, name: str, doc: dict[str, Any], scope: spec.Scope) -> None:
        if name == "delivery_notes":
            if doc.get("order_id") and doc["order_id"] not in await scope.keys("sales_orders") and (
                doc.get("_order_known") or await self._logged("sales_orders", doc["order_id"])
            ):
                raise Overruled("La commande de ce bon a été annulée sur le serveur.")
            await self._only_note(doc)
        values = await self._checked(name, doc, scope)
        for field in spec.ACCOUNTS:
            values.pop(field, None)
        own = self.relay.agency_id if doc.get("override_of_id") else None
        values |= self._owned(name, partner_agency=own)
        conn = await self.session.connection()
        await conn.execute(insert(spec.table(name)).values(**values))
        if name == "sales_orders":
            # Une commande supprimée laisse ses réservations, déjà libérées.
            booked = spec.table("stock_reservations")
            await conn.execute(delete(booked).where(
                booked.c.order_id == doc["id"], booked.c.status != "active"
            ))
            await self._book(doc, None, scope)
        await self._insert_children(doc, doc["id"], spec.ROOTS[name], scope)
        if name == "delivery_notes" and doc["status"] in _GONE:
            await self._settle_order(doc)
        if name == "partners":
            await self._assign_account(doc["id"], doc.get("override_of_id"))

    async def _update(
        self, name: str, doc: dict[str, Any], current: dict[str, Any], scope: spec.Scope
    ) -> None:
        if current.get("status") == "confirmed" != doc.get("status"):
            await self._undo(name, doc["id"])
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
        if name == "sales_orders":
            await self._book(doc, current, scope)
        before, after = spec.content(current, name), spec.content(doc, name)
        for child in spec.ROOTS[name]:
            if child.history or before.get(child.table) == after.get(child.table):
                continue
            if child.fixed:
                await self._correct_children(doc, current, child, scope)
                continue
            await self._delete_children(doc["id"], child)
            await self._insert_children(doc, doc["id"], (child,), scope)
        if name == "partners":
            await self._clear_accounts(doc["id"])
        if name == "delivery_notes" and doc["status"] in _GONE - {current["status"]}:
            await self._settle_order(doc)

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

    async def _correct_children(
        self, doc: dict[str, Any], current: dict[str, Any], child: spec.Child,
        scope: spec.Scope,
    ) -> None:
        """Met à jour sur place des lignes que d'autres documents citent."""
        conn = await self.session.connection()
        source = spec.table(child.table)
        known = {row["id"]: row for row in current["_children"][child.table]}
        rows = (doc.get("_children") or {}).get(child.table, [])
        gone = known.keys() - {row.get("id") for row in rows}
        for inner in child.children:
            nested = spec.table(inner.table)
            await conn.execute(delete(nested).where(
                nested.c[inner.parent].in_(list(known))
            ))
        if gone:
            await conn.execute(delete(source).where(source.c.id.in_(gone)))
        for row in rows:
            old = known.get(row.get("id"))
            if old is None:
                await self._insert_children(
                    {"_children": {child.table: [row]}}, doc["id"], (child,), scope
                )
                continue
            values = await self._checked(
                child.table, {k: v for k, v in row.items() if k != child.parent}, scope
            )
            changed = {
                key: value for key, value in values.items()
                if key not in _KEPT and spec.dump(value) != old.get(key)
            }
            if changed:
                await conn.execute(update(source).where(source.c.id == old["id"]).values(
                    **changed, updated_at=datetime.utcnow()
                ))
            await self._insert_children(row, old["id"], child.children, scope)

    def _line_id(self, child: spec.Child, row: dict[str, Any]) -> dict[str, int]:
        """Identifiant donné par le poste à une ligne citée ailleurs."""
        given = row.get("id")
        if child.fixed and isinstance(given, int) and self._is_ours(given):
            return {"id": given}
        return {}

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
                values |= self._line_id(child, row)
                done = await conn.execute(insert(spec.table(child.table)).values(**values))
                await self._insert_children(
                    row, done.inserted_primary_key[0], child.children, scope
                )

    async def _add_history(
        self, doc: dict[str, Any], current: dict[str, Any] | None, scope: spec.Scope,
        entity: str,
    ) -> None:
        """Ajoute les actions faites sur le relais à l'historique de la pièce."""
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
                "company_id": self.relay.company_id, "entity_type": entity,
                "entity_id": doc["id"],
                "user_id": author if author in await scope.keys("users") else None,
            }))

    async def _resolve_variants(self, doc: dict[str, Any], lines: str) -> None:
        """Retrouve, ou crée, les variantes composées sur le relais."""
        from app.modules.catalogue.models.product import Product
        from app.modules.catalogue.services.product_service import CatalogueService

        for line in (doc.get("_children") or {}).get(lines, []):
            if (line.get("variant_id") or 0) < LOCAL_BASE:
                continue
            product = await self.session.scalar(select(Product).where(
                Product.id == line.get("product_id"),
                Product.company_id == self.relay.company_id,
            ))
            if product is None:
                raise Rejected("Un produit de cette pièce n'existe plus sur le serveur.")
            try:
                variant = await CatalogueService(self.session).resolve_variant(
                    product, line.get("_variant_values") or []
                )
            except ValueError as exc:
                raise Rejected(str(exc)) from exc
            line["variant_id"] = variant.id if variant else None

    # -------------------------------------------------------------- #
    # Ventes : une seule commande par devis, un seul bon par commande
    # -------------------------------------------------------------- #
    async def _only_order(self, doc: dict[str, Any]) -> None:
        """Le devis a aussi été confirmé sur le serveur : sa commande reste."""
        if not doc.get("quote_id"):
            return
        orders = spec.table("sales_orders")
        twin = await (await self.session.connection()).scalar(
            select(orders.c.id).where(
                orders.c.quote_id == doc["quote_id"], orders.c.status != "cancelled",
                orders.c.company_id == self.relay.company_id,
            ).order_by(orders.c.id.desc()).limit(1)
        )
        if twin is not None:
            raise Overruled(
                "Le devis avait aussi été confirmé sur le serveur : sa commande est gardée.",
                moved_to=twin,
            )

    async def _only_note(self, doc: dict[str, Any]) -> None:
        """La commande a aussi reçu un bon sur le serveur."""
        if not doc.get("order_id") or doc["status"] == "cancelled":
            return
        conn = await self.session.connection()
        notes = spec.table("delivery_notes")
        twins = (await conn.execute(
            select(notes.c.id, notes.c.status, notes.c.reference, notes.c.stock_consumed_at)
            .where(
                notes.c.order_id == doc["order_id"], notes.c.status != "cancelled",
                notes.c.company_id == self.relay.company_id,
            )
        )).all()
        for twin in twins:
            if twin.stock_consumed_at is not None or twin.status in _GONE:
                raise Overruled(
                    f"La commande a aussi été livrée sur le serveur ({twin.reference}) : "
                    "vérifiez si la marchandise est partie deux fois."
                )
            if twin.status == "in_progress" and doc["status"] not in _GONE:
                raise Overruled(
                    f"La livraison est déjà en cours sur le serveur ({twin.reference})."
                )
        # Le client a en main le numéro du poste : le bon du serveur lui cède la place.
        for twin in twins:
            await conn.execute(
                update(notes).where(notes.c.id == twin.id)
                .values(status="cancelled", updated_at=datetime.utcnow())
            )
            await conn.execute(insert(spec.table("audit_logs")).values(
                company_id=self.relay.company_id, entity_type="delivery", entity_id=twin.id,
                action="delivery.cancelled", user_name=self.relay.name,
                new_values={"reason": f"Remplacé par {doc['reference']}, fait sans internet"},
            ))

    async def _undo(self, name: str, row_id: int) -> None:
        """Confirmation défaite sur le poste : refusée si la vente a avancé ici."""
        conn = await self.session.connection()
        orders, notes = spec.table("sales_orders"), spec.table("delivery_notes")
        invoices = spec.table("invoices")
        mine = orders.c.quote_id == row_id if name == "quotes" else orders.c.id == row_id
        chosen = select(orders.c.id).where(mine)
        for source in (invoices, notes):
            reference = await conn.scalar(
                select(source.c.reference).where(source.c.order_id.in_(chosen)).limit(1)
            )
            if reference:
                raise Overruled(f"La vente a continué sur le serveur ({reference}).")
        if name == "quotes":
            purchases = spec.table("purchase_orders")
            await conn.execute(
                update(purchases)
                .where(
                    purchases.c.origin_quote_id == row_id,
                    purchases.c.status.in_(("draft", "pending")),
                )
                .values(status="cancelled", cancelled_at=datetime.utcnow())
            )

    async def _remove(
        self, name: str, row_id: int, bases: tuple[str | None, str | None],
        scope: spec.Scope,
    ) -> dict[str, Any]:
        """Commande supprimée sur le poste avec l'annulation de son devis."""
        if name != "sales_orders":
            raise Rejected("Cette fiche ne se supprime pas depuis un poste relais.")
        current = (await scope.docs(name, [str(row_id)])).get(str(row_id))
        if current is None:
            return {"status": "ok"}
        try:
            if spec.doc_base(current, name) not in bases:
                raise Overruled("Annulée sur le poste, mais modifiée sur le serveur.")
            await self._undo(name, row_id)
        except Overruled as exc:
            await self._conflict(name, current, exc.reason)
            return {"status": "conflict"}
        from app.modules.sales.models.order import SalesOrder
        from app.modules.stock.services.stock_service import StockService

        order = await self.session.get(SalesOrder, row_id, populate_existing=True)
        await StockService(self.session).release_order(row_id)
        await self.session.delete(order)
        await self.session.flush()
        return {"status": "ok"}

    # -------------------------------------------------------------- #
    # Stock
    # -------------------------------------------------------------- #
    async def _level(self, warehouse_id: Any, product_id: Any, scope: spec.Scope):  # noqa: ANN202
        """Niveau verrouillé, créé au besoin."""
        from app.modules.stock.services.stock_service import StockService

        if (
            warehouse_id not in await scope.keys("warehouses")
            or product_id not in await scope.keys("products")
        ):
            raise Rejected("Ce produit ou cet entrepôt n'existe plus sur le serveur.")
        return await StockService(self.session).get_or_create_level(warehouse_id, product_id)

    async def _book(
        self, doc: dict[str, Any], current: dict[str, Any] | None, scope: spec.Scope
    ) -> None:
        """Reporte sur les niveaux ce que la commande réserve en plus ou en moins."""
        from app.modules.stock.models.inventory import StockLevel
        from app.modules.stock.services.stock_service import StockService

        def active(row: dict[str, Any]) -> float:
            return float(row["quantity"]) if row["status"] == "active" else 0.0

        rows = (doc.get("_children") or {}).get("stock_reservations", [])
        await StockService(self.session).lock_products(
            row["_level"][1] for row in rows if row.get("_level")
        )
        deltas: dict[int, float] = {}
        for row in ((current or {}).get("_children") or {}).get("stock_reservations", []):
            deltas[row["level_id"]] = deltas.get(row["level_id"], 0.0) - active(row)
        for row in rows:
            place = row.get("_level")
            if not place:
                raise Rejected("Une réservation de stock est illisible.")
            level = await self._level(*place, scope)
            row["level_id"] = level.id
            deltas[level.id] = deltas.get(level.id, 0.0) + active(row)
        scope._keys.pop("stock_levels", None)
        changed = [key for key, delta in deltas.items() if abs(delta) > 1e-9]
        locked = await self.session.execute(
            select(StockLevel).where(StockLevel.id.in_(changed)).order_by(StockLevel.id)
            .with_for_update().execution_options(populate_existing=True)
        )
        for level in locked.scalars():
            level.quantity_reserved = max(
                float(level.quantity_reserved) + deltas[level.id], 0.0
            )
        await self.session.flush()

    async def _match_lines(self, doc: dict[str, Any]) -> None:
        """Rattache chaque ligne du bon à la commande que le serveur a gardée."""
        lines = spec.table("sales_order_lines")
        conn = await self.session.connection()
        left = {row.id: (row.product_id, row.variant_id) for row in await conn.execute(
            select(lines.c.id, lines.c.product_id, lines.c.variant_id)
            .where(lines.c.order_id == doc["order_id"]).order_by(lines.c.id)
        )}
        rows = (doc.get("_children") or {}).get("delivery_lines", [])
        orphans = [row for row in rows if left.pop(row.get("order_line_id"), None) is None]
        for row in orphans:
            wanted = row.get("product_id"), row.get("variant_id")
            row["order_line_id"] = next(
                (key for key, article in left.items() if wanted[0] and article == wanted), None
            )
            left.pop(row["order_line_id"], None)

    async def _settle_order(self, doc: dict[str, Any]) -> None:
        """Reporte la livraison sur une commande dont le serveur a gardé sa version.

        D'ordinaire la commande arrive déjà à jour, et il n'y a rien à faire.
        """
        from app.modules.sales.models.order import SalesOrder
        from app.modules.stock.services.stock_service import StockService, stock_quantity

        order = None
        if doc.get("order_id"):
            order = await self.session.get(SalesOrder, doc["order_id"], populate_existing=True)
        if order is None:
            return
        notes, lines = spec.table("delivery_notes"), spec.table("delivery_lines")
        conn = await self.session.connection()
        gone = dict((await conn.execute(
            select(lines.c.order_line_id, func.sum(lines.c.quantity - lines.c.quantity_returned))
            .join(notes, notes.c.id == lines.c.delivery_id)
            .where(notes.c.order_id == order.id, notes.c.status.in_(_GONE))
            .group_by(lines.c.order_line_id)
        )).tuples().all())
        await StockService(self.session).lock_products(line.product_id for line in order.lines)
        for line in order.lines:
            known = float(line.quantity_delivered or 0)
            total = min(float(gone.get(line.id) or 0), float(line.quantity_ordered or 0))
            if total <= known + 1e-9:
                continue
            line.quantity_delivered = total
            if line.product_id:
                await StockService(self.session).release(
                    line.product_id, stock_quantity(line, total - known), order.id, commit=False
                )
        await self.session.flush()

    async def _move_stock(self, doc: dict[str, Any], scope: spec.Scope) -> dict[str, Any]:
        """Enregistre un mouvement fait sur le poste et l'applique au niveau."""
        conn = await self.session.connection()
        moves = spec.table("stock_movements")
        if await conn.scalar(select(moves.c.id).where(
            moves.c.id == doc["id"], moves.c.company_id == self.relay.company_id,
            moves.c.agency_id == self.relay.agency_id,
        )):
            return {"status": "ok"}  # la réponse précédente s'était perdue
        if not self._is_ours(doc["id"]):
            raise Rejected("Identifiant hors de la plage de ce poste relais.")
        kind, quantity = doc.get("movement_type"), float(doc["quantity"])
        if not 0 <= quantity < 1e11 or kind not in {*_SIGNS, "adjustment"}:
            raise Rejected("Mouvement de stock illisible.")
        if doc.get("reference_document") == "delivery":
            reason = await self._delivery_problem(doc)
            if reason:
                products = spec.table("products")
                name = await conn.scalar(
                    select(products.c.name).where(products.c.id == doc["product_id"])
                )
                await self._conflict("stock_movements", {**doc, "product": name}, reason)
                return {"status": "conflict"}
        values = await self._checked("stock_movements", doc, scope)
        values |= self._owned("stock_movements")
        if kind == "transfer":
            from app.modules.stock.services.stock_service import StockService

            await StockService(self.session).lock_products([doc["product_id"]])
        level = await self._level(doc["warehouse_id"], doc["product_id"], scope)
        if kind == "adjustment":
            # L'écart constaté, pas le nombre : d'autres ventes ont pu passer.
            change = quantity - float((doc.get("metadata_json") or {}).get("before", quantity))
        else:
            change = _SIGNS[kind] * quantity
        level.quantity_on_hand = float(level.quantity_on_hand) + change
        if kind == "inbound" and doc.get("unit_cost"):
            level.unit_cost = float(doc["unit_cost"])
        if kind == "transfer":
            target = await self._level(doc.get("target_warehouse_id"), doc["product_id"], scope)
            target.quantity_on_hand = float(target.quantity_on_hand) + quantity
        await self.session.flush()
        await conn.execute(insert(moves).values(**values))
        if change < 0 and level.quantity_on_hand < -1e-9:
            await self._warn_shortage(level)
        return {"status": "ok"}

    async def _delivery_problem(self, doc: dict[str, Any]) -> str | None:
        """Sortie d'un bon : elle ne doit pas s'ajouter à celle du serveur."""
        conn = await self.session.connection()
        notes, moves = spec.table("delivery_notes"), spec.table("stock_movements")
        note = (await conn.execute(select(notes.c.reference).where(
            notes.c.id == doc.get("reference_id"),
            notes.c.company_id == self.relay.company_id,
            notes.c.agency_id == self.relay.agency_id,
        ))).first()
        if note is None:
            if await self._logged("delivery_notes", doc.get("reference_id")):
                return "Le bon de livraison du poste n'a pas été repris : stock non déduit."
            raise Rejected("Le serveur n'a pas encore reçu le bon de livraison.")
        start = self.relay.slot * SLOT_SIZE
        if await conn.scalar(select(moves.c.id).where(
            moves.c.reference_document == "delivery", moves.c.movement_type == "outbound",
            moves.c.reference_id == doc["reference_id"],
            moves.c.company_id == self.relay.company_id,
            or_(moves.c.id < start, moves.c.id >= start + SLOT_SIZE),
        ).limit(1)):
            return f"{note.reference} a déjà sorti le stock sur le serveur."
        return None

    async def _warn_shortage(self, level) -> None:  # noqa: ANN001
        """Stock négatif après une vente faite sans internet : un seul avis ouvert."""
        conn = await self.session.connection()
        conflict, products = spec.table("relay_conflicts"), spec.table("products")
        warehouses = spec.table("warehouses")
        known = await conn.scalar(select(conflict.c.id).where(
            conflict.c.table_name == "stock_levels", conflict.c.record_id == level.id,
            conflict.c.resolved_at.is_(None),
        ).limit(1))
        name = await conn.scalar(
            select(products.c.name).where(products.c.id == level.product_id)
        )
        place = await conn.scalar(
            select(warehouses.c.name).where(warehouses.c.id == level.warehouse_id)
        )
        reason = (
            "Le stock est devenu négatif après les livraisons du poste : "
            "comptez l'article et corrigez le stock."
        )
        payload = {"product": name, "warehouse": place,
                   "quantity_on_hand": float(level.quantity_on_hand)}
        if known:
            await conn.execute(
                update(conflict).where(conflict.c.id == known).values(payload=payload)
            )
            return
        await conn.execute(insert(RelayConflict).values(
            company_id=self.relay.company_id, relay_id=self.relay.id,
            table_name="stock_levels", record_id=level.id,
            label=f"Stock {name} ({place})"[:250], reason=reason, payload=payload,
        ))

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
