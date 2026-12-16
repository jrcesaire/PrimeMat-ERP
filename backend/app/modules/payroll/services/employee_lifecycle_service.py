"""Cycle de vie d'un salarié — archivage et suppression à trois validations.

Séquence obligatoire d'une suppression :

1. un utilisateur habilité crée une demande ;
2. un **Admin** valide ;
3. un **Manager** valide ;
4. un **SuperAdmin** valide : la fiche passe alors en statut ``deleted``.

La fiche n'est jamais supprimée physiquement : les bulletins et contrats
restent disponibles pour les contrôles CNPS/ITS et l'audit social. Les trois
validations doivent être portées par des comptes distincts.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.role import Role
from app.core.models.user import User, UserRole
from app.modules.payroll.models.employee import Employee
from app.modules.payroll.models.employee_deletion import EmployeeDeletionRequest
from app.shared.enums import EmployeeStatus

_LEVELS = ("admin", "manager", "superadmin")
_ADMIN_CODES = {"admin", "group_admin", "administrateur"}
_MANAGER_CODES = {"manager"}
_SUPERADMIN_CODES = {"platform_admin", "superadmin", "super_admin"}


async def _role_codes(session: AsyncSession, user: User) -> set[str]:
    result = await session.execute(
        select(Role.code)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user.id)
    )
    return set(result.scalars().all())


async def _level_of(session: AsyncSession, user: User, level: str) -> bool:
    """Vérifie qu'un utilisateur porte bien le rôle du niveau demandé."""
    if level == "superadmin" and user.is_superuser:
        return True
    codes = await _role_codes(session, user)
    if level == "superadmin":
        return bool(codes & _SUPERADMIN_CODES)
    if level == "manager":
        return bool(codes & _MANAGER_CODES)
    if level == "admin":
        return bool(codes & _ADMIN_CODES)
    return False


def _user_name(user: User) -> str:
    return getattr(user, "full_name", None) or getattr(user, "email", "Utilisateur")


class EmployeeLifecycleService:
    """Archivage, demande de suppression et validations successives."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def _employee(self, employee_id: int, user: User) -> Employee:
        employee = await self.session.get(Employee, employee_id)
        if employee is None:
            raise ValueError(f"Employé {employee_id} introuvable")
        if not user.is_superuser and employee.company_id != user.company_id:
            raise ValueError("Employé hors de votre entreprise")
        return employee

    async def archive(self, employee_id: int, user: User) -> Employee:
        employee = await self._employee(employee_id, user)
        if employee.status == EmployeeStatus.DELETED.value:
            raise ValueError("Un salarié supprimé ne peut pas être archivé.")
        if employee.status == EmployeeStatus.ARCHIVED.value:
            raise ValueError("Ce salarié est déjà archivé.")
        pending = await self._pending_request(employee.id)
        if pending is not None:
            raise ValueError(
                "Une demande de suppression est en cours : suspendez-la avant "
                "d'archiver la fiche."
            )
        employee.status = EmployeeStatus.ARCHIVED.value
        await self.session.commit()
        await self.session.refresh(employee)
        await self._audit("employee.archive", employee, user)
        return employee

    async def restore(self, employee_id: int, user: User) -> Employee:
        employee = await self._employee(employee_id, user)
        if employee.status != EmployeeStatus.ARCHIVED.value:
            raise ValueError("Seul un salarié archivé peut être rétabli.")
        employee.status = EmployeeStatus.ACTIVE.value
        await self.session.commit()
        await self.session.refresh(employee)
        await self._audit("employee.restore", employee, user)
        return employee

    async def request_deletion(
        self, employee_id: int, user: User, reason: str | None = None
    ) -> EmployeeDeletionRequest:
        employee = await self._employee(employee_id, user)
        if employee.status == EmployeeStatus.DELETED.value:
            raise ValueError("Ce salarié est déjà supprimé.")
        if await self._pending_request(employee.id) is not None:
            raise ValueError("Une demande de suppression est déjà en cours.")
        request = EmployeeDeletionRequest(
            employee_id=employee.id,
            employee_reference=employee.reference,
            employee_name=employee.full_name,
            reason=(reason or "").strip() or None,
            status="pending",
            requested_by=user.id,
            requested_by_name=_user_name(user),
            requested_at=datetime.utcnow(),
            company_id=employee.company_id,
        )
        self.session.add(request)
        await self.session.commit()
        await self.session.refresh(request)
        await self._audit("employee.deletion_request", employee, user, request.id)
        return request

    async def list_requests(
        self,
        user: User,
        employee_id: int | None = None,
        status_filter: str | None = None,
    ) -> list[EmployeeDeletionRequest]:
        stmt = select(EmployeeDeletionRequest).where(
            EmployeeDeletionRequest.company_id == user.company_id
        )
        if employee_id is not None:
            stmt = stmt.where(EmployeeDeletionRequest.employee_id == employee_id)
        if status_filter:
            stmt = stmt.where(EmployeeDeletionRequest.status == status_filter)
        result = await self.session.execute(
            stmt.order_by(EmployeeDeletionRequest.id.desc())
        )
        return list(result.scalars().all())

    async def get_request(
        self, request_id: int, user: User
    ) -> EmployeeDeletionRequest:
        request = await self.session.get(EmployeeDeletionRequest, request_id)
        if request is None:
            raise ValueError(f"Demande de suppression {request_id} introuvable")
        if not user.is_superuser and request.company_id != user.company_id:
            raise ValueError("Demande hors de votre entreprise")
        return request
    async def approve(self, request_id: int, user: User) -> EmployeeDeletionRequest:
        request = await self.get_request(request_id, user)
        if request.status != "pending":
            raise ValueError("Cette demande n'est plus en attente de validation.")
        level = request.next_step
        if level is None:
            raise ValueError("Toutes les validations sont déjà acquises.")
        if not await _level_of(self.session, user, level):
            label = {"admin": "Admin", "manager": "Manager", "superadmin": "SuperAdmin"}[
                level
            ]
            raise ValueError(
                f"Validation {label} requise à cette étape — votre compte ne "
                f"porte pas ce rôle."
            )
        actor_ids = {
            request.requested_by,
            request.admin_approved_by,
            request.manager_approved_by,
            request.superadmin_approved_by,
        }
        if user.id in actor_ids:
            raise ValueError(
                "Les trois validations doivent être portées par des comptes "
                "distincts (demandeur et validateurs)."
            )

        now = datetime.utcnow()
        if level == "admin":
            request.admin_approved_by = user.id
            request.admin_approved_by_name = _user_name(user)
            request.admin_approved_at = now
        elif level == "manager":
            request.manager_approved_by = user.id
            request.manager_approved_by_name = _user_name(user)
            request.manager_approved_at = now
        else:
            request.superadmin_approved_by = user.id
            request.superadmin_approved_by_name = _user_name(user)
            request.superadmin_approved_at = now
            request.status = "approved"
            employee = await self.session.get(Employee, request.employee_id)
            if employee is not None:
                employee.status = EmployeeStatus.DELETED.value

        await self.session.commit()
        await self.session.refresh(request)
        employee = (
            await self.session.get(Employee, request.employee_id)
            if request.employee_id
            else None
        )
        await self._audit(
            f"employee.deletion_approve_{level}",
            employee,
            user,
            request.id,
        )
        return request

    async def reject(
        self, request_id: int, user: User, reason: str | None = None
    ) -> EmployeeDeletionRequest:
        request = await self.get_request(request_id, user)
        if request.status != "pending":
            raise ValueError("Cette demande n'est plus en attente de validation.")
        level = request.next_step
        if level is None or not await _level_of(self.session, user, level):
            raise ValueError("Votre rôle ne permet pas de refuser à cette étape.")
        request.status = "rejected"
        request.rejected_by = user.id
        request.rejected_by_name = _user_name(user)
        request.rejected_at = datetime.utcnow()
        request.rejection_reason = (reason or "").strip() or None
        await self.session.commit()
        await self.session.refresh(request)
        employee = (
            await self.session.get(Employee, request.employee_id)
            if request.employee_id
            else None
        )
        await self._audit("employee.deletion_reject", employee, user, request.id)
        return request

    async def cancel(
        self, request_id: int, user: User
    ) -> EmployeeDeletionRequest:
        request = await self.get_request(request_id, user)
        if request.status != "pending":
            raise ValueError("Cette demande n'est plus en attente.")
        if request.requested_by != user.id and not await _level_of(
            self.session, user, "admin"
        ):
            raise ValueError("Seul le demandeur ou un Admin peut annuler la demande.")
        request.status = "cancelled"
        await self.session.commit()
        await self.session.refresh(request)
        employee = (
            await self.session.get(Employee, request.employee_id)
            if request.employee_id
            else None
        )
        await self._audit("employee.deletion_cancel", employee, user, request.id)
        return request

    async def _pending_request(
        self, employee_id: int
    ) -> EmployeeDeletionRequest | None:
        return (
            await self.session.execute(
                select(EmployeeDeletionRequest)
                .where(
                    EmployeeDeletionRequest.employee_id == employee_id,
                    EmployeeDeletionRequest.status == "pending",
                )
                .order_by(EmployeeDeletionRequest.id.desc())
            )
        ).scalars().first()

    async def _audit(
        self,
        action: str,
        employee: Employee | None,
        user: User,
        request_id: int | None = None,
    ) -> None:
        if employee is None:
            return
        from app.core.services.audit_service import AuditService

        await AuditService(self.session).log(
            action,
            "employee",
            employee.id,
            company_id=employee.company_id,
            user_id=user.id,
            new_values={"request_id": request_id} if request_id else None,
        )
        await self.session.commit()


__all__ = ["EmployeeLifecycleService"]

