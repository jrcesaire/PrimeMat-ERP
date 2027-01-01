"""API Finance — dépenses et catégories de dépenses."""
from __future__ import annotations

from typing import Awaitable, TypeVar
from urllib.parse import quote

from fastapi import APIRouter, Body, Depends, HTTPException, Response, UploadFile, status

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_company_id
from app.core.dependencies.permissions import get_user_permissions, require_permission
from app.core.models.user import User
from app.modules.finance.models.expense import Expense
from app.modules.finance.schemas import (
    ApprovalSettings,
    ChargeAccountRead,
    ExpenseCategoryRead,
    ExpenseCategoryWrite,
    ExpenseEntryRead,
    ExpenseOptions,
    ExpensePreview,
    ExpenseRead,
    ExpenseSettle,
    ExpenseWrite,
)
from app.modules.finance.services.expense_category_service import (
    ExpenseCategoryService,
)
from app.modules.finance.services.expense_service import (
    ATTACHMENT_MAX_BYTES,
    ExpenseService,
)
from app.shared.document_history_routes import add_history_routes
from app.shared.pagination import Limit, Skip, set_total_count

router = APIRouter()
T = TypeVar("T")


async def _checked(action: Awaitable[T]) -> T:
    """Un refus métier devient une erreur 400 lisible."""
    try:
        return await action
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


async def _can_approve(user: User, session: SessionDep) -> bool:
    permissions = await get_user_permissions(user, session)
    return "*" in permissions or "expense:approve" in permissions


async def _load(service: ExpenseService, expense_id: int, *, lock: bool = True) -> Expense:
    expense = await service.get_expense(expense_id, lock=lock)
    if expense is None:
        raise HTTPException(status_code=404, detail="Dépense introuvable")
    return expense


# ---------------------------------------------------------------------- #
# Catégories
# ---------------------------------------------------------------------- #
@router.get("/expense-categories", response_model=list[ExpenseCategoryRead])
async def list_categories(
    session: SessionDep,
    _: User = Depends(require_permission("expense", "view")),
    company_id: int = Depends(get_current_company_id),
):
    return await ExpenseCategoryService(session, company_id).list_with_usage()


@router.get("/expense-categories/accounts", response_model=list[ChargeAccountRead])
async def list_charge_accounts(
    session: SessionDep,
    _: User = Depends(require_permission("account", "view")),
    company_id: int = Depends(get_current_company_id),
):
    """Comptes de charge qu'une catégorie peut utiliser."""
    accounts = await ExpenseCategoryService(session, company_id).charge_accounts()
    return [{"code": row.code, "name": row.name} for row in accounts]


@router.post(
    "/expense-categories",
    response_model=ExpenseCategoryRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_category(
    body: ExpenseCategoryWrite,
    session: SessionDep,
    _: User = Depends(require_permission("account", "edit")),
    company_id: int = Depends(get_current_company_id),
):
    return await _checked(ExpenseCategoryService(session, company_id).create(body))


@router.put("/expense-categories/{category_id}", response_model=ExpenseCategoryRead)
async def update_category(
    category_id: int,
    body: ExpenseCategoryWrite,
    session: SessionDep,
    _: User = Depends(require_permission("account", "edit")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseCategoryService(session, company_id)
    category = await service.get(category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Catégorie introuvable")
    return await _checked(service.update(category, body))


@router.delete("/expense-categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("account", "edit")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseCategoryService(session, company_id)
    category = await service.get(category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Catégorie introuvable")
    await _checked(service.delete(category))


# ---------------------------------------------------------------------- #
# Dépenses
# ---------------------------------------------------------------------- #
@router.get("/expenses", response_model=list[ExpenseRead])
async def list_expenses(
    session: SessionDep,
    response: Response,
    skip: Skip = 0,
    limit: Limit = 100,
    _: User = Depends(require_permission("expense", "view")),
    company_id: int = Depends(get_current_company_id),
):
    """Dépenses, plus récentes d'abord (total dans ``X-Total-Count``)."""
    service = ExpenseService(session, company_id)
    set_total_count(response, await service.count_expenses())
    return await service.list_expenses(skip=skip, limit=limit)


@router.get("/expenses/options", response_model=ExpenseOptions)
async def expense_options(
    session: SessionDep,
    user: User = Depends(require_permission("expense", "view")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session, company_id)
    return {
        "vat_allowed": await service.vat_allowed(),
        "treasury_accounts": await service.treasury_choices(),
        "default_accounts": await service.default_accounts(),
        "approval_threshold": await service.approval_threshold(),
        "can_approve": await _can_approve(user, session),
    }


@router.put("/expenses/options", status_code=status.HTTP_204_NO_CONTENT)
async def update_expense_options(
    body: ApprovalSettings,
    session: SessionDep,
    _: User = Depends(require_permission("account", "edit")),
    company_id: int = Depends(get_current_company_id),
):
    """Règle l'accord d'un responsable (désactivé à 0)."""
    await ExpenseService(session, company_id).set_approval_threshold(body.approval_threshold)


@router.post("/expenses/preview", response_model=ExpensePreview)
async def preview_expense(
    body: ExpenseWrite,
    session: SessionDep,
    user: User = Depends(require_permission("expense", "create")),
    company_id: int = Depends(get_current_company_id),
):
    """Écriture comptable que produirait la saisie, sans rien enregistrer."""
    can_approve = await _can_approve(user, session)
    return await _checked(ExpenseService(session, company_id).preview(body, can_approve))


@router.post("/expenses", response_model=ExpenseRead, status_code=status.HTTP_201_CREATED)
async def create_expense(
    body: ExpenseWrite,
    session: SessionDep,
    user: User = Depends(require_permission("expense", "create")),
    company_id: int = Depends(get_current_company_id),
):
    can_approve = await _can_approve(user, session)
    return await _checked(
        ExpenseService(session, company_id).create_expense(body, can_approve=can_approve)
    )


@router.get("/expenses/{expense_id}", response_model=ExpenseRead)
async def get_expense(
    expense_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("expense", "view")),
    company_id: int = Depends(get_current_company_id),
):
    return await _load(ExpenseService(session, company_id), expense_id, lock=False)


@router.put("/expenses/{expense_id}", response_model=ExpenseRead)
async def update_expense(
    expense_id: int,
    body: ExpenseWrite,
    session: SessionDep,
    user: User = Depends(require_permission("expense", "edit")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session, company_id)
    can_approve = await _can_approve(user, session)
    expense = await _load(service, expense_id)
    return await _checked(service.update_expense(expense, body, can_approve=can_approve))


@router.get("/expenses/{expense_id}/entries", response_model=list[ExpenseEntryRead])
async def expense_entries(
    expense_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("expense", "view")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session, company_id)
    return await service.entries(await _load(service, expense_id, lock=False))


@router.post("/expenses/{expense_id}/approve", response_model=ExpenseRead)
async def approve_expense(
    expense_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("expense", "approve")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session, company_id)
    return await _checked(service.approve(await _load(service, expense_id), user.id))


@router.post("/expenses/{expense_id}/settle", response_model=ExpenseRead)
async def settle_expense(
    expense_id: int,
    body: ExpenseSettle,
    session: SessionDep,
    _: User = Depends(require_permission("expense", "edit")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session, company_id)
    return await _checked(service.settle(await _load(service, expense_id), body))


@router.delete("/expenses/{expense_id}/settle", response_model=ExpenseRead)
async def cancel_settlement(
    expense_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("expense", "edit")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session, company_id)
    return await _checked(service.cancel_settlement(await _load(service, expense_id)))


@router.post("/expenses/{expense_id}/cancel", response_model=ExpenseRead)
async def cancel_expense(
    expense_id: int,
    session: SessionDep,
    reason: str | None = Body(default=None, embed=True, max_length=300),
    _: User = Depends(require_permission("expense", "edit")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session, company_id)
    return await _checked(service.cancel(await _load(service, expense_id), reason))


@router.post("/expenses/{expense_id}/attachment", response_model=ExpenseRead)
async def add_attachment(
    expense_id: int,
    file: UploadFile,
    session: SessionDep,
    # Joindre le reçu fait partie de la saisie.
    _: User = Depends(require_permission("expense", "create")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session, company_id)
    expense = await _load(service, expense_id)
    # Un octet de plus que la limite suffit pour refuser sans tout lire.
    raw = await file.read(ATTACHMENT_MAX_BYTES + 1)
    return await _checked(service.attach(expense, raw, file.filename))


@router.get("/expenses/{expense_id}/attachment")
async def read_attachment(
    expense_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("expense", "view")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session, company_id)
    expense = await _load(service, expense_id, lock=False)
    found = await service.read_attachment(expense)
    if found is None:
        raise HTTPException(status_code=404, detail="Justificatif introuvable")
    raw, media_type = found
    return Response(
        content=raw,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f"inline; filename*=UTF-8''{quote(expense.attachment_name or 'justificatif')}"
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.delete("/expenses/{expense_id}/attachment", response_model=ExpenseRead)
async def remove_attachment(
    expense_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("expense", "edit")),
    company_id: int = Depends(get_current_company_id),
):
    service = ExpenseService(session, company_id)
    return await _checked(service.detach(await _load(service, expense_id)))


add_history_routes(router, "/expenses", "expense", Expense, "Dépense introuvable")
