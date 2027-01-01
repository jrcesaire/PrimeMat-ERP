"""Schémas du référentiel comptable — plan commercial ou non lucratif."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.modules.accounting.data import MAX_ACCOUNT_DIGITS, MIN_ACCOUNT_DIGITS


class ChartOptionRead(BaseModel):
    """Référentiel sélectionnable, avec le nombre de comptes qu'il apporte."""

    value: str
    label: str
    account_count: int


class ChartSettingsRead(BaseModel):
    """État du référentiel comptable de l'entreprise."""

    chart_of_accounts: str
    label: str
    account_count: int
    #: Nombre de chiffres des comptes du plan, puis des comptes de tiers.
    account_digits: int
    partner_account_digits: int
    #: Faux tant que la comptabilité n'est pas vierge (cf. ``blockers``).
    can_change: bool
    #: Ce qui empêche la bascule — « 12 écritures », « 3 immobilisations »…
    blockers: list[str] = Field(default_factory=list)
    available: list[ChartOptionRead] = Field(default_factory=list)


class ChartSettingsUpdate(BaseModel):
    """Bascule vers un autre référentiel comptable."""

    chart_of_accounts: str = Field(..., min_length=1, max_length=20)


class AccountNumberingUpdate(BaseModel):
    """Nombre de chiffres des comptes ; l'existant est renuméroté."""

    account_digits: int = Field(ge=MIN_ACCOUNT_DIGITS, le=MAX_ACCOUNT_DIGITS)
    partner_account_digits: int = Field(ge=MIN_ACCOUNT_DIGITS, le=MAX_ACCOUNT_DIGITS)


__all__ = ["AccountNumberingUpdate", "ChartOptionRead", "ChartSettingsRead", "ChartSettingsUpdate"]
