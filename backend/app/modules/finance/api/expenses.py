"""API Finance — dépenses."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user, get_current_company_id
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.modules.finance.schemas import ExpenseCreate, ExpenseRead
from app.modules.finance.services.expense_service import ExpenseService
from app.shared.pagination import Limit, Skip, set_total_count

router = APIRouter()


@router.get("/expenses", response_model=list[ExpenseRead])
async def list_expenses(
    session: SessionDep,
    response: Response,
    skip: Skip = 0,
    limit: Limit = 100,
    _: User = Depends(require_permission("expense", "view")),
):
    """Dépenses, plus récentes d'abord (total dans ``X-Total-Count``)."""
    service = ExpenseService(session)
    set_total_count(response, await service.count_expenses())
    return await service.list_expenses(skip=skip, limit=limit)


@router.get("/expenses/{expense_id}", response_model=ExpenseRead)
async def get_expense(
    expense_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("expense", "view")),
):
    expense = await ExpenseService(session).get_expense(expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail="Dépense introuvable")
    return expense


@router.post("/expenses", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED)
async def create_expense(
    body: ExpenseCreate,
    session: SessionDep,
    _: User = Depends(require_permission("expense", "create")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session)
    try:
        return await service.create_expense(body, company_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))