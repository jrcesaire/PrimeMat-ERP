"""Modèles Entreprise et Agence — isolation multi-tenant."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from enum import Enum as PyEnum

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import Base
from app.shared.enums import ChartOfAccounts, TaxRegime


# Table d'association Entreprise <-> Devise autorisée
company_currencies = Table(
    "company_currencies",
    Base.metadata,
    Column("company_id", Integer, ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True),
    Column("currency_code", String(3), ForeignKey("currencies.code"), primary_key=True),
)


class Company(Base):
    """
    Entreprise — entité racine de l'isolation multi-tenant.

    Une entreprise possède :
    - Un ou plusieurs agences / magasins
    - Une devise principale
    - Des paramètres propres
    - Des utilisateurs, rôles, taxes, etc.

    Company hérite de ``Base`` directement (pas de ``TenantMixin``)
    car c'est la racine hiérarchique.
    """

    id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=True)

    name: Mapped[str] = MappedColumn(String(200), nullable=False)
    code: Mapped[str] = MappedColumn(String(20), unique=True, nullable=False, index=True)
    domain: Mapped[str | None] = MappedColumn(String(200), default=None)
    phone: Mapped[str | None] = MappedColumn(String(50))
    email: Mapped[str | None] = MappedColumn(String(200))
    website: Mapped[str | None] = MappedColumn(String(200))
    address: Mapped[dict[str, Any]] = MappedColumn(JSON, default=dict)

    # Logo de l'entreprise : image encodée en data URL (base64)
    logo: Mapped[str | None] = MappedColumn(Text, nullable=True, default=None)

    # Établissement / agence principale (affiché à côté du nom dans le dashboard)
    establishment: Mapped[str | None] = MappedColumn(String(120), nullable=True, default=None)

    # Slogan affiché sur les documents (devis, factures, reçus...)
    slogan: Mapped[str | None] = MappedColumn(String(255), nullable=True, default=None)

    # Informations fiscales et légales
    ncc: Mapped[str | None] = MappedColumn(String(100), nullable=True, default=None)
    rccm: Mapped[str | None] = MappedColumn(String(100), nullable=True, default=None)
    share_capital: Mapped[str | None] = MappedColumn(String(100), nullable=True, default=None)

    # RIB, mobile money et QR de paiement (schéma ``PaymentInfo``), imprimés sur
    # les devis et les factures.
    payment_info: Mapped[dict[str, Any] | None] = MappedColumn(JSON, nullable=True, default=None)

    # Renseignements d'entité — saisis à l'assistant de configuration fiscale
    # et repris sur les documents officiels (devis, factures, états).
    greffe: Mapped[str | None] = MappedColumn(String(120), nullable=True, default=None)
    importer_code: Mapped[str | None] = MappedColumn(String(60), nullable=True, default=None)
    social_security_code: Mapped[str | None] = MappedColumn(String(60), nullable=True, default=None)
    activity_code: Mapped[str | None] = MappedColumn(String(60), nullable=True, default=None)
    # Date d'arrêté des comptes — « 31/12 » ou une date complète.
    closing_date: Mapped[str | None] = MappedColumn(String(32), nullable=True, default=None)
    # Durée de l'exercice en mois (12 = année civile).
    fiscal_year_months: Mapped[int] = MappedColumn(
        Integer, nullable=False, default=12, server_default="12"
    )

    currency_code: Mapped[str] = MappedColumn(
        String(3), ForeignKey("currencies.code"), nullable=False, default="XOF"
    )
    tax_country: Mapped[str | None] = MappedColumn(String(2))

    # Régime fiscal OHADA Côte d'Ivoire — pas de basculement automatique,
    # pas de blocage : alerte uniquement en cas de dépassement de seuil CA.
    tax_regime: Mapped[TaxRegime | None] = MappedColumn(
        Enum(TaxRegime), nullable=True, default=None
    )
    suggested_tax_regime: Mapped[TaxRegime | None] = MappedColumn(
        Enum(TaxRegime), nullable=True, default=None
    )

    # Référentiel du plan comptable — commercial par défaut. Il détermine le
    # plan chargé par le seed et la codification des comptes (les comptes de
    # capitaux et la classe 7 diffèrent de l'un à l'autre).
    chart_of_accounts: Mapped[ChartOfAccounts] = MappedColumn(
        Enum(ChartOfAccounts),
        nullable=False,
        default=ChartOfAccounts.SYSCOHADA,
        server_default=ChartOfAccounts.SYSCOHADA.value,
    )
    #: Nombre de chiffres des comptes du plan et des comptes de tiers. Réglés dans
    #: les paramètres comptables : ``AccountNumberingService`` renumérote l'existant.
    account_digits: Mapped[int] = MappedColumn(
        Integer, nullable=False, default=6, server_default="6"
    )
    partner_account_digits: Mapped[int] = MappedColumn(
        Integer, nullable=False, default=7, server_default="7"
    )

    is_active: Mapped[bool] = MappedColumn(Boolean, default=True)

    created_at: Mapped[datetime] = MappedColumn(default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = MappedColumn(
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # Relations — collections jamais chargées d'office : elles l'étaient à
    # chaque requête authentifiée. À demander avec ``selectinload`` au besoin.
    agencies: Mapped[list["Agency"]] = relationship(
        "Agency", back_populates="company",
        cascade="all, delete-orphan", lazy="select",
    )
    users: Mapped[list["User"]] = relationship(
        "User", back_populates="company",
        cascade="all, delete-orphan", lazy="select",
    )
    settings: Mapped[list["Setting"]] = relationship(
        "Setting", back_populates="company",
        cascade="all, delete-orphan", lazy="select",
    )
    taxes: Mapped[list["Tax"]] = relationship(
        "Tax", back_populates="company",
        cascade="all, delete-orphan", lazy="select",
    )
    sequences: Mapped[list["Sequence"]] = relationship(
        "Sequence", back_populates="company",
        cascade="all, delete-orphan", lazy="select",
    )
    currencies: Mapped[list["Currency"]] = relationship(
        "Currency",
        secondary="company_currencies",
        back_populates="companies",
        lazy="select",
    )

    def __repr__(self) -> str:
        return f"<Company {self.code} - {self.name}>"


class Agency(Base):
    """
    Établissement (agence / magasin / site) appartenant à une entreprise.

    Deuxième axe d'isolation : les pièces comptables, la trésorerie et la
    facturation portent ``agency_id``. Les données du socle (tiers, catalogue)
    restent au niveau entreprise (``agency_id`` NULL) et sont partagées.

    Exemple : entreprise 'ABC' → établissements 'Cocody' (siège), 'Bingerville',
    'Yopougon'.
    """

    id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=True)

    company_id: Mapped[int] = MappedColumn(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = MappedColumn(String(200), nullable=False)
    code: Mapped[str] = MappedColumn(String(20), nullable=True, index=True)
    #: Code court (3 alphanumériques) préfixant la numérotation des documents de
    #: l'établissement (D-03) : `FA-YOP-0001`. Unique par entreprise.
    short_code: Mapped[str | None] = MappedColumn(String(3), nullable=True, index=True)
    address: Mapped[dict[str, Any]] = MappedColumn(JSON, default=dict)
    phone: Mapped[str | None] = MappedColumn(String(50))
    email: Mapped[str | None] = MappedColumn(String(200))
    is_active: Mapped[bool] = MappedColumn(Boolean, default=True)

    #: Établissement siège — reçoit les données historiques lors des migrations
    #: et sert de valeur par défaut aux utilisateurs non affectés.
    is_headquarters: Mapped[bool] = MappedColumn(
        Boolean, nullable=False, default=False
    )

    #: Archivage logique. Un établissement archivé disparaît de l'écran de
    #: sélection et des listes courantes, mais reste référencé par les pièces
    #: existantes : un ERP ne perd pas l'historique comptable (Q-08).
    is_archived: Mapped[bool] = MappedColumn(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    archived_at: Mapped[datetime | None] = MappedColumn(
        DateTime, nullable=True, default=None
    )

    # Identité propre à l'établissement, reprise sur ses documents officiels.
    logo: Mapped[str | None] = MappedColumn(Text, nullable=True, default=None)
    slogan: Mapped[str | None] = MappedColumn(String(255), nullable=True, default=None)
    ncc: Mapped[str | None] = MappedColumn(String(100), nullable=True, default=None)
    rccm: Mapped[str | None] = MappedColumn(String(100), nullable=True, default=None)
    share_capital: Mapped[str | None] = MappedColumn(
        String(100), nullable=True, default=None
    )

    created_at: Mapped[datetime] = MappedColumn(default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = MappedColumn(
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # Relations — collections jamais chargées d'office : elles l'étaient à
    # chaque requête authentifiée. À demander avec ``selectinload`` au besoin.
    company: Mapped["Company"] = relationship("Company", back_populates="agencies")
    users: Mapped[list["User"]] = relationship(
        "User", back_populates="agency",
        cascade="all, delete-orphan", lazy="select",
    )
    user_links: Mapped[list["UserAgency"]] = relationship(
        "UserAgency", back_populates="agency",
        cascade="all, delete-orphan", lazy="select",
    )

    def __repr__(self) -> str:
        return f"<Agency {self.code} - {self.name}>"
