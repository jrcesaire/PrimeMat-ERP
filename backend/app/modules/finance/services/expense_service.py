"""Service Finance (mini) — dépenses."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.services.sequence_service import SequenceService
from app.modules.finance.models.expense import Expense
from app.modules.finance.schemas import ExpenseCreate
from app.shared.query import count_query


class ExpenseService:
    """Service des dépenses."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.sequences = SequenceService(session)

    async def create_expense(
        self, data: ExpenseCreate, company_id: int | None = None
    ) -> Expense:
        """Crée et comptabilise une dépense.

        ``company_id`` vient de l'utilisateur connecté : le contexte seul ne
        suffit pas, il est vide pour un superadministrateur.
        """
        from app.core.tenant import get_current_company

        company_id = company_id or get_current_company()
        if company_id is None:
            raise ValueError("Entreprise courante introuvable")
        if data.supplier_id:
            from app.modules.crm.models.partner import Partner

            supplier = await self.session.get(Partner, data.supplier_id)
            company_id = supplier.company_id if supplier else company_id

        reference = await self.sequences.next_value("expense", "DEP", company_id=company_id)

        amount = float(data.amount)
        if amount <= 0:
            raise ValueError("Le montant de la dépense doit être strictement positif.")

        expense = Expense(
            reference=reference,
            label=data.label,
            category=data.category,
            amount=amount,
            expense_date=data.expense_date or date.today(),
            payment_method=data.payment_method,
            supplier_id=data.supplier_id,
            notes=data.notes,
            company_id=company_id,
        )
        self.session.add(expense)
        await self.session.flush()

        # Comptabilisation dans la même transaction : un échec ne doit pas
        # laisser une dépense visible sans écriture (C-05).
        try:
            from app.modules.accounting.services.posting_service import PostingService

            await PostingService(self.session).post_expense(expense)
        except Exception:
            await self.session.rollback()
            raise

        await self.session.commit()
        await self.session.refresh(expense)
        return expense

    async def list_expenses(self, skip: int = 0, limit: int = 100) -> list[Expense]:
        result = await self.session.execute(
            select(Expense).order_by(Expense.id.desc()).offset(skip).limit(limit)
        )
        return list(result.scalars().all())

    async def get_expense(self, expense_id: int) -> Expense | None:
        """Dépense visible depuis l'établissement actif, ou ``None``."""
        return (
            await self.session.execute(
                select(Expense).where(Expense.id == expense_id)
            )
        ).scalar_one_or_none()

    async def count_expenses(self) -> int:
        """Nombre total de dépenses visibles."""
        return int(await self.session.scalar(count_query(select(Expense.id))) or 0)