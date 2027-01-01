"""Schémas Finance (dépenses)."""
from __future__ import annotations

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

PaymentMethod = Literal["cash", "bank", "check", "mobile_money"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class ExpenseCategoryWrite(BaseModel):
    name: Name
    group_name: Name = "Divers"
    account_code: str = Field(min_length=3, max_length=10)
    is_active: bool = True


class ExpenseCategoryRead(ExpenseCategoryWrite):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    group_name: str
    account_code: str
    account_name: str | None = None
    #: Nombre de dépenses : une catégorie utilisée ne se supprime pas.
    usage: int = 0


class ChargeAccountRead(BaseModel):
    code: str
    name: str


class ExpenseWrite(BaseModel):
    label: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    category_id: int
    amount: float = Field(gt=0, lt=10_000_000_000)
    #: TVA récupérable comprise dans ``amount`` (0 si le régime l'exclut).
    tax_amount: float = Field(default=0, ge=0)
    expense_date: date | None = None
    #: ``credit`` : à payer plus tard, au compte du fournisseur.
    payment_method: PaymentMethod | Literal["credit"] = "cash"
    treasury_account_id: int | None = None
    supplier_id: int | None = None
    piece_number: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=500)


class ExpenseSettle(BaseModel):
    payment_method: PaymentMethod = "cash"
    treasury_account_id: int | None = None
    paid_on: date | None = None


class ExpenseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    label: str
    status: str
    category: str
    category_id: int | None
    charge_account: str | None
    amount: float
    tax_amount: float
    expense_date: date | None
    payment_method: str
    on_credit: bool
    paid_on: date | None
    treasury_account: str | None
    supplier_id: int | None
    supplier_name: str | None = None
    piece_number: str | None
    notes: str | None
    attachment_name: str | None
    #: Le compte utilisé n'est plus (ou pas) celui de la catégorie.
    account_mismatch: bool = False


class EntryLineRead(BaseModel):
    account_code: str
    account_name: str | None
    label: str | None = None
    debit: float
    credit: float


class ExpenseEntryRead(BaseModel):
    reference: str
    entry_date: date
    journal_code: str
    description: str | None
    lines: list[EntryLineRead]


class ExpensePreview(BaseModel):
    journal_code: str
    lines: list[EntryLineRead]
    #: La dépense attendra l'accord d'un responsable.
    needs_approval: bool


class ApprovalSettings(BaseModel):
    """Montant au-delà duquel une dépense attend un accord ; 0 = jamais."""

    approval_threshold: int = Field(ge=0, le=10_000_000_000)


class TreasuryChoice(BaseModel):
    id: int
    name: str
    account_code: str
    kind: str


class ExpenseOptions(BaseModel):
    """Ce que le formulaire doit savoir de l'entreprise et du profil."""

    vat_allowed: bool
    treasury_accounts: list[TreasuryChoice]
    default_accounts: dict[str, str]
    approval_threshold: float | None
    can_approve: bool
