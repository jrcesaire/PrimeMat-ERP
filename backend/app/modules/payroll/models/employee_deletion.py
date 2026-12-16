"""Demandes de suppression d'un salarié — validation à trois niveaux.

La suppression d'une fiche de paie ne peut jamais être immédiate : elle est
préparée par une demande, puis validée successivement par un **Admin**, un
**Manager** et un **SuperAdmin**. La fiche est conservée en statut ``deleted``
(archivage légal) ; l'historique de paie n'est pas effacé.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import Base, TenantMixin


class EmployeeDeletionRequest(Base, TenantMixin):
    """Demande de suppression et traces des trois validations."""

    employee_id: Mapped[int | None] = MappedColumn(
        ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True
    )
    employee_reference: Mapped[str] = MappedColumn(String(30), nullable=False)
    employee_name: Mapped[str] = MappedColumn(String(200), nullable=False)
    reason: Mapped[str | None] = MappedColumn(String(1000))

    #: ``pending`` | ``approved`` | ``rejected`` | ``cancelled``
    status: Mapped[str] = MappedColumn(
        String(20), default="pending", nullable=False, index=True
    )

    requested_by: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    requested_by_name: Mapped[str | None] = MappedColumn(String(200))
    requested_at: Mapped[datetime] = MappedColumn(
        DateTime, default=datetime.utcnow, nullable=False
    )

    admin_approved_by: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    admin_approved_by_name: Mapped[str | None] = MappedColumn(String(200))
    admin_approved_at: Mapped[datetime | None] = MappedColumn(DateTime)

    manager_approved_by: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    manager_approved_by_name: Mapped[str | None] = MappedColumn(String(200))
    manager_approved_at: Mapped[datetime | None] = MappedColumn(DateTime)

    superadmin_approved_by: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    superadmin_approved_by_name: Mapped[str | None] = MappedColumn(String(200))
    superadmin_approved_at: Mapped[datetime | None] = MappedColumn(DateTime)

    rejected_by: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    rejected_by_name: Mapped[str | None] = MappedColumn(String(200))
    rejected_at: Mapped[datetime | None] = MappedColumn(DateTime)
    rejection_reason: Mapped[str | None] = MappedColumn(String(1000))

    employee: Mapped["Employee | None"] = relationship(
        "Employee", back_populates="deletion_requests"
    )

    @property
    def next_step(self) -> str | None:
        """Prochaine validation attendue, dans l'ordre imposé."""
        if self.status != "pending":
            return None
        if self.admin_approved_at is None:
            return "admin"
        if self.manager_approved_at is None:
            return "manager"
        if self.superadmin_approved_at is None:
            return "superadmin"
        return None

    @property
    def approvals_count(self) -> int:
        return sum(
            1
            for value in (
                self.admin_approved_at,
                self.manager_approved_at,
                self.superadmin_approved_at,
            )
            if value is not None
        )

    def __repr__(self) -> str:
        return f"<EmployeeDeletionRequest {self.employee_reference} {self.status}>"


__all__ = ["EmployeeDeletionRequest"]
