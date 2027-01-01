"""Une dépense s'enregistre aussi sans entreprise dans le contexte (superadministrateur)."""
from __future__ import annotations

from app.core.tenant import get_current_company, set_current_company
from app.modules.finance.schemas import ExpenseWrite
from app.modules.finance.services.expense_category_service import (
    ExpenseCategoryService,
)
from app.modules.finance.services.expense_service import ExpenseService
from tests.test_lots_1_2 import _ctx, _run


def test_depense_du_superadministrateur() -> None:
    async def scenario():
        async with _ctx() as c:
            previous = get_current_company()
            set_current_company(None)
            try:
                category = (
                    await ExpenseCategoryService(c.s, c.company_id).categories()
                )[0]
                expense = await ExpenseService(c.s, c.company_id).create_expense(
                    ExpenseWrite(label="Carburant", amount=1500, category_id=category.id))
                assert expense.company_id == c.company_id and expense.reference
            finally:
                set_current_company(previous)
    _run(scenario())
