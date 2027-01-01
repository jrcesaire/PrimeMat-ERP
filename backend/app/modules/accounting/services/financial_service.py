"""
Service États financiers (SYSCOHADA).

Fournit :
- ``balance_report``   — balance générale (soldes débit/crédit par compte)
- ``trial_balance``    — balance de vérification (soldes non nuls)
- ``general_ledger``   — grand livre d'un compte (mouvements + cumul)
- ``journal_report``   — journal général (écritures d'une période)
- ``income_statement`` — compte de résultat (produits - charges)
- ``balance_sheet``    — bilan (actif / passif par grandes masses)

Principes :
- seules les écritures ``posted`` sont prises en compte
- le multi-entreprise est géré via ``company_id`` (tenant)
- les montants sont renvoyés en float, arrondis à 2 décimales
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.accounting.models.account import Account
from app.modules.accounting.models.journal_entry import JournalEntry, JournalEntryLine
from app.modules.accounting.services.account_service import (
    ACCOUNT_FETCH_LIMIT,
    AccountService,
)
from app.modules.accounting.services.journal_service import LedgerService
from app.modules.crm.models.partner import Partner
from app.modules.crm.services.partner_family import partner_family
from app.modules.invoicing.models.invoice import Invoice
from app.modules.invoicing.receivables import RECEIVABLE_STATUSES
from app.modules.purchases.models import SupplierInvoice

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ #
# Sections du bilan — (libellé, préfixes de comptes)
# ------------------------------------------------------------------ #
# Sections du bilan — (libellé, préfixes de comptes, règle).
#
# - ``signed`` : le compte appartient à ce côté du bilan quel que soit le signe
#   de son solde. Un amortissement (28) vient donc en **moins** à l'actif, un
#   report à nouveau débiteur (129) en moins au passif ;
# - ``by_sign`` : compte mixte (tiers, trésorerie), à l'actif s'il est débiteur,
#   au passif s'il est créditeur. Il figure dans une section de chaque côté.
#
# Tout compte des classes 1 à 5 relève d'une section signée ou de deux sections
# mixtes : c'est ce qui garantit l'équilibre du bilan.
_DEPRECIATED_THIRD_PARTIES = [f"49{digit}" for digit in range(9)]
_DEPRECIATED_TREASURY = [f"59{digit}" for digit in range(9)]

BALANCE_SHEET_ASSETS: list[tuple[str, list[str], str]] = [
    ("Immobilisations incorporelles", ["21"], "signed"),
    ("Immobilisations corporelles", ["22", "23", "24"], "signed"),
    ("Avances et acomptes versés sur immobilisations", ["25"], "signed"),
    ("Immobilisations financières", ["26", "27"], "signed"),
    ("Amortissements et dépréciations des immobilisations", ["28", "29"], "signed"),
    ("Stocks et encours", ["31", "32", "33", "34", "35", "36", "37", "38"], "signed"),
    ("Dépréciations des stocks", ["39"], "signed"),
    ("Clients et comptes rattachés", ["41"], "by_sign"),
    ("Fournisseurs débiteurs", ["40"], "by_sign"),
    ("Autres créances", ["42", "43", "44", "45", "46", "47", "48"], "by_sign"),
    ("Dépréciations des comptes de tiers", _DEPRECIATED_THIRD_PARTIES, "signed"),
    ("Trésorerie-actif", ["50", "51", "52", "53", "54", "55", "56", "57", "58"], "by_sign"),
    ("Dépréciations de trésorerie", _DEPRECIATED_TREASURY, "signed"),
]

BALANCE_SHEET_LIABILITIES: list[tuple[str, list[str], str]] = [
    ("Capital ou dotation", ["100", "101", "102", "103", "104", "109"], "signed"),
    ("Primes et écarts de réévaluation", ["105", "106", "107", "108"], "signed"),
    ("Réserves", ["11"], "signed"),
    ("Report à nouveau", ["12"], "signed"),
    ("Résultat net de l'exercice", ["13"], "signed"),
    ("Subventions d'investissement", ["14"], "signed"),
    ("Provisions réglementées", ["15"], "signed"),
    ("Dettes financières et assimilées", ["16", "17", "18"], "signed"),
    ("Provisions financières pour risques et charges", ["19"], "signed"),
    ("Clients, avances reçues", ["41"], "by_sign"),
    ("Fournisseurs et comptes rattachés", ["40"], "by_sign"),
    ("Dettes fiscales et sociales", ["42", "43", "44", "45"], "by_sign"),
    ("Autres dettes", ["46", "471", "472", "473", "474", "475", "476", "478", "479", "470"], "by_sign"),
    ("Produits constatés d'avance", ["477"], "by_sign"),
    ("Dettes hors activités ordinaires", ["48"], "by_sign"),
    ("Provisions pour risques à court terme", ["499", "599"], "signed"),
    ("Trésorerie-passif", ["50", "51", "52", "53", "54", "55", "56", "57", "58"], "by_sign"),
]


# ------------------------------------------------------------------ #
# Sections du compte de résultat
# ------------------------------------------------------------------ #
INCOME_SECTIONS: list[tuple[str, str, list[str]]] = [
    ("Ventes", "income", ["70"]),
    ("Subventions d'exploitation", "income", ["71"]),
    ("Production immobilisée", "income", ["72"]),
    ("Variations des stocks", "income", ["73"]),
    ("Autres produits", "income", ["75"]),
    ("Revenus financiers", "income", ["77"]),
    ("Transferts de charges", "income", ["78"]),
    ("Reprises de provisions", "income", ["79"]),
    ("Produits des cessions d'immobilisations", "income", ["82"]),
    ("Produits hors activités ordinaires", "income", ["84", "86", "88"]),
]

EXPENSE_SECTIONS: list[tuple[str, str, list[str]]] = [
    ("Achats", "expense", ["60"]),
    ("Transports", "expense", ["61"]),
    ("Services extérieurs", "expense", ["62"]),
    ("Autres services extérieurs", "expense", ["63"]),
    ("Impôts et taxes", "expense", ["64"]),
    ("Autres charges", "expense", ["65"]),
    ("Charges de personnel", "expense", ["66"]),
    ("Frais financiers et charges assimilées", "expense", ["67"]),
    ("Dotations aux amortissements", "expense", ["68"]),
    ("Dotations aux provisions", "expense", ["69"]),
    ("Valeurs comptables des cessions d'immobilisations", "expense", ["81"]),
    ("Charges hors activités ordinaires", "expense", ["83", "85"]),
    ("Participation des travailleurs", "expense", ["87"]),
    ("Impôts sur le résultat", "expense", ["89"]),
]


def compute_balance_sheet(balances: list[dict]) -> dict:
    """Bilan calculé à partir des soldes (``account_code``, ``balance`` signé).

    Le résultat des classes 6 à 8 non soldées est ajouté au résultat net s'il
    est bénéficiaire, ou présenté à l'actif s'il est déficitaire.
    """

    def _section(sections: list[tuple[str, list[str], str]], side: int) -> list[dict]:
        """``side`` : +1 pour l'actif (débit positif), -1 pour le passif."""
        lines = []
        for label, prefixes, rule in sections:
            amounts = [
                side * row["balance"]
                for row in balances
                if row["account_code"].startswith(tuple(prefixes))
            ]
            if rule == "by_sign":
                amounts = [amount for amount in amounts if amount > 0]
            lines.append({"label": label, "amount": round(sum(amounts), 2)})
        return lines

    assets = _section(BALANCE_SHEET_ASSETS, 1)
    liabilities = _section(BALANCE_SHEET_LIABILITIES, -1)
    result = round(
        sum(-row["balance"] for row in balances if row["account_code"][:1] in "678"), 2
    )
    if result >= 0:
        for line in liabilities:
            if line["label"] == "Résultat net de l'exercice":
                line["amount"] = round(line["amount"] + result, 2)
    else:
        assets.append(
            {"label": "Résultat net de l'exercice (perte)", "amount": -result}
        )
    return {
        "assets": assets,
        "liabilities": liabilities,
        "total_assets": round(sum(line["amount"] for line in assets), 2),
        "total_liabilities": round(sum(line["amount"] for line in liabilities), 2),
        "net_income": result,
    }


class FinancialService:
    """États financiers SYSCOHADA."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.accounts = AccountService(session)
        self.ledger = LedgerService(session)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    async def _account_map(self, company_id: int) -> dict[str, Account]:
        rows = await self.accounts.list_accounts(
            company_id, active_only=False, limit=ACCOUNT_FETCH_LIMIT
        )
        return {a.code: a for a in rows}

    # ------------------------------------------------------------------ #
    # Balance générale
    # ------------------------------------------------------------------ #
    async def balance_report(
        self, company_id: int, date_from: date | None = None, date_to: date | None = None
    ) -> dict:
        """Balance générale : soldes débit/crédit par compte (toutes classes)."""
        balances = await self.ledger.account_balances(
            company_id, date_from=date_from, date_to=date_to
        )
        account_map = await self._account_map(company_id)

        lines = []
        total_debit = total_credit = 0.0
        for b in balances:
            acc = account_map.get(b["account_code"])
            if acc is None:
                continue
            debit = b["debit"]
            credit = b["credit"]
            total_debit += debit
            total_credit += credit
            lines.append(
                {
                    "account_code": acc.code,
                    "account_name": acc.name,
                    "class_no": acc.class_no,
                    "debit": round(debit, 2),
                    "credit": round(credit, 2),
                    "balance": round(b["balance"], 2),
                }
            )
        return {
            "company_id": company_id,
            "date_from": date_from,
            "date_to": date_to,
            "lines": lines,
            "total_debit": round(total_debit, 2),
            "total_credit": round(total_credit, 2),
        }

    # ------------------------------------------------------------------ #
    # Balance de vérification (soldes résiduels non nuls)
    # ------------------------------------------------------------------ #
    async def trial_balance(self, company_id: int) -> dict:
        """Soldes non nuls — base de la balance de vérification."""
        balances = await self.ledger.account_balances(company_id)
        account_map = await self._account_map(company_id)
        lines = []
        total_debit = total_credit = 0.0
        for b in balances:
            acc = account_map.get(b["account_code"])
            if acc is None or abs(b["balance"]) < 0.005:
                continue
            balance = b["balance"]
            if balance > 0:
                debit, credit = balance, 0.0
            else:
                debit, credit = 0.0, -balance
            total_debit += debit
            total_credit += credit
            lines.append(
                {
                    "account_code": acc.code,
                    "account_name": acc.name,
                    "debit": round(debit, 2),
                    "credit": round(credit, 2),
                    "balance": round(balance, 2),
                }
            )
        return {
            "company_id": company_id,
            "lines": lines,
            "total_debit": round(total_debit, 2),
            "total_credit": round(total_credit, 2),
            "balanced": abs(total_debit - total_credit) < 0.01,
        }

    # ------------------------------------------------------------------ #
    # Grand livre
    # ------------------------------------------------------------------ #
    async def general_ledger(
        self, company_id: int, account_code: str,
        date_from: date | None = None, date_to: date | None = None,
    ) -> dict:
        """Grand livre d'un compte : mouvements chronologiques + cumul."""
        account_code = await self.accounts.match_code(company_id, account_code)
        movements, opening, closing, total_debit, total_credit = (
            await self.ledger.account_movements(
                company_id, account_code, date_from=date_from, date_to=date_to
            )
        )
        account = await self.accounts.get_account(company_id, account_code)
        account_name = account.name if account else account_code
        return {
            "account_code": account_code,
            "account_name": account_name,
            "date_from": date_from,
            "date_to": date_to,
            "opening_balance": round(opening, 2),
            "closing_balance": round(closing, 2),
            "total_debit": round(total_debit, 2),
            "total_credit": round(total_credit, 2),
            "movements": movements,
        }

    # ------------------------------------------------------------------ #
    # Journal général
    # ------------------------------------------------------------------ #
    async def journal_report(
        self, company_id: int, journal_code: str | None = None,
        date_from: date | None = None, date_to: date | None = None,
    ) -> dict:
        """Journal général : écritures publiées d'une période (ou par journal)."""
        entries = await self.ledger.list_entries(
            company_id, limit=1000,
            date_from=date_from, date_to=date_to, journal_code=journal_code,
        )
        lines = []
        total_debit = total_credit = 0.0
        for e in entries:
            for l in e.lines:
                total_debit += float(l.debit)
                total_credit += float(l.credit)
            lines.append(
                {
                    "reference": e.reference,
                    "entry_date": e.entry_date,
                    "journal_code": e.journal_code,
                    "description": e.description,
                    "status": e.status,
                    "lines": [
                        {
                            "account_code": l.account_code,
                            "label": l.label,
                            "debit": float(l.debit),
                            "credit": float(l.credit),
                        }
                        for l in e.lines
                    ],
                }
            )
        return {
            "company_id": company_id,
            "journal_code": journal_code,
            "date_from": date_from,
            "date_to": date_to,
            "entries": lines,
            "total_debit": round(total_debit, 2),
            "total_credit": round(total_credit, 2),
        }

    # ------------------------------------------------------------------ #
    # Compte de résultat
    # ------------------------------------------------------------------ #
    async def income_statement(
        self, company_id: int, date_from: date | None = None, date_to: date | None = None
    ) -> dict:
        """Compte de résultat SYSCOHADA (produits - charges)."""
        balances = await self.ledger.account_balances(
            company_id, date_from=date_from, date_to=date_to
        )
        account_map = await self._account_map(company_id)

        def _sum(codes: list[str], sign: int) -> float:
            return round(
                sum(
                    sign * b["balance"]
                    for b in balances
                    if any(b["account_code"].startswith(c) for c in codes)
                ),
                2,
            )

        # Produits : solde créditeur (négatif) → signe -1 pour un montant positif.
        income_lines = [
            {"label": label, "codes": codes, "amount": _sum(codes, sign=-1)}
            for label, _, codes in INCOME_SECTIONS
        ]
        # Charges : solde débiteur (positif) → signe +1.
        expense_lines = [
            {"label": label, "codes": codes, "amount": _sum(codes, sign=1)}
            for label, _, codes in EXPENSE_SECTIONS
        ]

        total_income = round(sum(l["amount"] for l in income_lines), 2)
        total_expense = round(sum(l["amount"] for l in expense_lines), 2)
        net_income = round(total_income - total_expense, 2)

        return {
            "company_id": company_id,
            "date_from": date_from,
            "date_to": date_to,
            "income": income_lines,
            "expenses": expense_lines,
            "total_income": total_income,
            "total_expenses": total_expense,
            "net_income": net_income,
        }

    # ------------------------------------------------------------------ #
    # Bilan
    # ------------------------------------------------------------------ #
    async def balance_sheet(
        self, company_id: int, as_of: date | None = None
    ) -> dict:
        """Bilan SYSCOHADA (actif / passif par grandes masses).

        Règles de présentation : voir ``BALANCE_SHEET_ASSETS`` et
        ``compute_balance_sheet``.
        """
        balances = await self.ledger.account_balances(company_id, date_to=as_of)
        return {
            "company_id": company_id,
            "as_of": as_of,
            **compute_balance_sheet(balances),
        }

    # ------------------------------------------------------------------ #
    # Balance âgée (aging clients / fournisseurs)
    # ------------------------------------------------------------------ #
    async def aged_balance(
        self,
        company_id: int,
        partner_type: str = "customer",
        as_of: date | None = None,
    ) -> dict:
        """Balance âgée par tiers : créances (clients) ou dettes (fournisseurs).

        Tranches d'échéance : ``not_due`` (non échues), ``d0_30``, ``d31_60``,
        ``d61_90``, ``d90_plus`` jours de retard. L'ancienneté se calcule
        depuis ``due_date`` (à défaut ``invoice_date``).

        Seules les factures non soldées émises au plus tard ``as_of`` sont
        retenues — brouillons, proformas, annulations et avoirs exclus.
        """
        as_of = as_of or date.today()
        excluded = ("draft", "proforma", "cancelled", "credit")

        if partner_type == "supplier":
            residual = SupplierInvoice.amount_total - SupplierInvoice.paid_amount
            stmt = (
                select(SupplierInvoice, Partner.name.label("partner_name"))
                .join(Partner, Partner.id == SupplierInvoice.supplier_id)
                .where(
                    SupplierInvoice.company_id == company_id,
                    ~SupplierInvoice.status.in_(excluded),
                    residual > 0.005,
                    SupplierInvoice.invoice_date <= as_of,
                )
            )
        else:
            partner_type = "customer"
            residual = Invoice.amount_total - Invoice.paid_amount
            stmt = (
                select(Invoice, Partner.name.label("partner_name"))
                .join(Partner, Partner.id == Invoice.partner_id)
                .where(
                    Invoice.company_id == company_id,
                    Invoice.status.in_(RECEIVABLE_STATUSES),
                    residual > 0.005,
                    Invoice.invoice_date <= as_of,
                )
            )

        rows = (await self.session.execute(stmt)).all()

        grouped: dict[int, dict] = {}
        for obj, partner_name in rows:
            due = obj.due_date or obj.invoice_date
            late_days = (as_of - due).days
            if late_days < 0:
                key = "not_due"
            elif late_days <= 30:
                key = "d0_30"
            elif late_days <= 60:
                key = "d31_60"
            elif late_days <= 90:
                key = "d61_90"
            else:
                key = "d90_plus"

            pid = obj.partner_id if partner_type == "customer" else obj.supplier_id
            entry = grouped.get(pid)
            if entry is None:
                entry = grouped[pid] = {
                    "partner_id": pid,
                    "partner_name": partner_name,
                    "invoice_count": 0,
                    "total_due": 0.0,
                    "not_due": 0.0,
                    "d0_30": 0.0,
                    "d31_60": 0.0,
                    "d61_90": 0.0,
                    "d90_plus": 0.0,
                }
            amount = max(float(obj.amount_total) - float(obj.paid_amount), 0.0)
            entry["invoice_count"] += 1
            entry["total_due"] += amount
            entry[key] += amount

        keys = ("total_due", "not_due", "d0_30", "d31_60", "d61_90", "d90_plus")
        lines = sorted(grouped.values(), key=lambda x: -x["total_due"])
        totals = {k: 0.0 for k in keys}
        for line in lines:
            for k in keys:
                line[k] = round(line[k], 2)
                totals[k] += line[k]
        totals = {k: round(v, 2) for k, v in totals.items()}

        return {
            "company_id": company_id,
            "partner_type": partner_type,
            "as_of": as_of,
            "lines": lines,
            "totals": totals,
            "total_due": totals["total_due"],
        }

    # ------------------------------------------------------------------ #
    # Grand livre auxiliaire (par tiers)
    # ------------------------------------------------------------------ #
    async def partner_ledger(
        self,
        company_id: int,
        partner_id: int,
        date_from: date | None = None,
        date_to: date | None = None,
        kind: str | None = None,
    ) -> dict:
        """Grand livre auxiliaire d'un tiers : mouvements + solde progressif.

        Les mouvements proviennent des lignes d'écriture portant le tiers
        (``JournalEntryLine.partner_id``), renseigné par la comptabilisation
        automatique des factures (411/401) et des règlements. Toutes les fiches
        du tiers, commune et locales, sont réunies.

        ``kind`` (``customer`` ou ``supplier``) limite aux comptes de clients
        (41) ou de fournisseurs (40) : un tiers à la fois client et fournisseur
        a deux grands livres distincts.
        """
        partner = await self.session.get(Partner, partner_id)
        if partner is None or partner.company_id != company_id:
            raise ValueError(f"Tiers {partner_id} introuvable.")

        base_conditions = [
            JournalEntry.company_id == company_id,
            JournalEntry.status == "posted",
            JournalEntryLine.partner_id.in_(await partner_family(self.session, partner)),
        ]
        if kind is not None:
            prefix = "41" if kind == "customer" else "40"
            base_conditions.append(JournalEntryLine.account_code.like(f"{prefix}%"))

        async def _rows(*extra) -> list:
            stmt = (
                select(JournalEntryLine, JournalEntry)
                .join(JournalEntry, JournalEntry.id == JournalEntryLine.entry_id)
                .where(*base_conditions, *extra)
                .order_by(JournalEntry.entry_date, JournalEntry.id)
            )
            return list((await self.session.execute(stmt)).all())

        # Solde d'ouverture : mouvements strictement antérieurs à la période.
        opening = 0.0
        if date_from:
            prior = await _rows(JournalEntry.entry_date < date_from)
            opening = sum(
                float(line.debit or 0) - float(line.credit or 0)
                for line, _ in prior
            )

        extra = []
        if date_from:
            extra.append(JournalEntry.entry_date >= date_from)
        if date_to:
            extra.append(JournalEntry.entry_date <= date_to)
        rows = await _rows(*extra)
        account_map = await self._account_map(company_id)

        lines: list[dict] = []
        running = opening
        total_debit = total_credit = 0.0
        for line, entry in rows:
            debit = float(line.debit or 0)
            credit = float(line.credit or 0)
            running += debit - credit
            total_debit += debit
            total_credit += credit
            account = account_map.get(line.account_code)
            lines.append(
                {
                    "entry_id": entry.id,
                    "reference": entry.reference,
                    "entry_date": entry.entry_date,
                    "journal_code": entry.journal_code,
                    "account_code": line.account_code,
                    "account_name": (
                        account.name if account else line.account_code
                    ),
                    "label": line.label,
                    "debit": round(debit, 2),
                    "credit": round(credit, 2),
                    "balance": round(running, 2),
                }
            )

        return {
            "company_id": company_id,
            "partner_id": partner_id,
            "partner_name": partner.name,
            "partner_code": partner.code,
            "auxiliary_account": (
                partner.supplier_account
                if kind == "supplier"
                else partner.customer_account
            ),
            "date_from": date_from,
            "date_to": date_to,
            "opening_balance": round(opening, 2),
            "total_debit": round(total_debit, 2),
            "total_credit": round(total_credit, 2),
            "closing_balance": round(running, 2),
            "lines": lines,
        }

    # ------------------------------------------------------------------ #
    # Chéancier (échéances à venir)
    # ------------------------------------------------------------------ #
    async def payment_schedule(
        self,
        company_id: int,
        partner_type: str = "customer",
        as_of: date | None = None,
        horizon_days: int = 90,
    ) -> dict:
        """Chéancier : échéances à venir (et retards) des factures non soldées.

        Chaque échéance est mesurée en **jours restants** par rapport à
        ``as_of`` (négatif = en retard) et rangée dans une tranche :
        ``overdue``, ``d0_30``, ``d31_60``, ``d61_90``, ``d90_plus``.
        """
        as_of = as_of or date.today()
        horizon = as_of + timedelta(days=max(horizon_days, 0))
        excluded = ("draft", "proforma", "cancelled", "credit")

        if partner_type == "supplier":
            residual = SupplierInvoice.amount_total - SupplierInvoice.paid_amount
            stmt = (
                select(SupplierInvoice, Partner.name.label("partner_name"))
                .join(Partner, Partner.id == SupplierInvoice.supplier_id)
                .where(
                    SupplierInvoice.company_id == company_id,
                    ~SupplierInvoice.status.in_(excluded),
                    residual > 0.005,
                    func.coalesce(
                        SupplierInvoice.due_date, SupplierInvoice.invoice_date
                    )
                    <= horizon,
                )
            )
        else:
            partner_type = "customer"
            residual = Invoice.amount_total - Invoice.paid_amount
            stmt = (
                select(Invoice, Partner.name.label("partner_name"))
                .join(Partner, Partner.id == Invoice.partner_id)
                .where(
                    Invoice.company_id == company_id,
                    Invoice.status.in_(RECEIVABLE_STATUSES),
                    residual > 0.005,
                    func.coalesce(Invoice.due_date, Invoice.invoice_date)
                    <= horizon,
                )
            )

        rows = (await self.session.execute(stmt)).all()
        lines: list[dict] = []
        for obj, partner_name in rows:
            due = obj.due_date or obj.invoice_date
            remaining_days = (due - as_of).days
            if remaining_days < 0:
                bucket = "overdue"
            elif remaining_days <= 30:
                bucket = "d0_30"
            elif remaining_days <= 60:
                bucket = "d31_60"
            elif remaining_days <= 90:
                bucket = "d61_90"
            else:
                bucket = "d90_plus"
            lines.append(
                {
                    "partner_id": (
                        obj.partner_id
                        if partner_type == "customer"
                        else obj.supplier_id
                    ),
                    "partner_name": partner_name,
                    "reference": obj.reference,
                    "invoice_date": obj.invoice_date,
                    "due_date": due,
                    "amount_due": round(
                        max(
                            float(obj.amount_total) - float(obj.paid_amount), 0.0
                        ),
                        2,
                    ),
                    "days_remaining": remaining_days,
                    "bucket": bucket,
                }
            )

        lines.sort(key=lambda line: (line["due_date"], line["partner_name"]))
        keys = ("overdue", "d0_30", "d31_60", "d61_90", "d90_plus")
        totals = {k: 0.0 for k in keys}
        for line in lines:
            totals[line["bucket"]] += line["amount_due"]
        totals = {k: round(v, 2) for k, v in totals.items()}

        return {
            "company_id": company_id,
            "partner_type": partner_type,
            "as_of": as_of,
            "horizon_days": horizon_days,
            "lines": lines,
            "totals": totals,
            "total": round(sum(totals.values()), 2),
        }

    # ------------------------------------------------------------------ #
    # Cash-flow (flux de trésorerie)
    # ------------------------------------------------------------------ #
    async def cash_flow(
        self,
        company_id: int,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict:
        """Flux de trésorerie : soldes d'ouverture/fin et mouvements par compte.

        Ne retient que les comptes de trésorerie (51x-53x, 54x, 55x, 57x,
        58x) des écritures ``posted``. ``inflows`` = débits (encaissements),
        ``outflows`` = crédits (décaissements), valeurs positives.
        """
        prefixes = ("51", "52", "53", "54", "55", "57", "58")
        is_treasury = or_(
            *[JournalEntryLine.account_code.like(f"{p}%") for p in prefixes]
        )
        account_map = await self._account_map(company_id)

        async def _movements(
            before: date | None = None,
            start: date | None = None,
            end: date | None = None,
        ) -> dict[str, tuple[float, float]]:
            stmt = (
                select(
                    JournalEntryLine.account_code,
                    func.coalesce(func.sum(JournalEntryLine.debit), 0.0).label("d"),
                    func.coalesce(func.sum(JournalEntryLine.credit), 0.0).label("c"),
                )
                .join(JournalEntry, JournalEntry.id == JournalEntryLine.entry_id)
                .where(
                    JournalEntry.company_id == company_id,
                    JournalEntry.status == "posted",
                    is_treasury,
                )
                .group_by(JournalEntryLine.account_code)
            )
            if before is not None:
                stmt = stmt.where(JournalEntry.entry_date < before)
            if start is not None:
                stmt = stmt.where(JournalEntry.entry_date >= start)
            if end is not None:
                stmt = stmt.where(JournalEntry.entry_date <= end)
            rows = (await self.session.execute(stmt)).all()
            return {code: (float(d), float(c)) for code, d, c in rows}

        opening_map = await _movements(before=date_from) if date_from else {}
        period_map = await _movements(start=date_from, end=date_to)

        by_account: list[dict] = []
        opening_balance = inflows = outflows = 0.0
        for code in sorted(set(opening_map) | set(period_map)):
            od, oc = opening_map.get(code, (0.0, 0.0))
            d, c = period_map.get(code, (0.0, 0.0))
            open_bal = od - oc
            close_bal = open_bal + d - c
            account = account_map.get(code)
            by_account.append(
                {
                    "account_code": code,
                    "account_name": account.name if account else code,
                    "opening_balance": round(open_bal, 2),
                    "inflows": round(d, 2),
                    "outflows": round(c, 2),
                    "net_flow": round(d - c, 2),
                    "closing_balance": round(close_bal, 2),
                }
            )
            opening_balance += open_bal
            inflows += d
            outflows += c

        return {
            "company_id": company_id,
            "date_from": date_from,
            "date_to": date_to,
            "opening_balance": round(opening_balance, 2),
            "inflows": round(inflows, 2),
            "outflows": round(outflows, 2),
            "net_flow": round(inflows - outflows, 2),
            "closing_balance": round(opening_balance + inflows - outflows, 2),
            "by_account": by_account,
        }


def _section_for(code: str, sections: list[tuple[str, list[str]]]) -> str:
    """Retourne le libellé de section pour un code, sinon ``""``."""
    for label, prefixes in sections:
        for p in prefixes:
            if code.startswith(p):
                return label
    return ""


__all__ = ["FinancialService"]