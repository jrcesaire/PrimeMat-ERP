"""Suivi des déclarations de paie (statut, snapshot et lignes figées)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import Base, TenantMixin


class PayrollDeclaration(Base, TenantMixin):
    """État d'une déclaration mensuelle pour une période de paie."""

    declaration_type: Mapped[str] = MappedColumn(String(20), nullable=False)
    period_id: Mapped[int] = MappedColumn(
        ForeignKey("payroll_periods.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = MappedColumn(String(20), default="draft", index=True)
    reference: Mapped[str | None] = MappedColumn(String(60))
    amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    employee_count: Mapped[int] = MappedColumn(Integer, default=0)
    generated_at: Mapped[datetime | None] = MappedColumn(DateTime)
    filed_at: Mapped[datetime | None] = MappedColumn(DateTime)
    paid_at: Mapped[datetime | None] = MappedColumn(DateTime)
    notes: Mapped[str | None] = MappedColumn(String(500))
    snapshot: Mapped[dict | None] = MappedColumn(JSON)

    lines: Mapped[list["PayrollDeclarationLine"]] = relationship(
        "PayrollDeclarationLine",
        back_populates="declaration",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="PayrollDeclarationLine.sort_order",
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "declaration_type",
            "period_id",
            name="uq_payroll_declaration_company_type_period",
        ),
    )


class PayrollDeclarationLine(Base, TenantMixin):
    """Ligne figée d'une déclaration, conservée après génération.

    ``payload`` conserve la ligne d'origine (structure variable selon la
    déclaration) ; les colonnes numériques servent aux contrôles et aux états.
    """

    declaration_id: Mapped[int] = MappedColumn(
        ForeignKey("payroll_declarations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    employee_id: Mapped[int | None] = MappedColumn(
        ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True
    )
    line_type: Mapped[str] = MappedColumn(String(30), nullable=False, default="employee")
    code: Mapped[str | None] = MappedColumn(String(50))
    label: Mapped[str | None] = MappedColumn(String(200))
    category: Mapped[str | None] = MappedColumn(String(30))
    base: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    employee_amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    employer_amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    quantity: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    sort_order: Mapped[int] = MappedColumn(Integer, default=0)
    payload: Mapped[dict | None] = MappedColumn(JSON)

    declaration: Mapped["PayrollDeclaration"] = relationship(
        "PayrollDeclaration", back_populates="lines"
    )

    __table_args__ = (
        UniqueConstraint(
            "declaration_id",
            "sort_order",
            name="uq_payroll_declaration_line_order",
        ),
    )
