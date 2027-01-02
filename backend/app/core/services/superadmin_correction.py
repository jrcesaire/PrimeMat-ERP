"""Corrections du superadministrateur : dernier recours pour réparer une erreur.

Il peut supprimer n'importe quelle pièce, quel que soit son état, ou la rouvrir
en brouillon pour la corriger dans son écran habituel. Les effets de la pièce
sont défaits dans la même transaction : écritures, stock, réservations, sommes
déjà réglées.

Deux façons de défaire une écriture, au choix à chaque suppression :

- ``reverse`` (par défaut) : annulation en négatif (AUDCIF, art. 20) ; l'écriture
  d'origine et son annulation restent au journal ;
- ``erase`` : les écritures et les mouvements de stock disparaissent. Leur copie
  est gardée dans la trace de la correction, avec un motif obligatoire.

L'aperçu exécute la correction puis l'annule : il montre ce qui se passera
vraiment, pas une estimation.

Les lignes qui dépendent d'une pièce sont lues dans le schéma : composantes
(CASCADE) supprimées, liens facultatifs vidés, lien obligatoire = refus. Une
table ajoutée plus tard est donc prise en compte sans rien déclarer ici.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Date, DateTime, Numeric, Table, cast, delete, func, or_, select, update
from sqlalchemy import String as SqlString
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base
from app.core.services.audit_service import AuditService
from app.core.tenant import get_current_agency, set_current_agency

REVERSE, ERASE = "reverse", "erase"
EPSILON = 1e-6


class CorrectionRefused(ValueError):
    """Correction impossible en l'état ; le message dit quoi faire."""


@dataclass(frozen=True)
class Spec:
    """Ce que le moteur doit savoir d'un type de pièce."""

    table: str
    label: str
    group: str
    #: Colonne lisible, qui identifie la pièce.
    title: str = "reference"
    #: Colonne recopiée à la main pour confirmer, montant et date affichés.
    amount: str | None = None
    day: str | None = None
    #: Écritures produites : ``source_type`` du journal.
    sources: tuple[str, ...] = ()
    #: Mouvements de stock produits : ``reference_document``.
    stock: tuple[str, ...] = ()
    #: État retrouvé à la réouverture (absent : la pièce ne se rouvre pas).
    reopen: dict[str, Any] | None = None
    #: Champs modifiables ici, faute d'écran dédié.
    fields: tuple[tuple[str, str], ...] = ()
    #: Écran où la corriger une fois rouverte.
    href: str | None = None
    status: str | None = "status"


SALES, BUYING, MONEY = "Ventes", "Achats", "Comptabilité et trésorerie"
STOCK, PAYROLL, OTHER = "Stock", "Paie et personnel", "Autres fiches"

SPECS: dict[str, Spec] = {
    # Catalogue
    "product": Spec("products", "Produit", "Catalogue", amount="selling_price"),
    # Ventes
    "quote": Spec("quotes", "Devis", SALES, amount="amount_total", day="quote_date",
                  reopen={"status": "draft"}, href="/dashboard/sales/quotes/new?id={id}"),
    "order": Spec("sales_orders", "Commande", SALES, amount="amount_total", day="order_date",
                  stock=("POS",), reopen={"status": "draft"}, href="/dashboard/sales/quotes/new?orderId={id}"),
    "invoice": Spec("invoices", "Facture", SALES, amount="amount_total", day="invoice_date",
                    sources=("invoice",), reopen={"status": "draft"},
                    href="/dashboard/invoicing/{id}"),
    "payment": Spec("payments", "Paiement", SALES, amount="amount", day="payment_date",
                    sources=("payment",), reopen={"status": "draft"}, href="/dashboard/payments/{id}"),
    "delivery": Spec("delivery_notes", "Bon de livraison", SALES, day="delivery_date",
                     stock=("delivery", "delivery_return"),
                     reopen={"status": "draft", "delivery_date": None,
                             "stock_consumed_at": None, "stock_returned_at": None},
                     href="/dashboard/delivery/{id}"),
    "credit_note": Spec("credit_notes", "Avoir", SALES, amount="amount_total", day="credit_date",
                        sources=("credit_note",),
                        reopen={"status": "draft", "journal_entry_id": None},
                        href="/dashboard/accounting/credit-notes"),
    "pos_session": Spec("pos_sessions", "Session de caisse", SALES, day="opened_at",
                        fields=(("initial_balance", "Fond de caisse"),
                                ("closing_balance", "Solde compté"), ("notes", "Notes"))),
    "pos_fund_movement": Spec("pos_fund_movements", "Mouvement de caisse", SALES, title="label",
                              amount="amount", status=None,
                              fields=(("label", "Libellé"), ("amount", "Montant"),
                                      ("notes", "Notes"))),
    # Achats
    "purchase_request": Spec("purchase_requests", "Demande d'achat", BUYING, title="number",
                             amount="estimated_total", day="request_date",
                             reopen={"status": "draft", "submitted_at": None,
                                     "validated_at": None},
                             href="/dashboard/purchases/demandes"),
    "purchase_order": Spec("purchase_orders", "Bon de commande", BUYING, title="number",
                           amount="amount_total", day="order_date",
                           reopen={"status": "draft", "confirmed_at": None, "cancelled_at": None},
                           href="/dashboard/purchases/commandes"),
    "purchase_reception": Spec("purchase_receptions", "Bon de réception", BUYING, title="number",
                               day="reception_date", stock=("purchase_reception",)),
    "supplier_invoice": Spec("supplier_invoices", "Facture fournisseur", BUYING,
                             amount="amount_total", day="invoice_date",
                             sources=("supplier_invoice",),
                             reopen={"status": "draft", "posted_at": None},
                             href="/dashboard/purchases/factures"),
    "supplier_payment": Spec("supplier_payments", "Règlement fournisseur", BUYING,
                             amount="amount", day="payment_date", status=None,
                             sources=("supplier_disbursement",)),
    # Comptabilité et trésorerie
    "expense": Spec("expenses", "Dépense", MONEY, amount="amount", day="expense_date",
                    sources=("expense", "expense_payment"),
                    reopen={"status": "pending"}, href="/dashboard/expenses/{id}"),
    "journal_entry": Spec("journal_entries", "Écriture comptable", MONEY, amount="total_debit",
                          day="entry_date"),
    "vat_return": Spec("vat_returns", "Déclaration de TVA", MONEY, amount="net_due",
                       day="period_end", sources=("vat_return", "vat_payment"),
                       reopen={"status": "draft", "journal_entry_id": None,
                               "payment_entry_id": None, "submitted_at": None, "paid_at": None},
                       href="/dashboard/accounting/vat"),
    "fixed_asset": Spec("fixed_assets", "Immobilisation", MONEY, title="code",
                        amount="acquisition_cost", day="acquisition_date"),
    "bank_statement": Spec("bank_statements", "Relevé bancaire", MONEY, title="label",
                           amount="closing_balance", day="statement_date",
                           reopen={"status": "open"}, href="/dashboard/treasury/{id}"),
    "fiscal_year": Spec("fiscal_years", "Exercice comptable", MONEY, title="name",
                        day="start_date", fields=(("name", "Nom"),)),
    "exchange_rate": Spec("exchange_rates", "Taux de change", MONEY, title="base_currency",
                          amount="rate", status=None,
                          fields=(("rate", "Taux"), ("is_active", "Actif"))),
    # Stock
    "stock_movement": Spec("stock_movements", "Mouvement de stock", STOCK, title="notes",
                           amount="quantity", day="created_at", status="movement_type"),
    "warehouse": Spec("warehouses", "Entrepôt", STOCK, title="name", status=None,
                      fields=(("name", "Nom"), ("code", "Code"), ("is_active", "Actif"))),
    # Paie et personnel
    "payslip": Spec("payslips", "Bulletin de paie", PAYROLL, title="number", amount="net_wage",
                    day="date_to", sources=("payslip",), status="state",
                    reopen={"state": "draft", "entry_id": None},
                    href="/dashboard/payroll/payslips"),
    "payroll_run": Spec("payroll_runs", "Lot de paie", PAYROLL, status="state",
                        sources=("payroll_payment",),
                        reopen={"state": "draft", "entry_id": None}, href="/dashboard/payroll/runs"),
    "payroll_period": Spec("payroll_periods", "Période de paie", PAYROLL, title="name",
                           day="date_start", status="state", reopen={"state": "open"},
                           fields=(("name", "Nom"), ("payment_date", "Date de paiement")),
                           href="/dashboard/payroll"),
    "payroll_declaration": Spec("payroll_declarations", "Déclaration sociale", PAYROLL,
                                title="declaration_type", amount="amount", day="generated_at",
                                reopen={"status": "draft", "filed_at": None, "paid_at": None},
                                href="/dashboard/payroll/declarations"),
    "payroll_contract": Spec("payroll_contracts", "Contrat de travail", PAYROLL, amount="wage",
                             day="date_start", status="state", reopen={"state": "draft"},
                             href="/dashboard/payroll/employees"),
    "payroll_rule": Spec("payroll_rules", "Règle de paie", PAYROLL, title="name", status=None),
    "payroll_structure": Spec("payroll_structures", "Structure de paie", PAYROLL, title="name",
                              status=None, fields=(("name", "Nom"), ("is_active", "Active"),
                                                   ("notes", "Notes"))),
    "employee": Spec("employees", "Salarié", PAYROLL, title="last_name", day="hire_date",
                     reopen={"status": "active"}, href="/dashboard/payroll/employees"),
    # Autres fiches
    "contact": Spec("contacts", "Contact d'un tiers", OTHER, title="last_name", status=None,
                    fields=(("first_name", "Prénom"), ("last_name", "Nom"),
                            ("phone", "Téléphone"), ("email", "E-mail"),
                            ("job_title", "Fonction"))),
    "site": Spec("sites", "Chantier", OTHER, title="name", day="start_date",
                 fields=(("name", "Nom"), ("code", "Code"), ("city", "Ville"),
                         ("manager_name", "Responsable"), ("manager_phone", "Téléphone"),
                         ("description", "Description"))),
    "web_request": Spec("web_requests", "Demande reçue du site", OTHER, day="requested_at"),
    "ai_quote_request": Spec("ai_quote_requests", "Demande de devis IA", OTHER,
                             title="client_hint", day="created_at", status=None),
}

BY_TABLE = {spec.table: kind for kind, spec in SPECS.items()}

#: Pièces nées d'une autre sans clé étrangère : table, colonne, filtre.
LOOSE_CHILDREN: dict[str, tuple[tuple[str, str, dict[str, str]], ...]] = {
    "invoices": (("credit_notes", "original_invoice_id", {"type": "customer"}),),
    "supplier_invoices": (("credit_notes", "original_invoice_id", {"type": "supplier"}),),
}

#: Une réception n'existe pas sans sa commande : elle part avec elle.
BOUND = frozenset({"purchase_receptions.order_id"})

#: Pièces dont la suppression peut emporter celles qui en sont nées. Ailleurs
#: (chantier, caisse, contrat…), les pièces liées sont toujours gardées.
CHAINED = frozenset({
    "quote", "order", "invoice", "delivery", "purchase_request", "purchase_order",
    "purchase_reception", "supplier_invoice",
})

#: Liens vidés à la main : la base ne les connaît pas comme clés étrangères.
_ENTRY_LINKS = (
    ("credit_notes", "journal_entry_id"), ("depreciations", "journal_entry_id"),
    ("vat_returns", "journal_entry_id"), ("vat_returns", "payment_entry_id"),
)


@dataclass
class Report:
    """Ce que la correction a fait (ou ferait)."""

    removed: list[dict[str, Any]] = field(default_factory=list)
    kept: list[dict[str, Any]] = field(default_factory=list)
    entries: list[dict[str, Any]] = field(default_factory=list)
    stock: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def note(self, text: str) -> None:
        if text not in self.notes:
            self.notes.append(text)

    def as_dict(self) -> dict[str, Any]:
        return {"removed": self.removed, "kept": self.kept, "entries": self.entries,
                "stock": self.stock, "notes": self.notes}


def _table(name: str) -> Table:
    return Base.metadata.tables[name]


def _plain(value: Any) -> Any:
    """Valeur acceptée par une colonne JSON."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date | datetime):
        return value.isoformat()
    return value if isinstance(value, str | int | float | bool | list | dict | None) else str(value)


def _snapshot(row: Any) -> dict[str, Any]:
    return {key: _plain(value) for key, value in row.items() if value is not None}


class SuperadminCorrection:
    """Supprime, rouvre ou modifie une pièce ; une instance par correction."""

    def __init__(self, session: AsyncSession, company_id: int, accounting: str = REVERSE,
                 linked: bool = False):
        self.session = session
        self.company_id = company_id
        self.erase = accounting == ERASE
        #: Supprime aussi les pièces nées de celle-ci, au lieu de les détacher.
        self.linked = linked
        self.report = Report()
        self.seen: set[tuple[str, int]] = set()
        self.files: list[str] = []
        self.copies: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ #
    # Entrées publiques
    # ------------------------------------------------------------------ #
    async def preview_delete(self, kind: str, record_id: int) -> dict[str, Any]:
        return await self._dry(lambda: self._remove(kind, record_id))

    async def preview_reopen(self, kind: str, record_id: int) -> dict[str, Any]:
        return await self._dry(lambda: self._reopen(kind, record_id))

    async def delete(self, kind: str, record_id: int, reason: str | None) -> dict[str, Any]:
        return await self._apply("deleted", kind, record_id, reason,
                                 lambda: self._remove(kind, record_id))

    async def reopen(self, kind: str, record_id: int, reason: str | None) -> dict[str, Any]:
        return await self._apply("reopened", kind, record_id, reason,
                                 lambda: self._reopen(kind, record_id))

    async def edit(self, kind: str, record_id: int, values: dict[str, Any],
                   reason: str | None) -> dict[str, Any]:
        """Modifie les champs d'une fiche qui n'a pas d'écran de modification."""
        allowed = {name for name, _ in SPECS[kind].fields}
        if not values or not set(values) <= allowed:
            raise CorrectionRefused("Ce champ ne se modifie pas ici.")
        columns = _table(SPECS[kind].table).c
        clean: dict[str, Any] = {}
        for name, value in values.items():
            value = value.strip() if isinstance(value, str) else value
            if value in ("", None):
                if not columns[name].nullable:
                    raise CorrectionRefused(f"« {dict(SPECS[kind].fields)[name]} » est obligatoire.")
                clean[name] = None
                continue
            try:
                kind_of = columns[name].type.python_type
                if kind_of is bool:
                    clean[name] = value is True
                elif kind_of is datetime:
                    clean[name] = datetime.fromisoformat(str(value))
                elif kind_of is date:
                    clean[name] = date.fromisoformat(str(value))
                elif isinstance(columns[name].type, Numeric):
                    number = Decimal(str(value).replace(",", "."))
                    if not number.is_finite() or number < 0:
                        raise ValueError
                    clean[name] = number
                else:
                    clean[name] = str(value)[: getattr(columns[name].type, "length", None)]
            except (ValueError, ArithmeticError) as exc:
                raise CorrectionRefused(
                    f"Valeur invalide pour « {dict(SPECS[kind].fields)[name]} »."
                ) from exc

        async def change() -> None:
            row = await self._row(kind, record_id)
            self.copies.append(_snapshot({name: row[name] for name in clean}))
            await self._set(SPECS[kind].table, [record_id], clean)

        return await self._apply(
            "edited", kind, record_id, reason, change,
            new={name: _plain(value) for name, value in clean.items()},
        )

    # ------------------------------------------------------------------ #
    # Transaction
    # ------------------------------------------------------------------ #
    async def _guarded(self, action: Callable[[], Awaitable[None]]) -> None:
        # Une correction porte sur toute l'entreprise : sans cela, l'écriture
        # d'un autre établissement resterait invisible, donc non annulée.
        agency = get_current_agency()
        set_current_agency(None)
        try:
            await action()
            await self.session.flush()
        except IntegrityError as exc:
            await self.session.rollback()
            raise CorrectionRefused(
                "Cette fiche est encore utilisée ailleurs : supprimez d'abord ce qui en dépend."
            ) from exc
        except Exception:
            await self.session.rollback()
            raise
        finally:
            set_current_agency(agency)

    async def _dry(self, action: Callable[[], Awaitable[None]]) -> dict[str, Any]:
        await self._guarded(action)
        await self.session.rollback()
        return self.report.as_dict()

    async def _apply(self, verb: str, kind: str, record_id: int, reason: str | None,
                     action: Callable[[], Awaitable[None]],
                     new: dict[str, Any] | None = None) -> dict[str, Any]:
        before = await self._row(kind, record_id)
        await self._guarded(action)
        await AuditService(self.session).log(
            f"superadmin.{verb}", kind, record_id, company_id=self.company_id,
            old_values={"reference": self._title(kind, before), "copies": self.copies},
            new_values={
                **(new or {}), "reason": (reason or "").strip() or None,
                "accounting": ERASE if self.erase else REVERSE, "linked": self.linked,
                **self.report.as_dict(),
            },
        )
        await self.session.commit()
        if kind == "product":
            # Suppression faite hors ORM : le site n'en serait pas prévenu.
            from app.core.site_link import notify_catalogue_changed

            notify_catalogue_changed()
        from app.core.storage import storage

        for key in self.files:
            try:
                await storage.delete(key)
            except Exception:  # noqa: BLE001 — fichier orphelin, sans conséquence
                self.report.note("Un fichier joint n'a pas pu être effacé du stockage.")
        return self.report.as_dict()

    # ------------------------------------------------------------------ #
    # Lecture
    # ------------------------------------------------------------------ #
    async def _row(self, kind: str, record_id: int, lock: bool = False) -> Any:
        table = _table(SPECS[kind].table)
        query = select(table).where(table.c.id == record_id)
        if "company_id" in table.c:
            query = query.where(table.c.company_id == self.company_id)
        if lock:
            query = query.with_for_update()
        row = (await self.session.execute(query)).mappings().one_or_none()
        if row is None:
            raise CorrectionRefused("Cette fiche n'existe plus : actualisez la page.")
        return row

    @staticmethod
    def _title(kind: str, row: Any) -> str:
        if kind in ("employee", "contact"):
            return f"{row['first_name'] or ''} {row['last_name'] or ''}".strip()
        if kind == "exchange_rate":
            return f"{row['base_currency']} → {row['quote_currency']}"
        return str(row[SPECS[kind].title] or f"n° {row['id']}")

    def _line(self, kind: str, row: Any) -> dict[str, Any]:
        return {"type": kind, "label": SPECS[kind].label, "id": row["id"],
                "reference": self._title(kind, row)}

    async def _set(self, table: str, ids: list[int], values: dict[str, Any]) -> None:
        if ids and values:
            target = _table(table)
            await self.session.execute(
                update(target).where(target.c.id.in_(ids)).values(**values)
            )
            self.session.expire_all()

    async def _ids(self, table: str, **criteria: Any) -> list[int]:
        target = _table(table)
        return list((await self.session.execute(
            select(target.c.id)
            .where(*(target.c[name] == value for name, value in criteria.items()))
            .order_by(target.c.id)
        )).scalars())

    # ------------------------------------------------------------------ #
    # Suppression
    # ------------------------------------------------------------------ #
    async def _remove(self, kind: str, record_id: int) -> None:
        if (kind, record_id) in self.seen:
            return
        self.seen.add((kind, record_id))
        spec = SPECS[kind]
        row = await self._row(kind, record_id, lock=True)
        if kind == "employee":
            await self._remove_employee(row)
            return
        if kind == "journal_entry":
            await self._remove_entry(row)
            return
        if kind == "product":
            await self._remove_product(row)
            return
        await self._undo(kind, row, removing=True)
        self.copies.append({"type": kind, **_snapshot(row)})
        self.report.removed.append(self._line(kind, row))
        for name, column, criteria in LOOSE_CHILDREN.get(spec.table, ()):
            children = await self._ids(name, **{column: record_id}, **criteria)
            await self._follow(kind, BY_TABLE[name], name, column, children)
        await self._drop(spec.table, [record_id])

    async def _follow(self, parent: str | None, kind: str, table: str, column: str,
                      ids: list[int]) -> None:
        """Pièce née d'une autre : supprimée avec elle, ou gardée sans lien."""
        for child in ids:
            if (kind, child) in self.seen:
                continue
            if self.linked and parent in CHAINED:
                await self._remove(kind, child)
                continue
            row = await self._row(kind, child)
            self.report.kept.append(self._line(kind, row))
            values: dict[str, Any] = {column: None}
            if kind == "credit_note" and row["status"] == "applied":
                values["status"] = "issued"
            await self._set(table, [child], values)

    async def _drop(self, name: str, ids: list[int]) -> None:
        """Supprime des lignes et ce qui les compose, sans compter sur la base."""
        if not ids:
            return
        for child in Base.metadata.tables.values():
            for column in child.columns:
                key = next((k for k in column.foreign_keys if k.column.table.name == name), None)
                if key is None:
                    continue
                found = list((await self.session.execute(
                    select(child).where(column.in_(ids))
                )).mappings())
                if not found:
                    continue
                kind = BY_TABLE.get(child.name)
                keys = [row["id"] for row in found] if "id" in child.c else []
                if key.ondelete == "CASCADE" or f"{child.name}.{column.name}" in BOUND:
                    if kind:
                        for child_id in keys:
                            await self._remove(kind, child_id)
                    elif keys:
                        await self._drop(child.name, keys)
                    else:
                        await self.session.execute(delete(child).where(column.in_(ids)))
                elif column.nullable and kind and kind != "journal_entry":
                    await self._follow(BY_TABLE.get(name), kind, child.name, column.name, keys)
                elif column.nullable:
                    await self.session.execute(
                        update(child).where(column.in_(ids)).values({column.name: None})
                    )
                else:
                    raise CorrectionRefused(
                        "Cette fiche est encore utilisée : supprimez d'abord ce qui en dépend."
                    )
        await self.session.execute(delete(_table(name)).where(_table(name).c.id.in_(ids)))
        self.session.expire_all()

    async def _remove_employee(self, row: Any) -> None:
        """Fiche retirée sans les trois accords ; ses bulletins restent (CNPS, ITS)."""
        if row["status"] == "deleted":
            raise CorrectionRefused("Ce salarié est déjà supprimé.")
        requests = _table("employee_deletion_requests")
        await self.session.execute(
            update(requests)
            .where(requests.c.employee_id == row["id"], requests.c.status == "pending")
            .values(status="approved")
        )
        await self._set("employees", [row["id"]], {"status": "deleted"})
        self.copies.append({"type": "employee", "id": row["id"], "status": row["status"]})
        self.report.removed.append(self._line("employee", row))
        self.report.note(
            "Les contrats et bulletins du salarié sont gardés pour les contrôles sociaux."
        )

    async def _remove_product(self, row: Any) -> None:
        """Fiche du groupe et ses versions locales.

        Un produit qui a servi ne part qu'avec ``erase`` : ses mouvements
        disparaissent, ses documents gardent la désignation et les montants.
        """
        from app.core.services.record_lifecycle import EVERYWHERE, RecordLifecycle
        from app.modules.catalogue.models.product import Product

        root = row["override_of_id"] or row["id"]
        rows = (await self.session.execute(
            select(Product).where(or_(Product.id == root, Product.override_of_id == root))
            .execution_options(**EVERYWHERE)
        )).scalars().all()
        names = {item.id: item.name for item in rows}
        ids = list(names)
        usages = await RecordLifecycle.usages_of(self.session, rows)
        if usages and not self.erase:
            raise CorrectionRefused(
                f"Ce produit a déjà servi ({', '.join(usages)}) : archivez-le depuis le "
                "catalogue, ou choisissez « Tout effacer »."
            )
        levels, movements = _table("stock_levels"), _table("stock_movements")
        stock = (await self.session.execute(
            select(levels, _table("warehouses").c.name.label("_warehouse"))
            .join(_table("warehouses"), _table("warehouses").c.id == levels.c.warehouse_id)
            .where(levels.c.product_id.in_(ids))
        )).mappings().all()
        if any(float(level["quantity_reserved"] or 0) > EPSILON for level in stock):
            raise CorrectionRefused(
                "Ce produit est réservé par une commande en cours : corrigez d'abord la commande."
            )
        for level in stock:
            self.copies.append({"type": "stock_level", **_snapshot(level)})
            if abs(float(level["quantity_on_hand"] or 0)) > EPSILON:
                self.report.stock.append({
                    "product": names[level["product_id"]], "warehouse": level["_warehouse"],
                    "quantity": -float(level["quantity_on_hand"]), "on_hand": 0.0,
                })
        moved = (await self.session.execute(
            select(movements).where(movements.c.product_id.in_(ids)).order_by(movements.c.id)
        )).mappings().all()
        if moved:
            self.copies += [{"type": "stock_movement", **_snapshot(item)} for item in moved]
            await self.session.execute(delete(movements).where(movements.c.product_id.in_(ids)))
            self.report.note(f"Mouvements de stock effacés : {len(moved)}.")
        # Une ligne sans désignation affichait le nom du produit : elle le garde.
        for table in Base.metadata.tables.values():
            if "product_id" in table.c and "description" in table.c:
                for product_id, name in names.items():
                    await self.session.execute(
                        update(table).where(
                            table.c.product_id == product_id,
                            func.coalesce(table.c.description, "") == "",
                        ).values(description=name)
                    )
        if usages:
            self.report.note(
                "Les documents existants gardent la désignation, les quantités et les montants. "
                "Aucune écriture comptable n'est modifiée."
            )
        products = _table("products")
        for key in {item.image_key for item in rows if item.image_key}:
            if not await self.session.scalar(select(func.count()).select_from(products).where(
                products.c.image_key == key, products.c.id.not_in(ids),
            )):
                self.files.append(key)
        copies = (await self.session.execute(
            select(products).where(products.c.id.in_(ids))
        )).mappings().all()
        self.copies += [{"type": "product", **_snapshot(item)} for item in copies]
        self.seen |= {("product", item) for item in ids}
        self.report.removed.append(self._line("product", row))
        if len(ids) > 1:
            self.report.note("La fiche est retirée de tous les établissements.")
        await self._drop("products", ids)

    async def _remove_entry(self, row: Any) -> None:
        source = next(
            (kind for kind, spec in SPECS.items() if row["source_type"] in spec.sources), None
        )
        if source and row["source_id"] and await self._ids(
            SPECS[source].table, id=row["source_id"]
        ):
            piece = self._title(source, await self._row(source, row["source_id"]))
            raise CorrectionRefused(
                f"Cette écriture vient d'une pièce ({SPECS[source].label.lower()} {piece}) : "
                "corrigez la pièce, l'écriture suivra."
            )
        if row["source_type"] in ("fiscal_year_closing", "fiscal_year_opening"):
            raise CorrectionRefused(
                "Cette écriture vient de la clôture : rouvrez l'exercice, elle s'annulera."
            )
        if row["source_type"] == "depreciation" and row["source_id"] and await self._ids(
            "depreciations", id=row["source_id"]
        ):
            raise CorrectionRefused(
                "Cette écriture vient d'une immobilisation : supprimez l'immobilisation."
            )
        if row["status"] == "draft" or self.erase:
            # L'annulation suit toujours l'écriture qu'elle compense.
            entries = [row["id"], *await self._ids("journal_entries", reversal_of_id=row["id"])]
            if row["reversal_of_id"]:
                entries.append(row["reversal_of_id"])
            await self._erase_entries(entries)
            return
        if row["reversal_of_id"] or await self._ids("journal_entries", reversal_of_id=row["id"]):
            raise CorrectionRefused(
                "Cette écriture est déjà annulée : ses montants se compensent au journal."
            )
        await self._reverse(row["id"])

    # ------------------------------------------------------------------ #
    # Effets d'une pièce
    # ------------------------------------------------------------------ #
    async def _undo(self, kind: str, row: Any, *, removing: bool) -> None:
        record_id = row["id"]
        spec = SPECS[kind]
        if kind == "order":
            from app.modules.stock.services.stock_service import StockService

            await StockService(self.session).release_order(record_id)
        elif kind == "payment" and row["status"] not in ("draft", "cancelled", "failed"):
            await self._unsettle("invoices", row["invoice_id"], row["amount"])
            allocations = _table("invoice_allocations")
            await self.session.execute(
                delete(allocations).where(allocations.c.payment_id == record_id)
            )
        elif kind == "supplier_payment":
            await self._unsettle("supplier_invoices", row["supplier_invoice_id"], row["amount"])
        elif kind == "credit_note" and row["status"] == "applied":
            await self._unapply_credit(row)
        elif kind == "purchase_reception" and row["status"] == "validated":
            await self._unreceive(row)
        elif kind == "payslip" and row["run_id"]:
            await self._unpay_run(row["run_id"])
        elif kind == "payroll_run" and not removing:
            for payslip in await self._ids("payslips", run_id=record_id):
                await self._reopen("payslip", payslip)
        elif kind == "fixed_asset":
            for item in await self._ids("depreciations", asset_id=record_id):
                await self._clear_source("depreciation", item)
        elif kind == "expense" and removing and row["attachment_key"]:
            self.files.append(row["attachment_key"])
        elif kind == "fiscal_year":
            if row["status"] == "closed":
                raise CorrectionRefused("Rouvrez d'abord cet exercice.")
            if await self._ids("journal_entries", fiscal_year_id=record_id):
                raise CorrectionRefused(
                    "Cet exercice contient des écritures : il ne peut pas être supprimé."
                )
        elif kind == "warehouse":
            levels = _table("stock_levels")
            if await self.session.scalar(select(func.count()).select_from(levels).where(
                levels.c.warehouse_id == record_id,
                or_(levels.c.quantity_on_hand != 0, levels.c.quantity_reserved != 0),
            )):
                raise CorrectionRefused(
                    "Cet entrepôt contient du stock : transférez-le avant de le supprimer."
                )
            movements = _table("stock_movements")
            if await self.session.scalar(select(func.count()).select_from(movements).where(or_(
                movements.c.warehouse_id == record_id,
                movements.c.target_warehouse_id == record_id,
            ))):
                raise CorrectionRefused(
                    "Cet entrepôt a des mouvements de stock : rendez-le inactif avec « Modifier »."
                )
        elif kind == "stock_movement":
            await self._undo_movement(row)
        if spec.stock:
            await self._restock(kind, row)
        for source in spec.sources:
            await self._clear_source(source, record_id)

    async def _unsettle(self, table: str, invoice_id: int | None, amount: Any) -> None:
        """Retire une somme réglée d'une facture et recalcule son état."""
        target = _table(table)
        kind = BY_TABLE[table]
        if invoice_id is None or (kind, invoice_id) in self.seen:
            return
        invoice = (await self.session.execute(
            select(target).where(target.c.id == invoice_id).with_for_update()
        )).mappings().one_or_none()
        if invoice is None:
            return
        paid = max(float(invoice["paid_amount"] or 0) - float(amount or 0), 0.0)
        values: dict[str, Any] = {"paid_amount": paid}
        if invoice["status"] in ("paid", "partially_paid", "posted"):
            values["status"] = (
                "partially_paid" if paid > EPSILON and table == "invoices" else "posted"
            )
        await self._set(table, [invoice_id], values)
        self.report.note(
            f"{SPECS[kind].label} {invoice['reference']} : le montant déjà réglé est recalculé."
        )

    async def _unapply_credit(self, row: Any) -> None:
        """Retire l'avoir de sa facture.

        La part imputée n'est pas enregistrée : c'est ce que les paiements
        n'expliquent pas, dans la limite du montant de l'avoir.
        """
        table = "invoices" if row["type"] == "customer" else "supplier_invoices"
        invoice_id = row["original_invoice_id"]
        if invoice_id is None:
            return
        target = _table(table)
        paid = await self.session.scalar(
            select(target.c.paid_amount).where(target.c.id == invoice_id)
        )
        if table == "invoices":
            payments = _table("payments")
            settled = select(func.sum(payments.c.amount)).where(
                payments.c.invoice_id == invoice_id,
                payments.c.status.not_in(("draft", "cancelled", "failed")),
            )
        else:
            payments = _table("supplier_payments")
            settled = select(func.sum(payments.c.amount)).where(
                payments.c.supplier_invoice_id == invoice_id
            )
        by_credit = float(paid or 0) - float(await self.session.scalar(settled) or 0)
        await self._unsettle(
            table, invoice_id, max(min(by_credit, float(row["amount_total"] or 0)), 0.0)
        )

    async def _unreceive(self, row: Any) -> None:
        """Retire les quantités reçues de la commande d'achat."""
        lines, ordered = _table("purchase_reception_lines"), _table("purchase_order_lines")
        for line_id, quantity in (await self.session.execute(
            select(lines.c.order_line_id, func.sum(lines.c.quantity))
            .where(lines.c.reception_id == row["id"], lines.c.order_line_id.is_not(None))
            .group_by(lines.c.order_line_id)
        )).all():
            received = await self.session.scalar(
                select(ordered.c.quantity_received).where(ordered.c.id == line_id)
            )
            await self._set("purchase_order_lines", [line_id], {
                "quantity_received": max(float(received or 0) - float(quantity or 0), 0.0)
            })
        orders = _table("purchase_orders")
        status = await self.session.scalar(
            select(orders.c.status).where(orders.c.id == row["order_id"])
        )
        if status in ("received", "partially_received"):
            left = await self.session.scalar(
                select(func.sum(ordered.c.quantity_received))
                .where(ordered.c.order_id == row["order_id"])
            )
            await self._set("purchase_orders", [row["order_id"]], {
                "status": "partially_received" if float(left or 0) > EPSILON else "confirmed"
            })

    async def _unpay_run(self, run_id: int) -> None:
        """Un bulletin payé ne se corrige pas seul : le lot redevient « à payer »."""
        if ("payroll_run", run_id) in self.seen:
            return
        runs = _table("payroll_runs")
        run = (await self.session.execute(
            select(runs).where(runs.c.id == run_id).with_for_update()
        )).mappings().one()
        if run["state"] != "paid":
            return
        await self._clear_source("payroll_payment", run_id)
        await self._set("payroll_runs", [run_id], {"state": "validated", "entry_id": None})
        await self._set("payslips", await self._ids("payslips", run_id=run_id, state="paid"),
                        {"state": "done"})
        self.report.note(
            f"Le lot de paie {run['reference']} redevient « validé » : son paiement est annulé "
            "et devra être enregistré de nouveau."
        )

    # ------------------------------------------------------------------ #
    # Stock
    # ------------------------------------------------------------------ #
    async def _shift(self, warehouse_id: int, product_id: int, quantity: float,
                     *, document: str, row: Any, label: str) -> None:
        """Ajoute ``quantity`` (signée) au stock, avec ou sans mouvement visible."""
        from app.modules.stock.services.stock_service import StockService

        service = StockService(self.session)
        await self.session.flush()
        if self.erase:
            level = await service.get_or_create_level(warehouse_id, product_id)
            level.quantity_on_hand = float(level.quantity_on_hand) + quantity
            await self.session.flush()
        else:
            movement = await service.record_movement(
                "return" if quantity > 0 else "outbound", warehouse_id, product_id,
                abs(quantity), reference_document=document, reference_id=row["id"],
                notes=f"Correction — {label}"[:200], allow_negative=True, commit=False,
            )
            movement.agency_id = row.get("agency_id")
            await self.session.flush()
        levels, products = _table("stock_levels"), _table("products")
        on_hand = await self.session.scalar(select(levels.c.quantity_on_hand).where(
            levels.c.warehouse_id == warehouse_id, levels.c.product_id == product_id,
        ))
        name = await self.session.scalar(
            select(products.c.name).where(products.c.id == product_id)
        )
        warehouse = await self.session.scalar(
            select(_table("warehouses").c.name).where(_table("warehouses").c.id == warehouse_id)
        )
        self.report.stock.append({
            "product": name, "warehouse": warehouse, "quantity": quantity,
            "on_hand": float(on_hand or 0),
        })
        if float(on_hand or 0) < -EPSILON:
            self.report.note(f"Le stock de « {name} » devient négatif : faites un inventaire.")

    async def _restock(self, kind: str, row: Any) -> None:
        """Ramène à zéro l'effet net de la pièce sur chaque stock."""
        spec = SPECS[kind]
        movements = _table("stock_movements")
        rows = (await self.session.execute(select(movements).where(
            movements.c.reference_document.in_(spec.stock),
            movements.c.reference_id == row["id"],
            movements.c.company_id == self.company_id,
        ).order_by(movements.c.id))).mappings().all()
        net: dict[tuple[int, int], float] = {}
        for item in rows:
            sign = 1 if item["movement_type"] in ("inbound", "return") else -1
            key = (item["warehouse_id"], item["product_id"])
            net[key] = net.get(key, 0.0) + sign * float(item["quantity"] or 0)
        for (warehouse_id, product_id), quantity in net.items():
            if abs(quantity) > EPSILON:
                document = spec.stock[-1] if quantity < 0 else spec.stock[0]
                await self._shift(
                    warehouse_id, product_id, -quantity, document=document, row=row,
                    label=f"{spec.label} {self._title(kind, row)}",
                )
        if self.erase and rows:
            self.copies += [{"type": "stock_movement", **_snapshot(item)} for item in rows]
            await self.session.execute(
                delete(movements).where(movements.c.id.in_([item["id"] for item in rows]))
            )

    async def _undo_movement(self, row: Any) -> None:
        """Mouvement supprimé à la main : toujours effacé, le stock suit."""
        owner = next(
            (kind for kind, spec in SPECS.items() if row["reference_document"] in spec.stock),
            None,
        )
        if owner and row["reference_id"] and await self._ids(
            SPECS[owner].table, id=row["reference_id"]
        ):
            piece = self._title(owner, await self._row(owner, row["reference_id"]))
            raise CorrectionRefused(
                f"Ce mouvement vient d'une pièce ({SPECS[owner].label.lower()} {piece}) : "
                "corrigez la pièce, le stock suivra."
            )
        quantity = float(row["quantity"] or 0)
        kind = row["movement_type"]
        if kind == "adjustment":
            self.report.note(
                "Un inventaire fixe le stock : le supprimer ne change pas la quantité actuelle. "
                "Faites un nouvel inventaire si elle est fausse."
            )
            return
        erase, self.erase = self.erase, True
        try:
            sign = -1 if kind in ("inbound", "return") else 1
            await self._shift(row["warehouse_id"], row["product_id"], sign * quantity,
                              document="", row=row, label="")
            if kind == "transfer":
                await self._shift(row["target_warehouse_id"], row["product_id"], -quantity,
                                  document="", row=row, label="")
        finally:
            self.erase = erase

    # ------------------------------------------------------------------ #
    # Écritures
    # ------------------------------------------------------------------ #
    async def _clear_source(self, source_type: str, source_id: int) -> None:
        entries = _table("journal_entries")
        rows = (await self.session.execute(select(entries).where(
            entries.c.company_id == self.company_id,
            entries.c.source_type == source_type, entries.c.source_id == source_id,
        ).order_by(entries.c.id))).mappings().all()
        if self.erase:
            await self._erase_entries([row["id"] for row in rows])
            return
        cancelled = {row["reversal_of_id"] for row in rows}
        for row in rows:
            if row["reversal_of_id"] is None and row["id"] not in cancelled:
                if row["status"] == "draft":
                    await self._erase_entries([row["id"]])
                else:
                    await self._reverse(row["id"])

    async def _reverse(self, entry_id: int) -> None:
        from app.modules.accounting.services.journal_service import LedgerService

        ledger = LedgerService(self.session)
        entry = await ledger.get_entry(entry_id, self.company_id)
        reversal = await ledger.reverse_entry(entry)
        self.report.entries.append({
            "reference": entry.reference, "action": "reversed",
            "by": reversal.reference, "amount": float(entry.total_debit or 0),
        })

    async def _erase_entries(self, ids: list[int]) -> None:
        if not ids:
            return
        entries, lines = _table("journal_entries"), _table("journal_entry_lines")
        years, bank = _table("fiscal_years"), _table("bank_statement_lines")
        rows = (await self.session.execute(
            select(entries).where(entries.c.id.in_(ids)).order_by(entries.c.id)
        )).mappings().all()
        for row in rows:
            closed = await self.session.scalar(select(years.c.name).where(
                years.c.company_id == self.company_id, years.c.status == "closed",
                years.c.start_date <= row["entry_date"], years.c.end_date >= row["entry_date"],
            ).limit(1))
            if closed:
                raise CorrectionRefused(
                    f"L'écriture {row['reference']} appartient à l'exercice clôturé « {closed} » : "
                    "choisissez l'écriture inverse, ou rouvrez d'abord l'exercice."
                )
        details = (await self.session.execute(
            select(lines).where(lines.c.entry_id.in_(ids)).order_by(lines.c.id)
        )).mappings().all()
        await self.session.execute(
            update(bank).where(bank.c.entry_line_id.in_([item["id"] for item in details]))
            .values(entry_line_id=None, reconciled_at=None, reconciled_by=None)
        )
        for name, column in _ENTRY_LINKS:
            target = _table(name)
            await self.session.execute(
                update(target).where(target.c[column].in_(ids)).values({column: None})
            )
        for row in rows:
            self.copies.append({
                "type": "journal_entry", **_snapshot(row),
                "lines": [
                    {"account": item["account_code"], "label": item["label"],
                     "debit": _plain(item["debit"]), "credit": _plain(item["credit"])}
                    for item in details if item["entry_id"] == row["id"]
                ],
            })
            self.report.entries.append({
                "reference": row["reference"], "action": "erased", "by": None,
                "amount": float(row["total_debit"] or 0),
            })
        await self._drop("journal_entries", ids)

    # ------------------------------------------------------------------ #
    # Réouverture
    # ------------------------------------------------------------------ #
    async def _reopen(self, kind: str, record_id: int) -> None:
        spec = SPECS[kind]
        if spec.reopen is None:
            raise CorrectionRefused(f"{spec.label} : ce type de pièce ne se rouvre pas.")
        row = await self._row(kind, record_id, lock=True)
        target = spec.reopen.get(spec.status or "")
        if row[spec.status] == target:
            if ("payroll_run", row.get("run_id")) in self.seen:
                return
            raise CorrectionRefused("Cette pièce est déjà modifiable.")
        self.seen.add((kind, record_id))
        # Rouvrir n'efface jamais : la pièce sera comptabilisée de nouveau.
        await self._undo(kind, row, removing=False)
        values = dict(spec.reopen)
        if kind == "expense" and row["on_credit"] and row["paid_on"]:
            values.update(payment_method="credit", paid_on=None, treasury_account=None)
        if kind == "delivery":
            lines = _table("delivery_lines")
            await self.session.execute(
                update(lines).where(lines.c.delivery_id == record_id).values(quantity_returned=0)
            )
        if kind == "invoice" and float(row["paid_amount"] or 0) > 0:
            self.report.note(
                "Les paiements restent rattachés : la facture retrouvera son solde à la validation."
            )
        if kind == "expense":
            self.report.note("La dépense redevient « à approuver » : corrigez-la, puis validez-la.")
        await self._set(spec.table, [record_id], values)


# ---------------------------------------------------------------------- #
# Recherche
# ---------------------------------------------------------------------- #
async def search(session: AsyncSession, company_id: int, kind: str, text: str = "",
                 limit: int = 50, offset: int = 0, record_id: int | None = None) -> dict[str, Any]:
    """Pièces d'un type, tous établissements confondus, la plus récente d'abord."""
    spec = SPECS[kind]
    table = _table(spec.table)
    partners = _table("partners")
    partner = next((table.c[name] for name in ("partner_id", "supplier_id") if name in table.c), None)
    conditions = [table.c.company_id == company_id] if "company_id" in table.c else []
    if record_id is not None:
        conditions.append(table.c.id == record_id)
    query, count = select(table), select(func.count()).select_from(table)
    if partner is not None:
        link = table.outerjoin(partners, partners.c.id == partner)
        query = select(table, partners.c.name.label("_partner")).select_from(link)
        count = select(func.count()).select_from(link)
    if text.strip():
        needle = f"%{text.strip().lower()}%"
        names = {spec.title, "reference", "number", "label", "name", "first_name", "description"}
        searched = [table.c[name] for name in sorted(names) if name in table.c]
        if partner is not None:
            searched.append(partners.c.name)
        conditions.append(or_(
            *(func.lower(cast(column, SqlString)).like(needle) for column in searched)
        ))
    rows = (await session.execute(
        query.where(*conditions).order_by(table.c.id.desc()).limit(limit).offset(offset)
    )).mappings().all()
    return {
        "total": await session.scalar(count.where(*conditions)) or 0,
        "items": [{
            "id": row["id"],
            "reference": SuperadminCorrection._title(kind, row),
            "partner": row["name"] if kind == "product" else row.get("_partner"),
            "status": row[spec.status] if spec.status else None,
            "amount": _plain(row[spec.amount]) if spec.amount else None,
            "date": str(row[spec.day])[:10] if spec.day and row[spec.day] else None,
            "can_reopen": spec.reopen is not None
            and row[spec.status or "id"] != spec.reopen.get(spec.status or ""),
            "href": spec.href.format(id=row["id"]) if spec.href else None,
            "fields": [{
                "name": name, "label": label, "value": _plain(row[name]),
                "kind": _field_kind(table.c[name]), "required": not table.c[name].nullable,
            } for name, label in spec.fields],
        } for row in rows],
    }


def _field_kind(column: Any) -> str:
    if column.type.python_type is bool:
        return "boolean"
    if isinstance(column.type, Date | DateTime):
        return "date"
    return "number" if isinstance(column.type, Numeric) else "text"


__all__ = ["SPECS", "CorrectionRefused", "ERASE", "REVERSE", "SuperadminCorrection", "search"]
