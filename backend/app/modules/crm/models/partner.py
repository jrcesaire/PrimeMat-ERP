"""
Modèles Client / Fournisseur (Partner), Contacts et Adresses.

Un ``Partner`` peut être :
- un client (particulier, entreprise, professionnel)
- un fournisseur
- les deux (client ET fournisseur)
- un autre tiers (associé, bailleur, transporteur…), dont le type est libre

Le CRM gère les chantiers (Sites) attachés aux clients.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import AgencyMixin, Base, TenantMixin
from app.shared.enums import AddressType, EntityType, Gender
from app.modules.catalogue.models.product import ProductCategory


class Partner(Base, TenantMixin, AgencyMixin):
    """
    Partenaire commercial : client ou fournisseur.

    - ``role`` : client, supplier, les deux (both) ou autre tiers (other)
    - ``entity_type`` : individual / company / professional
    - ``credit_limit`` : limite de crédit

    Socle partagé : ``agency_id`` reste ``NULL`` pour la version groupe. Une
    modification faite depuis un établissement crée une **surcharge locale**
    (``override_of_id``) sans jamais altérer la ligne partagée (D-06).
    """

    #: Ligne socle surchargée par cet établissement (``NULL`` = ligne de socle).
    override_of_id: Mapped[int | None] = MappedColumn(
        ForeignKey("partners.id", ondelete="CASCADE"), nullable=True, index=True
    )

    # Un compte auxiliaire n'appartient qu'à un tiers. Les fiches locales
    # portent celui de leur fiche commune : elles sont hors de l'index.
    __table_args__ = tuple(
        Index(
            f"uq_partners_{column}", "company_id", column, unique=True,
            sqlite_where=text("override_of_id IS NULL"),
            postgresql_where=text("override_of_id IS NULL"),
        )
        for column in ("customer_account", "supplier_account", "other_account")
    )

    #: Socle partagé : aucune estampille automatique à la création (D-06).
    __agency_socle__ = True

    name: Mapped[str] = MappedColumn(String(200), nullable=False, index=True)
    code: Mapped[str | None] = MappedColumn(String(30), index=True)
    role: Mapped[str] = MappedColumn(String(10), default="client")

    entity_type: Mapped[str] = MappedColumn(String(20), default=EntityType.INDIVIDUAL.value)
    gender: Mapped[str] = MappedColumn(String(10), default=Gender.UNSET.value)

    phone: Mapped[str | None] = MappedColumn(String(50))
    email: Mapped[str | None] = MappedColumn(String(200))
    website: Mapped[str | None] = MappedColumn(String(200))

    # --- Diffusion documentaire (lot L3) -------------------------------- #
    #: Canal préféré pour l'envoi des documents : ``email`` ou ``whatsapp``.
    preferred_channel: Mapped[str | None] = MappedColumn(String(20))
    #: Horodatage du consentement WhatsApp (politique Meta : opt-in requis).
    whatsapp_opt_in_at: Mapped[datetime | None] = MappedColumn(DateTime)
    #: Dernier message **entrant** WhatsApp : détermine la fenêtre de 24 h.
    last_inbound_at: Mapped[datetime | None] = MappedColumn(DateTime)

    # Informations fiscales
    tax_number: Mapped[str | None] = MappedColumn(String(50))
    registration_number: Mapped[str | None] = MappedColumn(String(50))

    # --- Comptabilité auxiliaire ---------------------------------------- #
    #: Numéro du grand livre client : compte collectif + n° (4111 + 1 = 4111001).
    customer_account: Mapped[str | None] = MappedColumn(String(20))
    #: Numéro du grand livre fournisseur (4011 + 1 = 4011001).
    supplier_account: Mapped[str | None] = MappedColumn(String(20))
    #: Numéro du grand livre d'un autre tiers (4711 + 1 = 4711001).
    other_account: Mapped[str | None] = MappedColumn(String(20))
    #: Nature d'un « autre tiers », en toutes lettres : associé, bailleur…
    other_type: Mapped[str | None] = MappedColumn(String(60))

    # Conditions commerciales
    credit_limit: Mapped[float | None] = MappedColumn(Numeric(14, 4))
    payment_terms_days: Mapped[int | None] = MappedColumn(Integer)
    price_list_id: Mapped[int | None] = MappedColumn(Integer)
    default_discount: Mapped[float | None] = MappedColumn(Numeric(6, 2))

    # Fournisseurs — évaluation (1-5) et délai d'approvisionnement moyen
    rating: Mapped[float | None] = MappedColumn(Numeric(3, 2))
    delivery_days: Mapped[int | None] = MappedColumn(Integer)

    # Statut
    is_active: Mapped[bool] = MappedColumn(Boolean, default=True)

    # Relations
    contacts: Mapped[list["Contact"]] = relationship(
        "Contact", back_populates="partner",
        cascade="all, delete-orphan", lazy="selectin",
    )
    addresses: Mapped[list["PartnerAddress"]] = relationship(
        "PartnerAddress", back_populates="partner",
        cascade="all, delete-orphan", lazy="selectin",
    )
    sites: Mapped[list["Site"]] = relationship(
        "Site", back_populates="partner",
        cascade="all, delete-orphan", lazy="selectin",
    )
    # Classification fournisseur : catégories de produits approvisionnées
    category_links: Mapped[list["PartnerCategory"]] = relationship(
        "PartnerCategory", back_populates="partner",
        cascade="all, delete-orphan", lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Partner {self.name} [{self.role}]>"


class Contact(Base, TenantMixin):
    """Contact d'un partenaire (nom, téléphone, email, fonction)."""

    partner_id: Mapped[int] = MappedColumn(
        ForeignKey("partners.id", ondelete="CASCADE"), nullable=False
    )
    first_name: Mapped[str] = MappedColumn(String(100), nullable=False)
    last_name: Mapped[str] = MappedColumn(String(100), nullable=False)
    phone: Mapped[str | None] = MappedColumn(String(50))
    email: Mapped[str | None] = MappedColumn(String(200))
    job_title: Mapped[str | None] = MappedColumn(String(100))
    is_primary: Mapped[bool] = MappedColumn(Boolean, default=False)

    partner: Mapped["Partner"] = relationship("Partner", back_populates="contacts")

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def __repr__(self) -> str:
        return f"<Contact {self.full_name}>"


class PartnerAddress(Base, TenantMixin):
    """
    Adresse d'un partenaire.

    - ``address_type`` : billing (facturation), delivery (livraison), site (chantier)
    """

    partner_id: Mapped[int] = MappedColumn(
        ForeignKey("partners.id", ondelete="CASCADE"), nullable=False
    )
    address_type: Mapped[str] = MappedColumn(String(20), default=AddressType.BILLING.value)
    label: Mapped[str | None] = MappedColumn(String(100))

    line_1: Mapped[str | None] = MappedColumn(String(200))
    line_2: Mapped[str | None] = MappedColumn(String(200))
    city: Mapped[str | None] = MappedColumn(String(100))
    state: Mapped[str | None] = MappedColumn(String(100))
    postal_code: Mapped[str | None] = MappedColumn(String(20))
    country: Mapped[str] = MappedColumn(String(2), default="CI")
    latitude: Mapped[float | None] = MappedColumn(Float)
    longitude: Mapped[float | None] = MappedColumn(Float)
    is_primary: Mapped[bool] = MappedColumn(Boolean, default=False)

    partner: Mapped["Partner"] = relationship("Partner", back_populates="addresses")

    def __repr__(self) -> str:
        return f"<PartnerAddress {self.address_type} - {self.city}>"


class PartnerCategory(Base, TenantMixin):
    """
    Classification fournisseur <-> catégories de produits.

    Un fournisseur est rattaché aux catégories de produits qu'il
    approvisionne — base du suggesteur de fournisseurs par produit (BC).
    """

    partner_id: Mapped[int] = MappedColumn(
        ForeignKey("partners.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[int] = MappedColumn(
        ForeignKey("product_categories.id", ondelete="CASCADE"), nullable=False, index=True
    )

    partner: Mapped["Partner"] = relationship("Partner", back_populates="category_links")
    category: Mapped["ProductCategory"] = relationship(ProductCategory, lazy="selectin")

    __table_args__ = (
        UniqueConstraint(
            "partner_id", "category_id", name="uq_partner_category"
        ),
    )

    def __repr__(self) -> str:
        return f"<PartnerCategory partner={self.partner_id} cat={self.category_id}>"