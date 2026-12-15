"""Suivi des déclarations de paie (statut de dépôt et de paiement)."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, MappedColumn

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
    filed_at: Mapped[datetime | None] = MappedColumn(DateTime)
    paid_at: Mapped[datetime | None] = MappedColumn(DateTime)
    notes: Mapped[str | None] = MappedColumn(String(500))

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "declaration_type",
            "period_id",
            name="uq_payroll_declaration_company_type_period",
        ),
    )
