"""
Modèles des dépenses.

Chaque dépense porte **le compte de charge retenu le jour de la saisie** : le
changement d'une catégorie ne réécrit jamais le passé.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, MappedColumn

from app.core.database import AgencyMixin, Base, TenantMixin

#: En attente d'accord (aucune écriture), comptabilisée, annulée.
PENDING, POSTED, CANCELLED = "pending", "posted", "cancelled"


class ExpenseCategory(Base, TenantMixin):
    """Catégorie de dépense, liée à un compte de charge."""

    __table_args__ = (
        UniqueConstraint("company_id", "name", name="uq_expense_category_company_name"),
    )

    name: Mapped[str] = MappedColumn(String(80))
    group_name: Mapped[str] = MappedColumn(String(80), default="Divers")
    account_code: Mapped[str] = MappedColumn(String(10))
    position: Mapped[int] = MappedColumn(Integer, default=0)
    is_active: Mapped[bool] = MappedColumn(Boolean, default=True)


class Expense(Base, TenantMixin, AgencyMixin):
    """Dépense, payée tout de suite ou due à un fournisseur."""

    __table_args__ = (
        UniqueConstraint(
            "company_id", "reference", name="uq_expense_company_reference"
        ),
    )

    reference: Mapped[str] = MappedColumn(String(30), index=True)
    label: Mapped[str] = MappedColumn(String(200), nullable=False)
    status: Mapped[str] = MappedColumn(String(20), default=POSTED, index=True)

    #: Nom de la catégorie au moment de la saisie.
    category: Mapped[str] = MappedColumn(String(80), default="")
    category_id: Mapped[int | None] = MappedColumn(
        ForeignKey("expense_categories.id", ondelete="SET NULL"), nullable=True
    )
    charge_account: Mapped[str | None] = MappedColumn(String(10))

    #: Montant total payé (TTC), dont ``tax_amount`` de TVA récupérable.
    amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    tax_amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    expense_date: Mapped[date | None] = MappedColumn(Date, default=date.today)

    #: Mode de règlement ; ``credit`` tant qu'une dépense à crédit est due.
    payment_method: Mapped[str] = MappedColumn(String(20), default="cash")
    #: Vrai si la dépense est passée par le compte du fournisseur.
    on_credit: Mapped[bool] = MappedColumn(Boolean, default=False)
    paid_on: Mapped[date | None] = MappedColumn(Date)
    treasury_account: Mapped[str | None] = MappedColumn(String(10))

    supplier_id: Mapped[int | None] = MappedColumn(ForeignKey("partners.id"), nullable=True)
    piece_number: Mapped[str | None] = MappedColumn(String(60))
    notes: Mapped[str | None] = MappedColumn(String(500))

    attachment_key: Mapped[str | None] = MappedColumn(String(200))
    attachment_name: Mapped[str | None] = MappedColumn(String(200))

    approved_by_id: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = MappedColumn(DateTime)

    def __repr__(self) -> str:
        return f"<Expense {self.reference} {self.amount}>"
