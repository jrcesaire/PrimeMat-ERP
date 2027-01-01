"""Dépenses : saisie, accord, règlement, correction et annulation.

Une dépense comptabilisée et son écriture naissent dans la même transaction.
Une correction n'efface rien : l'écriture est annulée en négatif puis refaite.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from pathlib import PurePath
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.company import Company
from app.core.services import document_history as history
from app.core.services.sequence_service import SequenceService
from app.core.services.setting_service import SettingService
from app.core.storage import storage
from app.modules.accounting.data import treasury_kind
from app.modules.accounting.models.account import Account
from app.modules.accounting.models.journal_entry import JournalEntry
from app.modules.accounting.services.account_service import AccountService
from app.modules.accounting.services.fiscal_regime import TaxRegimeService
from app.modules.accounting.services.posting_service import PostingService
from app.modules.crm.models.partner import Partner
from app.modules.finance.data import TREASURY_PREFIXES, reserved_module
from app.modules.finance.models.expense import (
    CANCELLED,
    PENDING,
    POSTED,
    Expense,
    ExpenseCategory,
)
from app.modules.finance.models.treasury import TreasuryAccount
from app.modules.finance.schemas import ExpenseSettle, ExpenseWrite
from app.modules.finance.services.expense_category_service import (
    ExpenseCategoryService,
)
from app.shared.query import count_query

logger = logging.getLogger(__name__)

#: Seuil d'accord d'un responsable (0 = aucun accord demandé).
APPROVAL_KEY = "expense_approval_threshold"
ATTACHMENT_MAX_BYTES = 8 * 1024 * 1024
#: Signature du fichier → type servi au navigateur.
_ATTACHMENT_TYPES = (
    (b"%PDF-", "application/pdf"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
)


def attachment_type(raw: bytes) -> str | None:
    """Type d'un justificatif d'après son contenu, jamais d'après son nom."""
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return next((kind for magic, kind in _ATTACHMENT_TYPES if raw.startswith(magic)), None)


class ExpenseService:
    """Service des dépenses d'une entreprise."""

    def __init__(self, session: AsyncSession, company_id: int):
        self.session = session
        self.company_id = company_id
        self.posting = PostingService(session)

    # ------------------------------------------------------------------ #
    # Réglages
    # ------------------------------------------------------------------ #
    async def vat_allowed(self) -> bool:
        """La TVA ne se récupère que si le régime fiscal l'autorise."""
        company = await self.session.get(Company, self.company_id)
        return company is not None and not TaxRegimeService.is_tva_blocked(
            company.tax_regime
        )

    async def approval_threshold(self) -> float | None:
        raw = await SettingService(self.session).get(APPROVAL_KEY, None)
        try:
            return float(raw or 0) or None
        except (TypeError, ValueError):
            return None

    async def set_approval_threshold(self, amount: int) -> None:
        await SettingService(self.session).set(
            APPROVAL_KEY, str(amount), type="integer", company_id=self.company_id,
            description="Montant au-delà duquel une dépense attend l'accord d'un responsable",
        )

    async def treasury_choices(self) -> list[dict]:
        """Comptes de trésorerie actifs, rangés par nature de règlement."""
        rows = (
            await self.session.execute(
                select(TreasuryAccount)
                .where(
                    TreasuryAccount.company_id == self.company_id,
                    TreasuryAccount.is_active.is_(True),
                )
                .order_by(TreasuryAccount.code)
            )
        ).scalars()
        return [
            {"id": row.id, "name": row.name, "account_code": row.account_code, "kind": kind}
            for row in rows
            for kind, prefixes in TREASURY_PREFIXES.items()
            if row.account_code.startswith(prefixes)
        ]

    async def default_accounts(self) -> dict[str, str]:
        return {
            kind: await self.posting.account_code(self.company_id, kind)
            for kind in TREASURY_PREFIXES
        }

    async def _treasury_code(self, method: str, account_id: int | None) -> str:
        """Compte crédité : celui choisi, ou le compte par défaut du mode."""
        kind = treasury_kind(method)
        if account_id is None:
            return await self.posting.account_code(self.company_id, kind)
        for choice in await self.treasury_choices():
            if choice["id"] == account_id:
                if choice["kind"] != kind:
                    raise ValueError(
                        f"Le compte « {choice['name']} » ne correspond pas au mode de paiement."
                    )
                return choice["account_code"]
        raise ValueError("Compte de trésorerie introuvable ou désactivé.")

    # ------------------------------------------------------------------ #
    # Lecture
    # ------------------------------------------------------------------ #
    async def _describe(self, expenses: list[Expense]) -> list[Expense]:
        """Ajoute le nom du fournisseur et l'écart éventuel de compte."""
        suppliers = {row.supplier_id for row in expenses if row.supplier_id}
        names = {}
        if suppliers:
            names = dict(
                (
                    await self.session.execute(
                        select(Partner.id, Partner.name).where(Partner.id.in_(suppliers))
                    )
                ).tuples().all()
            )
        accounts = dict(
            (
                await self.session.execute(
                    select(ExpenseCategory.id, ExpenseCategory.account_code).where(
                        ExpenseCategory.company_id == self.company_id
                    )
                )
            ).tuples().all()
        )
        for row in expenses:
            row.supplier_name = names.get(row.supplier_id)
            row.account_mismatch = row.status != CANCELLED and (
                accounts.get(row.category_id) != row.charge_account
            )
        return expenses

    async def list_expenses(self, skip: int = 0, limit: int = 100) -> list[Expense]:
        result = await self.session.execute(
            select(Expense)
            .where(Expense.company_id == self.company_id)
            .order_by(Expense.id.desc())
            .offset(skip)
            .limit(limit)
        )
        return await self._describe(list(result.scalars().all()))

    async def count_expenses(self) -> int:
        return int(
            await self.session.scalar(
                count_query(select(Expense.id).where(Expense.company_id == self.company_id))
            )
            or 0
        )

    async def get_expense(self, expense_id: int, *, lock: bool = False) -> Expense | None:
        """Dépense visible depuis l'établissement actif, ou ``None``."""
        stmt = select(Expense).where(
            Expense.id == expense_id, Expense.company_id == self.company_id
        )
        if lock:
            # Un double clic ne doit pas régler ni annuler deux fois.
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        expense = (await self.session.execute(stmt)).scalar_one_or_none()
        if expense is not None:
            await self._describe([expense])
        return expense

    async def _account_names(self, codes: set[str]) -> dict[str, str]:
        rows = await self.session.execute(
            select(Account.code, Account.name).where(
                Account.company_id == self.company_id, Account.code.in_(codes)
            )
        )
        return dict(rows.tuples().all())

    async def entries(self, expense: Expense) -> list[dict]:
        """Écritures de la dépense et de son règlement, annulations comprises."""
        rows = list(
            (
                await self.session.execute(
                    select(JournalEntry)
                    .where(
                        JournalEntry.company_id == self.company_id,
                        JournalEntry.source_type.in_(("expense", "expense_payment")),
                        JournalEntry.source_id == expense.id,
                    )
                    .order_by(JournalEntry.id)
                )
            ).scalars().unique()
        )
        names = await self._account_names(
            {line.account_code for row in rows for line in row.lines}
        )
        return [
            {
                "reference": row.reference,
                "entry_date": row.entry_date,
                "journal_code": row.journal_code,
                "description": row.description,
                "lines": [
                    {
                        "account_code": line.account_code,
                        "account_name": names.get(line.account_code),
                        "label": line.label,
                        "debit": float(line.debit or 0),
                        "credit": float(line.credit or 0),
                    }
                    for line in row.lines
                ],
            }
            for row in rows
        ]

    # ------------------------------------------------------------------ #
    # Saisie
    # ------------------------------------------------------------------ #
    async def _fill(self, expense: Expense, data: ExpenseWrite) -> None:
        """Contrôle la saisie et la reporte sur la dépense."""
        categories = ExpenseCategoryService(self.session, self.company_id)
        category = await categories.get(data.category_id)
        if category is None:
            raise ValueError("Catégorie de dépense introuvable.")
        if not category.is_active and category.id != expense.category_id:
            raise ValueError(f"La catégorie « {category.name} » est désactivée.")
        if module := reserved_module(category.account_code):
            raise ValueError(
                f"Le compte {category.account_code} est déjà alimenté par : {module}."
            )
        if data.tax_amount:
            if not await self.vat_allowed():
                raise ValueError(
                    "Le régime fiscal de l'entreprise ne permet pas de récupérer la TVA."
                )
            if data.tax_amount >= data.amount:
                raise ValueError("La TVA doit être inférieure au montant total.")

        supplier = None
        if data.supplier_id is not None:
            supplier = (
                await self.session.execute(
                    select(Partner).where(
                        Partner.id == data.supplier_id,
                        Partner.company_id == self.company_id,
                    )
                )
            ).scalar_one_or_none()
            if supplier is None:
                raise ValueError("Fournisseur introuvable.")
        on_credit = data.payment_method == "credit"
        if on_credit and supplier is None:
            raise ValueError("Choisissez le fournisseur d'une dépense à payer plus tard.")

        day = data.expense_date or expense.expense_date or date.today()
        expense.label = data.label
        expense.category = category.name
        expense.category_id = category.id
        expense.charge_account = category.account_code
        expense.amount = round(data.amount, 2)
        expense.tax_amount = round(data.tax_amount, 2)
        expense.expense_date = day
        expense.payment_method = data.payment_method
        expense.on_credit = on_credit
        expense.paid_on = None if on_credit else day
        expense.treasury_account = (
            None
            if on_credit
            else await self._treasury_code(data.payment_method, data.treasury_account_id)
        )
        expense.supplier_id = data.supplier_id
        expense.piece_number = (data.piece_number or "").strip() or None
        expense.notes = (data.notes or "").strip() or None

    async def _needs_approval(self, amount: float, can_approve: bool) -> bool:
        threshold = await self.approval_threshold()
        return threshold is not None and not can_approve and amount > threshold

    async def _commit(self, expense: Expense) -> Expense:
        await self.session.commit()
        await self.session.refresh(expense)
        await self._describe([expense])
        return expense

    async def preview(self, data: ExpenseWrite, can_approve: bool = True) -> dict:
        """Écriture que produirait cette saisie, sans rien enregistrer."""
        expense = Expense(company_id=self.company_id, reference="aperçu")
        await self._fill(expense, data)
        entry = await self.posting.expense_entry(expense)
        names = await self._account_names({line.account_code for line in entry.lines})
        return {
            "journal_code": entry.journal_code,
            "needs_approval": await self._needs_approval(expense.amount, can_approve),
            "lines": [
                {
                    "account_code": line.account_code,
                    "account_name": names.get(line.account_code),
                    "label": line.label,
                    "debit": line.debit,
                    "credit": line.credit,
                }
                for line in entry.lines
            ],
        }

    async def create_expense(
        self, data: ExpenseWrite, *, can_approve: bool = True
    ) -> Expense:
        """Enregistre la dépense, et l'écriture sauf si un accord est attendu."""
        try:
            await AccountService(self.session).ensure_seeded(self.company_id)
            expense = Expense(company_id=self.company_id)
            await self._fill(expense, data)
            expense.reference = await SequenceService(self.session).next_value(
                "expense", "DEP", company_id=self.company_id
            )
            waiting = await self._needs_approval(expense.amount, can_approve)
            expense.status = PENDING if waiting else POSTED
            self.session.add(expense)
            await self.session.flush()
            await self.posting.post_expense(expense)
            await history.record_created(self.session, "expense", expense)
            return await self._commit(expense)
        except Exception:
            await self.session.rollback()
            raise

    async def update_expense(
        self, expense: Expense, data: ExpenseWrite, *, can_approve: bool = True
    ) -> Expense:
        """Corrige la dépense ; son écriture est annulée puis refaite au besoin."""
        try:
            if expense.status == CANCELLED:
                raise ValueError("Une dépense annulée ne se modifie plus.")
            if expense.on_credit and expense.paid_on:
                raise ValueError(
                    "Annulez d'abord le règlement de cette dépense pour la modifier."
                )
            before = await history.snapshot(self.session, expense)
            accounted = self._accounted(expense)
            await self._fill(expense, data)
            if expense.status == PENDING or self._accounted(expense) != accounted:
                waiting = await self._needs_approval(expense.amount, can_approve)
                await self.posting.reverse_source(self.company_id, "expense", expense.id)
                expense.status = PENDING if waiting else POSTED
                await self.posting.post_expense(expense)
            await history.record_update(self.session, "expense", expense, before)
            return await self._commit(expense)
        except Exception:
            await self.session.rollback()
            raise

    @staticmethod
    def _accounted(expense: Expense) -> tuple:
        """Ce qui figure dans l'écriture : un changement impose de la refaire."""
        return (
            expense.label, expense.charge_account, float(expense.amount or 0),
            float(expense.tax_amount or 0), expense.expense_date, expense.on_credit,
            expense.treasury_account, expense.supplier_id if expense.on_credit else None,
        )

    # ------------------------------------------------------------------ #
    # Accord, règlement, annulation
    # ------------------------------------------------------------------ #
    async def approve(self, expense: Expense, user_id: int) -> Expense:
        try:
            if expense.status != PENDING:
                raise ValueError("Cette dépense n'attend pas d'accord.")
            expense.status = POSTED
            expense.approved_by_id = user_id
            expense.approved_at = datetime.utcnow()
            await self.posting.post_expense(expense)
            await history.record(self.session, "expense", expense, "approved")
            return await self._commit(expense)
        except Exception:
            await self.session.rollback()
            raise

    async def settle(self, expense: Expense, data: ExpenseSettle) -> Expense:
        """Règle une dépense due : fournisseur au débit, trésorerie au crédit."""
        try:
            if expense.status != POSTED or not expense.on_credit or expense.paid_on:
                raise ValueError("Cette dépense n'a rien à régler.")
            day = data.paid_on or date.today()
            if expense.expense_date and day < expense.expense_date:
                raise ValueError("Le règlement ne peut pas précéder la dépense.")
            expense.treasury_account = await self._treasury_code(
                data.payment_method, data.treasury_account_id
            )
            expense.payment_method = data.payment_method
            expense.paid_on = day
            await self.posting.post_expense_payment(expense)
            await history.record(
                self.session, "expense", expense, "settled",
                method=data.payment_method, amount=float(expense.amount),
            )
            return await self._commit(expense)
        except Exception:
            await self.session.rollback()
            raise

    async def _unsettle(self, expense: Expense) -> None:
        await self.posting.reverse_source(self.company_id, "expense_payment", expense.id)
        expense.payment_method = "credit"
        expense.paid_on = None
        expense.treasury_account = None

    async def cancel_settlement(self, expense: Expense) -> Expense:
        try:
            if expense.status != POSTED or not expense.on_credit or not expense.paid_on:
                raise ValueError("Cette dépense n'a pas de règlement à annuler.")
            await self._unsettle(expense)
            await history.record(self.session, "expense", expense, "settlement_cancelled")
            return await self._commit(expense)
        except Exception:
            await self.session.rollback()
            raise

    async def cancel(self, expense: Expense, reason: str | None = None) -> Expense:
        """Annule la dépense ; ses écritures restent, compensées en négatif."""
        try:
            if expense.status == CANCELLED:
                raise ValueError("Cette dépense est déjà annulée.")
            if expense.on_credit and expense.paid_on:
                await self._unsettle(expense)
            await self.posting.reverse_source(self.company_id, "expense", expense.id)
            expense.status = CANCELLED
            await history.record(
                self.session, "expense", expense, "cancelled",
                **({"reason": reason.strip()} if reason and reason.strip() else {}),
            )
            return await self._commit(expense)
        except Exception:
            await self.session.rollback()
            raise

    # ------------------------------------------------------------------ #
    # Justificatif
    # ------------------------------------------------------------------ #
    async def _drop_file(self, key: str | None) -> None:
        if not key:
            return
        try:
            await storage.delete(key)
        except Exception:  # noqa: BLE001 — fichier orphelin, sans conséquence
            logger.warning("Justificatif non supprimé du stockage : %s", key)

    async def attach(self, expense: Expense, raw: bytes, filename: str | None) -> Expense:
        if not raw:
            raise ValueError("Le fichier est vide.")
        if len(raw) > ATTACHMENT_MAX_BYTES:
            raise ValueError("Le justificatif ne doit pas dépasser 8 Mo.")
        content_type = attachment_type(raw)
        if content_type is None:
            raise ValueError("Le justificatif doit être un PDF, ou une image JPEG, PNG ou WebP.")
        key = f"expenses/{self.company_id}/{uuid4().hex}"
        await storage.upload(raw, key, ContentType=content_type)
        previous = expense.attachment_key
        expense.attachment_key = key
        name = PurePath((filename or "").replace("\\", "/")).name
        expense.attachment_name = name[-200:] or "justificatif"
        await history.record(
            self.session, "expense", expense, "attachment_added",
            file=expense.attachment_name,
        )
        expense = await self._commit(expense)
        await self._drop_file(previous)
        return expense

    async def read_attachment(self, expense: Expense) -> tuple[bytes, str] | None:
        if not expense.attachment_key:
            return None
        try:
            raw = await storage.download(expense.attachment_key)
        except OSError:
            logger.warning("Justificatif absent du stockage : %s", expense.attachment_key)
            return None
        return raw, attachment_type(raw) or "application/octet-stream"

    async def detach(self, expense: Expense) -> Expense:
        key, name = expense.attachment_key, expense.attachment_name
        if not key:
            raise ValueError("Cette dépense n'a pas de justificatif.")
        expense.attachment_key = expense.attachment_name = None
        await history.record(
            self.session, "expense", expense, "attachment_removed", file=name
        )
        expense = await self._commit(expense)
        await self._drop_file(key)
        return expense
