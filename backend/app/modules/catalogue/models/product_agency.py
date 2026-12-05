"""Disponibilité d'un produit par établissement (Q-07).

Le **défaut est l'activation** : on ne stocke que les exceptions, donc aucune
ligne n'est créée pour un produit jamais touché (R-40, R-44). Une base existante
fonctionne sans reprise de données.

Conséquence de conception : cette table décrit un **couple** (établissement,
produit), elle n'appartient pas à un établissement. Elle est donc volontairement
sans ``AgencyMixin`` et **exclue du filtre automatique** par établissement
(`AGENCY_EXCLUDED_MODELS`) : la console l'interroge pour le site qu'elle a
sélectionné, qui n'est pas forcément celui du jeton.
"""
from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Index, Integer, UniqueConstraint, true
from sqlalchemy.orm import Mapped, MappedColumn

from app.core.database import Base, TenantMixin


class ProductAgency(Base, TenantMixin):
    """Exception d'activation : ``is_active = false`` ⇒ produit retiré du site."""

    __tablename__ = "product_agencies"
    __table_args__ = (
        UniqueConstraint(
            "agency_id",
            "product_id",
            name="uq_product_agencies_agency_product",
        ),
        Index("ix_product_agencies_company_agency", "company_id", "agency_id"),
        Index("ix_product_agencies_agency_active", "agency_id", "is_active"),
    )

    agency_id: Mapped[int] = MappedColumn(
        Integer,
        ForeignKey("agencies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[int] = MappedColumn(
        Integer,
        ForeignKey("products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_active: Mapped[bool] = MappedColumn(
        Boolean, nullable=False, default=True, server_default=true()
    )
