"""API Employés du module Paie."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.api.deps import SessionDep
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.modules.payroll.schemas import (
    EmployeeCreate,
    EmployeeDeletionDecision,
    EmployeeDeletionRequestCreate,
    EmployeeDeletionRequestRead,
    EmployeeRead,
    EmployeeUpdate,
)
from app.modules.payroll.services.employee_lifecycle_service import (
    EmployeeLifecycleService,
)
from app.modules.payroll.services.employee_service import EmployeeService
from app.shared.pagination import Limit, set_total_count, Skip

router = APIRouter()


@router.get("/employees", response_model=list[EmployeeRead])
async def list_employees(
    session: SessionDep,
    response: Response,
    skip: Skip = 0,
    limit: Limit = 100,
    search: str | None = None,
    sort: Literal["last_name", "reference", "job_title", "status"] | None = None,
    order: Literal["asc", "desc"] = "asc",
    _: User = Depends(require_permission("employee", "view")),
):
    """Registre du personnel (total dans ``X-Total-Count``), triable."""
    service = EmployeeService(session)
    employees = await service.list(
        skip=skip, limit=limit, search=search, sort=sort, order=order
    )
    set_total_count(response, await service.count(search=search))
    return employees


@router.get(
    "/employees/deletion-requests",
    response_model=list[EmployeeDeletionRequestRead],
)
async def list_deletion_requests(
    session: SessionDep,
    status_filter: str | None = Query(default=None, alias="status"),
    employee_id: int | None = None,
    user: User = Depends(require_permission("employee", "view")),
):
    """Demandes de suppression (boîte de validation Admin/Manager/SuperAdmin)."""
    return await EmployeeLifecycleService(session).list_requests(
        user, employee_id=employee_id, status_filter=status_filter
    )


@router.post(
    "/employees",
    response_model=EmployeeRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_employee(
    body: EmployeeCreate,
    session: SessionDep,
    user: User = Depends(require_permission("employee", "create")),
):
    try:
        return await EmployeeService(session).create(body, user.company_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/employees/{employee_id}", response_model=EmployeeRead)
async def get_employee(
    employee_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("employee", "view")),
):
    employee = await EmployeeService(session).get(employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="Employé introuvable")
    return employee


@router.put("/employees/{employee_id}", response_model=EmployeeRead)
async def update_employee(
    employee_id: int,
    body: EmployeeUpdate,
    session: SessionDep,
    _: User = Depends(require_permission("employee", "edit")),
):
    try:
        return await EmployeeService(session).update(employee_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/employees/{employee_id}/archive", response_model=EmployeeRead)
async def archive_employee(
    employee_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("employee", "archive")),
):
    try:
        return await EmployeeLifecycleService(session).archive(employee_id, user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("/employees/{employee_id}/restore", response_model=EmployeeRead)
async def restore_employee(
    employee_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("employee", "archive")),
):
    try:
        return await EmployeeLifecycleService(session).restore(employee_id, user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get(
    "/employees/{employee_id}/deletion-requests",
    response_model=list[EmployeeDeletionRequestRead],
)
async def list_employee_deletion_requests(
    employee_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("employee", "view")),
):
    user = _
    return await EmployeeLifecycleService(session).list_requests(
        user, employee_id=employee_id
    )


@router.post(
    "/employees/{employee_id}/deletion-requests",
    response_model=EmployeeDeletionRequestRead,
    status_code=status.HTTP_201_CREATED,
)
async def request_employee_deletion(
    employee_id: int,
    body: EmployeeDeletionRequestCreate,
    session: SessionDep,
    user: User = Depends(require_permission("employee", "delete")),
):
    try:
        return await EmployeeLifecycleService(session).request_deletion(
            employee_id, user, body.reason
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/employees/deletion-requests/{request_id}/approve",
    response_model=EmployeeDeletionRequestRead,
)
async def approve_employee_deletion(
    request_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("employee", "approve_delete")),
):
    try:
        return await EmployeeLifecycleService(session).approve(request_id, user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/employees/deletion-requests/{request_id}/reject",
    response_model=EmployeeDeletionRequestRead,
)
async def reject_employee_deletion(
    request_id: int,
    body: EmployeeDeletionDecision,
    session: SessionDep,
    user: User = Depends(require_permission("employee", "approve_delete")),
):
    try:
        return await EmployeeLifecycleService(session).reject(
            request_id, user, body.reason
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post(
    "/employees/deletion-requests/{request_id}/cancel",
    response_model=EmployeeDeletionRequestRead,
)
async def cancel_employee_deletion(
    request_id: int,
    session: SessionDep,
    user: User = Depends(require_permission("employee", "delete")),
):
    try:
        return await EmployeeLifecycleService(session).cancel(request_id, user)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.delete("/employees/{employee_id}", status_code=status.HTTP_400_BAD_REQUEST)
async def delete_employee(
    employee_id: int,
    session: SessionDep,
    _: User = Depends(require_permission("employee", "delete")),
):
    """La suppression directe est remplacée par la demande à trois validations."""
    try:
        await EmployeeService(session).delete(employee_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
