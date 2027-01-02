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
    quantity_returned: float = 0
    unit: str | None
    sell_by_length: bool
    total_length: float
    cuts: list[DeliveryCutRead] = []


class DeliveryReturnLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    delivery_line_id: int
    quantity: float
    unit_price: float
    tax_rate: float
    amount_untaxed: float
    tax_amount: float


class DeliveryReturnRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    delivery_id: int
    credit_note_id: int | None = None
    credit_note_reference: str | None = None
    reason: str | None = None
    returned_at: datetime
    amount_untaxed: float
    tax_amount: float
    amount_total: float
    lines: list[DeliveryReturnLineRead] = []


class DeliveryReturnLineRequest(BaseModel):
    """Quantité reprise sur une ligne du BL."""

    line_id: int
    quantity: float = Field(gt=0)


class DeliveryReturnRequest(BaseModel):
    """Body : retour total (lignes omises) ou partiel ligne à ligne."""

    reason: str | None = Field(default=None, max_length=300)
    lines: list[DeliveryReturnLineRequest] | None = None
    #: Facture à régulariser si le rattachement automatique ne convient pas.
    invoice_id: int | None = None


class DeliveryStatusUpdate(BaseModel):
    """Body : nouveau statut du bon."""

    status: str
    #: Accord d'un responsable pour livrer une vente non soldée.
    credit_override: bool = False


class DeliveryCreditRead(BaseModel):
    """Ce que le client doit au moment de livrer."""

    model_config = ConfigDict(from_attributes=True)

    due: float
    other_due: float
    ceiling: float
    can_override: bool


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
    returns: list[DeliveryReturnRead] = []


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
