"""Schémas Livraison."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class DeliveryCutRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    quantity: float
    length: float


class DeliveryLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int | None
    variant_id: int | None = None
    variant_name: str | None = None
    description: str | None
    quantity: float
    quantity_ordered: float
    unit: str | None
    sell_by_length: bool
    total_length: float
    cuts: list[DeliveryCutRead] = []


class DeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    #: Nul pour une livraison planifiée depuis une facture sans commande.
    order_id: int | None = None
    partner_id: int
    status: str
    delivery_date: date | None = None
    expected_date: date | None
    notes: str | None
    shipping_address: str | None
    #: Bon généré automatiquement par un encaissement (acompte ou solde).
    is_planned: bool = False
    planned_at: datetime | None = None
    source_invoice_id: int | None = None
    source_invoice_reference: str | None = None
    #: Horodatage de la sortie de stock et, le cas échéant, du retour.
    stock_consumed_at: datetime | None = None
    stock_returned_at: datetime | None = None
    #: Vrai quand la date prévue est volontairement « à préciser ».
    date_to_confirm: bool = False
    lines: list[DeliveryLineRead] = []


class DeliveryReturnRequest(BaseModel):
    """Body : retour total de la marchandise d'un BL livré."""

    reason: str | None = Field(default=None, max_length=300)


class DeliveryFromOrder(BaseModel):
    """Body : créer un bon de livraison depuis une commande."""

    order_id: int
    expected_date: date | None = None
    notes: str | None = None


class DeliveryScheduleUpdate(BaseModel):
    """Body : fixer la date de livraison prévue d'un bon.

    ``expected_date`` **null** bascule le bon en « à préciser » (client pas
    encore prêt à réceptionner, marchandise indisponible…). Le champ doit être
    présent dans la requête : l'absence est refusée en 422, pour ne pas rendre
    un effacement accidentel impossible à distinguer d'un oubli.
    """

    expected_date: date | None = None


class DeliveryStatusUpdate(BaseModel):
    status: str
