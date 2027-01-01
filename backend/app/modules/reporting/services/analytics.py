"""Service d'analytique BI — agrégats pour le module Reporting.

Les totaux sont calculés **par la base** : charger toutes les factures et leurs
lignes pour les additionner en Python bloquait le serveur dès quelques milliers
de documents. Les requêtes n'emploient que du SQL commun à SQLite et PostgreSQL.

Chaque requête porte son propre cloisonnement (``_scope``) au lieu du filtre
automatique, conçu pour des entités entières et non pour des agrégats joints.

Les métriques excluent les factures brouillon/proforma/annulées :
CA facturé = statuts ``posted | paid | partially_paid``.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Sequence

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.company import Agency
from app.core.tenant import (
    INCLUDE_ALL_AGENCIES,
    INCLUDE_ALL_TENANTS,
    get_current_agency,
    get_current_company,
)
from app.modules.catalogue.models.product import Product, ProductCategory
from app.modules.crm.models.partner import Partner
from app.modules.finance.models.expense import Expense
from app.modules.invoicing.models.invoice import Invoice, InvoiceLine
from app.modules.invoicing.receivables import AMOUNT_EPSILON, RECEIVABLE_STATUSES
from app.modules.payments.models.payment import Payment
from app.modules.sales.models.order import SalesOrder, SalesOrderLine
from app.shared.enums import PaymentStatus

# Statuts comptabilisés dans le chiffre d'affaires facturé
_REVENUE_STATUSES = ("posted", "paid", "partially_paid")


def _last_months(n: int) -> list[str]:
    """Clés ``YYYY-MM`` des n derniers mois (le mois courant en dernier)."""
    today = date.today().replace(day=1)
    keys: list[str] = []
    y, m = today.year, today.month
    for _ in range(n):
        keys.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    return list(reversed(keys))


class AnalyticsService:
    """Agrégats BI — établissement actif par défaut, consolidation sur demande.

    ``agency_ids=None`` : le filtre tenant automatique borne au site actif.
    ``agency_ids=[...]`` : agrégation explicite de ces établissements (D-04) ;
    le filtre automatique est levé pour laisser la requête couvrir la sélection.
    """

    def __init__(
        self, session: AsyncSession, agency_ids: Sequence[int] | None = None
    ):
        self.session = session
        self.agency_ids: list[int] | None = (
            None if agency_ids is None else [int(agency) for agency in agency_ids]
        )

    # ------------------------------------------------------------------ #
    # Cloisonnement
    # ------------------------------------------------------------------ #
    def _scope(self, model: type) -> list[Any]:
        """Conditions d'entreprise et d'établissement applicables à ``model``."""
        clauses: list[Any] = []
        company_id = get_current_company()
        if company_id is not None:
            clauses.append(model.company_id == company_id)
        if self.agency_ids is not None:
            clauses.append(model.agency_id.in_(self.agency_ids))
        elif (agency_id := get_current_agency()) is not None:
            clauses.append(
                or_(model.agency_id.is_(None), model.agency_id == agency_id)
            )
        return clauses

    async def _rows(self, stmt) -> list[Any]:  # noqa: ANN001
        """Exécute une requête déjà cloisonnée par ``_scope``."""
        result = await self.session.execute(
            stmt.execution_options(
                **{INCLUDE_ALL_TENANTS: True, INCLUDE_ALL_AGENCIES: True}
            )
        )
        return list(result.all())

    def _revenue(self) -> list[Any]:
        """Factures comptées dans le chiffre d'affaires."""
        return [Invoice.status.in_(_REVENUE_STATUSES), *self._scope(Invoice)]

    def _received(self) -> list[Any]:
        """Encaissements effectifs — un paiement en brouillon n'est pas reçu."""
        return [
            Payment.direction == "in",
            Payment.status == PaymentStatus.PAID.value,
            *self._scope(Payment),
        ]

    def _spent(self) -> list[Any]:
        """Dépenses comptabilisées — ni annulées, ni en attente d'accord."""
        return [Expense.status == "posted", *self._scope(Expense)]

    # ------------------------------------------------------------------ #
    # KPIs consolidés
    # ------------------------------------------------------------------ #
    async def kpis(self) -> dict[str, Any]:
        # Facture par facture : un acompte libre ou un avoir ne masque pas une
        # créance. Même définition que la Facturation et la balance âgée.
        due = Invoice.amount_total - func.coalesce(Invoice.paid_amount, 0)
        receivable = Invoice.status.in_(RECEIVABLE_STATUSES)
        total_invoiced, invoice_count, outstanding, outstanding_count = (
            await self._rows(
                select(
                    func.coalesce(func.sum(Invoice.amount_total), 0),
                    func.count(Invoice.id),
                    func.coalesce(
                        func.sum(case((and_(receivable, due > 0), due), else_=0)), 0
                    ),
                    func.coalesce(
                        func.sum(
                            case((and_(receivable, due > AMOUNT_EPSILON), 1), else_=0)
                        ),
                        0,
                    ),
                ).where(*self._revenue())
            )
        )[0]
        total_collected = float(
            (
                await self._rows(
                    select(func.coalesce(func.sum(Payment.amount), 0)).where(
                        *self._received()
                    )
                )
            )[0][0]
        )
        total_expenses = float(
            (
                await self._rows(
                    select(func.coalesce(func.sum(Expense.amount), 0)).where(
                        *self._spent()
                    )
                )
            )[0][0]
        )
        orders = {
            status: count
            for status, count in await self._rows(
                select(SalesOrder.status, func.count(SalesOrder.id))
                .where(*self._scope(SalesOrder))
                .group_by(SalesOrder.status)
            )
        }

        # Reste à livrer, commande par commande (confirmées non livrées)
        remaining = (
            select(
                (
                    func.coalesce(func.sum(SalesOrderLine.quantity_ordered), 0)
                    - func.coalesce(func.sum(SalesOrderLine.quantity_delivered), 0)
                ).label("quantity")
            )
            .join(SalesOrder, SalesOrder.id == SalesOrderLine.order_id)
            .where(SalesOrder.status == "confirmed", *self._scope(SalesOrder))
            .group_by(SalesOrder.id)
            .subquery()
        )
        pending_delivery = float(
            (
                await self._rows(
                    select(func.coalesce(func.sum(remaining.c.quantity), 0)).where(
                        remaining.c.quantity > 0
                    )
                )
            )[0][0]
        )

        total_invoiced = float(total_invoiced)
        return {
            "total_invoiced": total_invoiced,
            "total_collected": total_collected,
            "total_expenses": total_expenses,
            "cash_flow": total_collected - total_expenses,
            "outstanding": round(float(outstanding), 2),
            "outstanding_count": int(outstanding_count),
            "invoice_count": invoice_count,
            "orders_total": sum(orders.values()),
            "orders_confirmed": orders.get("confirmed", 0),
            "orders_draft": orders.get("draft", 0),
            "pending_delivery_qty": pending_delivery,
            "gross_margin": total_invoiced - total_expenses,
        }

    # ------------------------------------------------------------------ #
    # Consolidation par établissement (D-04)
    # ------------------------------------------------------------------ #
    async def agencies_summary(self) -> list[dict[str, Any]]:
        """CA facturé, encaissements et dépenses **par établissement**.

        Les lignes sont construites à partir des établissements autorisés : un
        site sans activité apparaît à zéro plutôt que d'être omis, pour que la
        consolidation reste lisible.
        """
        # Colonnes seules : évite de charger les relations de l'établissement
        # (utilisateurs, liens) pour un simple agrégat.
        agency_rows = (
            await self.session.execute(
                select(
                    Agency.id,
                    Agency.name,
                    Agency.short_code,
                    Agency.is_headquarters,
                ).order_by(Agency.is_headquarters.desc(), Agency.name)
            )
        ).all()
        wanted = set(self.agency_ids) if self.agency_ids is not None else None

        summary: dict[int, dict[str, Any]] = {}
        for agency_id, name, short_code, is_headquarters in agency_rows:
            if wanted is not None and agency_id not in wanted:
                continue
            summary[agency_id] = {
                "agency_id": agency_id,
                "name": name,
                "short_code": short_code or "",
                "is_headquarters": bool(is_headquarters),
                "invoiced": 0.0,
                "collected": 0.0,
                "expenses": 0.0,
                "invoice_count": 0,
            }

        for column, (model, amount, conditions), count_column in (
            ("invoiced", (Invoice, Invoice.amount_total, self._revenue()), "invoice_count"),
            ("collected", (Payment, Payment.amount, self._received()), None),
            ("expenses", (Expense, Expense.amount, self._spent()), None),
        ):
            for agency_id, total, count in await self._rows(
                select(model.agency_id, func.sum(amount), func.count(model.id))
                .where(*conditions)
                .group_by(model.agency_id)
            ):
                bucket = summary.get(agency_id or 0)
                if bucket is None:
                    continue
                bucket[column] = float(total or 0)
                if count_column:
                    bucket[count_column] = count
        return list(summary.values())

    # ------------------------------------------------------------------ #
    # Tendance mensuelle (CA facturé / encaissé / dépenses)
    # ------------------------------------------------------------------ #
    async def sales_trend(self, months: int = 6) -> list[dict[str, Any]]:
        months = max(1, min(months, 24))
        keys = _last_months(months)
        start = date.fromisoformat(f"{keys[0]}-01")
        buckets = {
            k: {"month": k, "invoiced": 0.0, "collected": 0.0, "expenses": 0.0}
            for k in keys
        }
        for column, day, amount, conditions in (
            ("invoiced", Invoice.invoice_date, Invoice.amount_total, self._revenue()),
            ("collected", Payment.payment_date, Payment.amount, self._received()),
            ("expenses", Expense.expense_date, Expense.amount, self._spent()),
        ):
            year, month = func.extract("year", day), func.extract("month", day)
            for y, m, total in await self._rows(
                select(year, month, func.sum(amount))
                .where(day >= start, *conditions)
                .group_by(year, month)
            ):
                # Une pièce postdatée tombe hors de la fenêtre affichée.
                bucket = buckets.get(f"{int(y):04d}-{int(m):02d}")
                if bucket is not None:
                    bucket[column] = float(total or 0)
        return [buckets[k] for k in keys]

    # ------------------------------------------------------------------ #
    # Top produits (par CA facturé)
    # ------------------------------------------------------------------ #
    async def top_products(self, limit: int = 10) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 50))
        label = func.coalesce(
            func.nullif(Product.name, ""),
            func.nullif(InvoiceLine.description, ""),
            "Non catégorisé",
        ).label("label")
        lines = (
            select(
                label,
                ProductCategory.name.label("category"),
                InvoiceLine.subtotal.label("subtotal"),
                InvoiceLine.quantity.label("quantity"),
            )
            .select_from(InvoiceLine)
            .join(Invoice, Invoice.id == InvoiceLine.invoice_id)
            .join(Product, Product.id == InvoiceLine.product_id, isouter=True)
            .join(
                ProductCategory,
                ProductCategory.id == Product.category_id,
                isouter=True,
            )
            .where(*self._revenue())
            .subquery()
        )
        revenue = func.coalesce(func.sum(lines.c.subtotal), 0)
        rows = await self._rows(
            select(
                lines.c.label,
                func.max(lines.c.category),
                revenue,
                func.coalesce(func.sum(lines.c.quantity), 0),
            )
            .group_by(lines.c.label)
            .order_by(revenue.desc(), lines.c.label)
            .limit(limit)
        )
        return [
            {
                "product": name,
                "category": category or "—",
                "revenue": float(total),
                "quantity": float(quantity),
            }
            for name, category, total, quantity in rows
        ]

    # ------------------------------------------------------------------ #
    # Top clients
    # ------------------------------------------------------------------ #
    async def top_partners(self, limit: int = 10) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 50))
        revenue = func.coalesce(func.sum(Invoice.amount_total), 0)
        rows = await self._rows(
            select(Invoice.partner_id, Partner.name, revenue, func.count(Invoice.id))
            .select_from(Invoice)
            .join(Partner, Partner.id == Invoice.partner_id, isouter=True)
            .where(*self._revenue())
            .group_by(Invoice.partner_id, Partner.name)
            .order_by(revenue.desc(), Invoice.partner_id)
            .limit(limit)
        )
        return [
            {
                "partner": name or f"#{partner_id}",
                "revenue": float(total),
                "invoice_count": count,
            }
            for partner_id, name, total, count in rows
        ]

    # ------------------------------------------------------------------ #
    # Répartitions
    # ------------------------------------------------------------------ #
    async def _breakdown(
        self, key: str, group, identifier, amount, conditions: list[Any]  # noqa: ANN001
    ) -> list[dict[str, Any]]:
        """Montant et nombre de pièces par valeur de ``group``."""
        total = func.coalesce(func.sum(amount), 0)
        rows = await self._rows(
            select(group, total, func.count(identifier))
            .where(*conditions)
            .group_by(group)
            .order_by(total.desc(), group)
        )
        return [
            {key: value, "amount": float(value_total), "count": count}
            for value, value_total, count in rows
        ]

    async def invoice_status(self) -> list[dict[str, Any]]:
        """Factures par statut."""
        return await self._breakdown(
            "status", Invoice.status, Invoice.id, Invoice.amount_total,
            self._scope(Invoice),
        )

    async def payments_by_method(self) -> list[dict[str, Any]]:
        """Encaissements par mode de paiement."""
        return await self._breakdown(
            "method", Payment.method, Payment.id, Payment.amount, self._received()
        )

    async def expenses_by_category(self) -> list[dict[str, Any]]:
        """Dépenses par catégorie."""
        return await self._breakdown(
            "category", Expense.category, Expense.id, Expense.amount,
            self._spent(),
        )
