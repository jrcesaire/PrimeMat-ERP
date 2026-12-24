"""Cycle de vie RH — archivage et suppression à trois validations."""

from __future__ import annotations

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.core.models.role import Role
from app.core.models.user import User, UserRole
from app.modules.payroll.models.employee import Employee
from app.modules.payroll.models.employee_deletion import EmployeeDeletionRequest
from app.modules.payroll.services.employee_lifecycle_service import (
    EmployeeLifecycleService,
)

import app.main  # noqa: E402, F401


def test_suppression_trois_validations_et_archivage() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync, tables=list(Base.metadata.sorted_tables)
                )
            )

        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company = Company(name="GEA", code="GEA")
            session.add(company)
            await session.flush()

            admin_role = Role(
                company_id=company.id, code="admin", name="Admin", is_system=True
            )
            manager_role = Role(
                company_id=company.id, code="manager", name="Manager", is_system=True
            )
            session.add_all([admin_role, manager_role])
            await session.flush()

            def user(email: str, *, superuser: bool = False) -> User:
                return User(
                    company_id=company.id,
                    email=email,
                    first_name=email.split("@")[0],
                    last_name="Test",
                    password_hash="x",
                    is_superuser=superuser,
                )

            requester = user("rh@example.com")
            admin_user = user("admin@example.com")
            manager_user = user("manager@example.com")
            super_user = user("super@example.com", superuser=True)
            session.add_all([requester, admin_user, manager_user, super_user])
            await session.flush()
            session.add_all(
                [
                    UserRole(user_id=admin_user.id, role_id=admin_role.id),
                    UserRole(user_id=admin_user.id, role_id=manager_role.id),
                    UserRole(user_id=manager_user.id, role_id=manager_role.id),
                ]
            )
            employee = Employee(
                company_id=company.id,
                reference="MAT-RH-1",
                first_name="Koffi",
                last_name="Kouassi",
                status="active",
            )
            archived = Employee(
                company_id=company.id,
                reference="MAT-RH-2",
                first_name="Awa",
                last_name="Traoré",
                status="active",
            )
            session.add_all([employee, archived])
            await session.commit()

            service = EmployeeLifecycleService(session)
            archived_result = await service.archive(archived.id, admin_user)
            assert archived_result.status == "archived"
            restored = await service.restore(archived.id, admin_user)
            assert restored.status == "active"

            request = await service.request_deletion(
                employee.id, requester, "Fin de collaboration"
            )
            assert request.status == "pending"
            assert request.next_step == "admin"
            await session.refresh(employee, attribute_names=["deletion_requests"])
            from app.modules.payroll.schemas import EmployeeRead

            read = EmployeeRead.model_validate(employee)
            assert read.deletion_request is not None
            assert read.deletion_request.next_step == "admin"

            try:
                await service.approve(request.id, manager_user)
            except ValueError as exc:
                assert "Admin" in str(exc)
            else:  # pragma: no cover
                raise AssertionError("le Manager ne peut pas valider avant l'Admin")

            await service.approve(request.id, admin_user)
            request = await service.get_request(request.id, requester)
            assert request.next_step == "manager"

            try:
                await service.approve(request.id, admin_user)
            except ValueError as exc:
                assert "distincts" in str(exc)
            else:  # pragma: no cover
                raise AssertionError("un même compte ne peut pas cumuler deux validations")

            await service.approve(request.id, manager_user)
            request = await service.get_request(request.id, requester)
            assert request.next_step == "superadmin"

            final = await service.approve(request.id, super_user)
            assert final.status == "approved"
            assert final.approvals_count == 3
            await session.refresh(employee)
            assert employee.status == "deleted"

            stored = await session.get(EmployeeDeletionRequest, request.id)
            assert stored is not None
            assert stored.superadmin_approved_by == super_user.id
    finally:
        await engine.dispose()
