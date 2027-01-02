"""Suppression et archivage d'une fiche partagée (produit, tiers).

Une fiche qui a servi ne se supprime pas : ses documents, son stock et ses
écritures en dépendent. Elle s'archive, c'est-à-dire qu'elle quitte les listes de
choix en restant lisible sur les documents existants.

Les usages sont lus dans le schéma lui-même : toute table qui désigne la fiche
compte comme un usage, sauf celles déclarées comme faisant partie de la fiche.
Une table ajoutée plus tard bloque donc la suppression par défaut.

Portée : le superadministrateur agit sur la fiche du groupe **et** sur toutes ses
versions locales, quel que soit l'établissement ouvert. Les autres comptes ne
touchent pas à une fiche du groupe depuis un établissement (D-06).
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base
from app.core.models.user import User
from app.core.services.audit_service import AuditService
from app.core.tenant import INCLUDE_ALL_AGENCIES, INCLUDE_ALL_TENANTS, get_current_agency

#: L'appelant a déjà été autorisé sur la fiche : ses usages se comptent partout.
EVERYWHERE = {INCLUDE_ALL_TENANTS: True, INCLUDE_ALL_AGENCIES: True}

#: Ce qui compose la fiche, ou la cite comme simple réglage : ``table.colonne``.
OWNED: dict[str, frozenset[str]] = {
    "products": frozenset({
        "products.override_of_id", "ai_product_alias.product_id",
        "bac_sheets.product_id", "product_agencies.product_id",
        "product_price_lines.product_id", "product_property_links.product_id",
        "product_related.product_id", "product_related.related_product_id",
        "product_suppliers.product_id", "product_taxes.product_id",
        "product_units_link.product_id", "product_variants.product_id",
        # Un niveau à zéro n'est pas un usage ; les autres sont comptés à part.
        "stock_levels.product_id",
    }),
    "partners": frozenset({
        "partners.override_of_id", "ai_quote_requests.partner_id",
        "bac_sheets.supplier_id", "contacts.partner_id",
        "partner_address.partner_id", "partner_categories.partner_id",
        "product_suppliers.supplier_id", "products.primary_supplier_id",
        "sites.partner_id",
    }),
}

#: Liens sans clé étrangère.
LOOSE_LINKS: dict[str, tuple[str, ...]] = {
    "products": (),
    "partners": ("credit_notes.partner_id", "journal_entry_lines.partner_id"),
}

LABELS: dict[str, str] = {
    "contribution_registers": "organismes sociaux",
    "credit_notes": "avoirs",
    "delivery_lines": "livraisons",
    "delivery_notes": "livraisons",
    "employees": "fiches salarié",
    "expenses": "dépenses",
    "invoice_lines": "factures",
    "invoices": "factures",
    "journal_entry_lines": "écritures comptables",
    "payments": "paiements",
    "purchase_order_lines": "commandes d'achat",
    "purchase_orders": "commandes d'achat",
    "purchase_reception_lines": "réceptions",
    "purchase_request_lines": "demandes d'achat",
    "purchase_requests": "demandes d'achat",
    "quote_lines": "devis",
    "quotes": "devis",
    "sales_order_lines": "commandes",
    "sales_orders": "commandes",
    "stock_levels": "stock",
    "stock_movements": "mouvements de stock",
    "supplier_invoice_lines": "factures fournisseur",
    "supplier_invoices": "factures fournisseur",
}


class SharedRecordReadOnly(Exception):
    """Fiche du groupe, demandée depuis un établissement."""


class RecordInUse(Exception):
    """La fiche a servi : elle s'archive, elle ne se supprime pas."""

    def __init__(self, usages: Sequence[str]):
        self.usages = list(usages)
        super().__init__(", ".join(self.usages))


def http_detail(exc: Exception) -> dict[str, Any]:
    """Corps du refus (409), lisible à l'écran."""
    if isinstance(exc, RecordInUse):
        return {
            "code": "record_in_use",
            "message": (
                f"Cette fiche a déjà servi ({exc}) : elle ne peut plus être "
                "supprimée, mais vous pouvez l'archiver."
            ),
            "usages": exc.usages,
        }
    return {
        "code": "socle_readonly",
        "message": (
            "Cette fiche est partagée par tous les établissements : seul le "
            "superadministrateur peut la supprimer ou l'archiver."
        ),
    }


class RecordLifecycle:
    """Supprime, archive et rétablit une fiche du socle et ses versions locales."""

    def __init__(self, session: AsyncSession, actor: User):
        self.session = session
        self.actor = actor

    async def targets(self, record: Any) -> list[Any]:
        """Fiches concernées, versions locales d'abord.

        ``record`` a été lue dans le périmètre de l'appelant.
        """
        model = type(record)
        if self.actor.is_superuser:
            root_id = record.override_of_id or record.id
        elif get_current_agency() is not None and record.agency_id is None:
            raise SharedRecordReadOnly
        else:
            root_id = record.id
        rows = (await self.session.execute(
            select(model)
            .where(or_(model.id == root_id, model.override_of_id == root_id))
            .execution_options(**EVERYWHERE)
        )).scalars().all()
        return sorted(rows, key=lambda row: row.id == root_id)

    async def usages(self, rows: Sequence[Any]) -> list[str]:
        return await self.usages_of(self.session, rows)

    @staticmethod
    async def usages_of(session: AsyncSession, rows: Sequence[Any]) -> list[str]:
        """Ce qui dépend de ces fiches, en toutes lettres et sans doublon."""
        target = type(rows[0]).__tablename__
        ids = [row.id for row in rows]
        found: set[str] = set()

        async def check(table, condition) -> None:  # noqa: ANN001
            count = await session.scalar(
                select(func.count()).select_from(table).where(condition)
                .execution_options(**EVERYWHERE)
            )
            if count:
                found.add(LABELS.get(table.name, table.name))

        tables = Base.metadata.tables
        for table in tables.values():
            for column in table.columns:
                if (
                    any(key.column.table.name == target for key in column.foreign_keys)
                    and f"{table.name}.{column.name}" not in OWNED[target]
                ):
                    await check(table, column.in_(ids))
        for link in LOOSE_LINKS[target]:
            name, column_name = link.split(".")
            await check(tables[name], tables[name].c[column_name].in_(ids))

        if target == "products":
            levels = tables["stock_levels"]
            await check(levels, levels.c.product_id.in_(ids) & or_(
                levels.c.quantity_on_hand != 0,
                levels.c.quantity_reserved != 0,
                levels.c.quantity_incoming != 0,
            ))
        if target == "partners":
            # Écriture saisie sur le compte du tiers sans le désigner.
            accounts = {
                account for row in rows
                for account in (row.customer_account, row.supplier_account, row.other_account)
                if account
            }
            if accounts:
                lines = tables["journal_entry_lines"]
                await check(lines, lines.c.account_code.in_(accounts) & (
                    lines.c.company_id == rows[0].company_id
                ))
        return sorted(found)

    async def _release_settings(self, target: str, ids: list[int]) -> None:
        """Vide les réglages qui citent la fiche et que la base ne vide pas seule."""
        for link in OWNED[target]:
            name, column_name = link.split(".")
            column = Base.metadata.tables[name].c[column_name]
            if column.nullable and any(key.ondelete is None for key in column.foreign_keys):
                await self.session.execute(
                    update(column.table).where(column.in_(ids)).values({column_name: None})
                )

    async def delete(self, record: Any) -> list[Any]:
        """Supprime la fiche ; lève ``RecordInUse`` si elle a servi."""
        rows = await self.targets(record)
        usages = await self.usages(rows)
        if usages:
            raise RecordInUse(usages)
        await self._log("deleted", rows)
        try:
            await self._release_settings(type(record).__tablename__, [row.id for row in rows])
            for row in rows:
                await self.session.delete(row)
                await self.session.flush()
            await self.session.commit()
        except IntegrityError as exc:
            # Utilisée entre le contrôle et la suppression : la base tranche.
            await self.session.rollback()
            raise RecordInUse(["documents en cours"]) from exc
        return rows

    async def set_archived(self, record: Any, archived: bool) -> Any:
        """Archive ou rétablit la fiche, et la renvoie à jour."""
        rows = await self.targets(record)
        for row in rows:
            if hasattr(row, "is_active"):
                row.is_active = not archived
            elif archived or row.status == "archived":
                row.status = "archived" if archived else "draft"
        await self._log("archived" if archived else "restored", rows)
        await self.session.commit()
        await self.session.refresh(record)
        return record

    async def _log(self, action: str, rows: Sequence[Any]) -> None:
        root = rows[-1]
        entity = type(root).__name__.lower()
        await AuditService(self.session).log(
            f"{entity}.{action}", entity, root.id,
            company_id=root.company_id,
            old_values={
                "name": root.name,
                "reference": getattr(root, "reference", None) or getattr(root, "code", None),
                "records": [row.id for row in rows],
            },
        )
