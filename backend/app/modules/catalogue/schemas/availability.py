"""Schémas de la disponibilité produit × établissement (phase 6)."""
from __future__ import annotations

from pydantic import BaseModel, Field


class AvailabilityItem(BaseModel):
    """Un produit et sa disponibilité **effective** pour l'établissement."""

    product_id: int
    reference: str
    name: str
    category_id: int | None = None
    category_name: str | None = None
    status: str | None = None
    is_active_for_agency: bool = True
    #: Le produit est-il activé au niveau du socle (`enable_sales`) ?
    enable_sales: bool = True

    model_config = {"from_attributes": True}


class AvailabilityPage(BaseModel):
    """Page de disponibilité + compteurs de l'établissement."""

    agency_id: int
    items: list[AvailabilityItem] = Field(default_factory=list)
    total: int = 0
    skip: int = 0
    limit: int = 50
    #: Nombre total de produits désactivés sur ce site (indépendant du filtre).
    disabled_total: int = 0


class AvailabilityToggle(BaseModel):
    """Bascule d'un produit pour un établissement."""

    product_id: int = Field(..., gt=0)
    is_active: bool


class AvailabilityUpdate(BaseModel):
    """Mise à jour par lot — idempotente (A-13)."""

    items: list[AvailabilityToggle] = Field(default_factory=list, max_length=500)


class AvailabilityBulk(BaseModel):
    """Application de masse par catégorie ou par sélection (A-14)."""

    is_active: bool
    category_id: int | None = Field(default=None, gt=0)
    product_ids: list[int] = Field(default_factory=list, max_length=2000)


class AvailabilityResult(BaseModel):
    """Compte-rendu d'une écriture : ce qui a été appliqué."""

    agency_id: int
    products: int = 0
    disabled: int = 0
    enabled: int = 0


class AgencyAvailabilitySummary(BaseModel):
    """Nombre de produits retirés, établissement par établissement."""

    agency_id: int
    disabled_products: int = 0


class AvailabilitySummary(BaseModel):
    """Vue consolidée pour les écrans qui n'affichent qu'un compteur."""

    items: list[AgencyAvailabilitySummary] = Field(default_factory=list)
    total_disabled: int = 0
    agencies_affected: int = 0
    products_total: int = 0
