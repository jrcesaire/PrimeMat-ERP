"""Schémas pour les entreprises et agences."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.shared.enums import ChartOfAccounts


# ------------------------------------------------------------------ #
# Company
# ------------------------------------------------------------------ #
class PaymentInfo(BaseModel):
    """Moyens de paiement proposés aux clients sur les devis et les factures."""

    bank_name: str | None = Field(default=None, max_length=120)
    account_holder: str | None = Field(default=None, max_length=200)
    rib: str | None = Field(default=None, max_length=60)
    iban: str | None = Field(default=None, max_length=60)
    swift: str | None = Field(default=None, max_length=20)
    mobile_operator: str | None = Field(default=None, max_length=60)
    mobile_number: str | None = Field(default=None, max_length=40)
    #: QR de paiement fourni par l'opérateur : image en data URL.
    qr: str | None = Field(
        default=None,
        max_length=2_000_000,
        pattern=r"^data:image/(png|jpeg);base64,[A-Za-z0-9+/=]+$",
    )


class CompanyBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    code: str = Field(..., min_length=2, max_length=20)
    domain: str | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    address: dict[str, Any] = Field(default_factory=dict)
    currency_code: str = Field(default="XOF", min_length=3, max_length=3)
    tax_country: str | None = None
    # Identité visuelle / documents — data URL limitée (~600 Ko encodés)
    logo: str | None = Field(default=None, max_length=800_000)
    establishment: str | None = Field(default=None, max_length=120)
    slogan: str | None = Field(default=None, max_length=255)
    # Informations fiscales et légales
    ncc: str | None = Field(default=None, max_length=100)
    rccm: str | None = Field(default=None, max_length=100)
    share_capital: str | None = Field(default=None, max_length=100)
    payment_info: PaymentInfo | None = None
    # Renseignements d'entité (assistant de configuration fiscale)
    greffe: str | None = Field(default=None, max_length=120)
    importer_code: str | None = Field(default=None, max_length=60)
    social_security_code: str | None = Field(default=None, max_length=60)
    activity_code: str | None = Field(default=None, max_length=60)
    closing_date: str | None = Field(default=None, max_length=32)
    fiscal_year_months: int = Field(default=12, ge=1, le=24)
    chart_of_accounts: ChartOfAccounts = Field(
        default=ChartOfAccounts.SYSCOHADA,
        description="Référentiel du plan comptable (assistant de configuration).",
    )
    is_active: bool = True


class CompanyCreate(CompanyBase):
    pass


class CompanyUpdate(BaseModel):
    """Mise à jour partielle : seuls les champs fournis sont modifiés."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, min_length=2, max_length=20)
    domain: str | None = None
    phone: str | None = None
    email: str | None = None
    website: str | None = None
    address: dict[str, Any] | None = None
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    tax_country: str | None = None
    logo: str | None = Field(default=None, max_length=800_000)
    establishment: str | None = Field(default=None, max_length=120)
    slogan: str | None = Field(default=None, max_length=255)
    ncc: str | None = Field(default=None, max_length=100)
    rccm: str | None = Field(default=None, max_length=100)
    share_capital: str | None = Field(default=None, max_length=100)
    payment_info: PaymentInfo | None = None
    # Renseignements d'entité (assistant de configuration fiscale)
    greffe: str | None = Field(default=None, max_length=120)
    importer_code: str | None = Field(default=None, max_length=60)
    social_security_code: str | None = Field(default=None, max_length=60)
    activity_code: str | None = Field(default=None, max_length=60)
    closing_date: str | None = Field(default=None, max_length=32)
    fiscal_year_months: int | None = Field(default=None, ge=1, le=24)
    chart_of_accounts: ChartOfAccounts | None = None
    is_active: bool | None = None


class CompanyRead(CompanyBase):
    id: int
    logo: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ------------------------------------------------------------------ #
# Agency
# ------------------------------------------------------------------ #
class AgencyBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    code: str | None = None
    #: Code court de numérotation (3 alphanumériques, unique par entreprise).
    short_code: str | None = Field(
        default=None,
        max_length=3,
        description="Code établissement sur 3 caractères (ex. YOP) — préfixe de numérotation.",
    )
    address: dict[str, Any] = Field(default_factory=dict)
    phone: str | None = None
    email: str | None = None
    is_active: bool = True
    #: Établissement siège (reçoit les données historiques).
    is_headquarters: bool = False
    # Identité propre, reprise sur les documents de l'établissement.
    logo: str | None = Field(default=None, max_length=800_000)
    slogan: str | None = Field(default=None, max_length=255)
    ncc: str | None = Field(default=None, max_length=100)
    rccm: str | None = Field(default=None, max_length=100)
    share_capital: str | None = Field(default=None, max_length=100)


class AgencyCreate(AgencyBase):
    #: Obligatoire à la création : sert de préfixe de numérotation (D-03).
    short_code: str = Field(
        ...,
        min_length=3,
        max_length=3,
        pattern=r"^[A-Za-z0-9]{3}$",
        description="Code établissement sur 3 caractères alphanumériques.",
    )


class AgencyUpdate(BaseModel):
    """Mise à jour partielle d'un établissement."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=20)
    short_code: str | None = Field(
        default=None,
        min_length=3,
        max_length=3,
        pattern=r"^[A-Za-z0-9]{3}$",
    )
    address: dict[str, Any] | None = None
    phone: str | None = None
    email: str | None = None
    is_active: bool | None = None
    is_headquarters: bool | None = None
    logo: str | None = Field(default=None, max_length=800_000)
    slogan: str | None = Field(default=None, max_length=255)
    ncc: str | None = Field(default=None, max_length=100)
    rccm: str | None = Field(default=None, max_length=100)
    share_capital: str | None = Field(default=None, max_length=100)


class AgencyRead(AgencyBase):
    id: int
    company_id: int
    #: Établissement archivé : exclu de la sélection et des affectations.
    is_archived: bool = False
    #: Date d'archivage (affichée dans la liste de la console).
    archived_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class AgencyAdminRead(AgencyRead):
    """Établissement enrichi pour la console : nombre de comptes affectés."""

    #: Comptes affectés (table `user_agencies` ou rattachement principal).
    user_count: int = 0
