"""Schémas du module Stock."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class WarehouseCreate(BaseModel):
    name: str
    code: str | None = None
    warehouse_type: str = "warehouse"
    address: dict[str, Any] = Field(default_factory=dict)
    #: Succursale de rattachement ; nul : commun à toutes.
    agency_id: int | None = None


class WarehouseUpdate(BaseModel):
    """Champs absents : inchangés."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    agency_id: int | None = None


class WarehouseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str | None = None
    warehouse_type: str
    is_active: bool
    agency_id: int | None = None
    agency_name: str | None = None


class StockLevelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    product_id: int
    quantity_on_hand: float
    quantity_reserved: float
    quantity_incoming: float
    available: float
    # Enrichissements de liste (lot L1) — évitent au frontend de reconstituer
    # les libellés à partir d'un catalogue tronqué.
    product_name: str | None = None
    product_reference: str | None = None
    warehouse_name: str | None = None


class MovementCreate(BaseModel):
    movement_type: str = "inbound"
    warehouse_id: int
    target_warehouse_id: int | None = None
    product_id: int
    quantity: float
    unit_cost: float | None = None
    reference_document: str | None = None
    reference_id: int | None = None
    notes: str | None = None


class MovementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    movement_type: str
    warehouse_id: int
    target_warehouse_id: int | None = None
    product_id: int
    quantity: float
    unit_cost: float | None = None
    created_at: datetime