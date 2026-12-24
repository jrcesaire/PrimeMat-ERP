"""Schémas Facturation (Invoice)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.sales.schemas import SectionName


class DunningEventRead(BaseModel):
    """Relance adressée (lot L5)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    level: int
    sent_on: date
    channel: str
    delivery_id: int | None = None
    note: str | None = None
    created_at: datetime


class DunningCandidateRead(BaseModel):
    """Facture échue proposée à la relance.

    ``level`` est le palier **à envoyer maintenant** (le plus haut atteint et
    non encore notifié) ; ``sent_level`` rappelle le dernier palier déjà envoyé.
    """

    invoice_id: int
    reference: str
    partner_id: int
    #: Nom, téléphone et e-mail : l'écran affiche le client et pré-remplit le
    #: dialogue d'envoi (WhatsApp/e-mail) sans requête supplémentaire.
    partner_name: str | None = None
    partner_phone: str | None = None
    partner_email: str | None = None
    due_date: date
    days_overdue: int
    bucket: str
    amount_total: float
    amount_due: float
    level: int
    sent_level: int | None = None
    last_sent_on: date | None = None


class DunningSettingsRead(BaseModel):
    """Configuration effective des relances."""

    enabled: bool
    levels: list[int]
    channel: str
    template: str


class DunningMarkRequest(BaseModel):
    """Marquage manuel d'une relance (mode file d'actions)."""

    level: int | None = None
    note: str | None = None


class InvoiceCutRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    quantity: float
    length: float
    unit_price: float | None = None


class InvoiceLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int | None
    variant_id: int | None = None
    variant_name: str | None = None
    description: str | None
    section_name: str | None = None
    quantity: float
    unit: str | None
    sell_by_length: bool
    unit_price: float
    discount_percent: float
    total_length: float
    subtotal: float
    #: Position de la ligne : >= 9998 = forfait de pied (remise, expédition).
    position: int = 0
    cuts: list[InvoiceCutRead] = []


class InvoiceCutCreate(BaseModel):
    """Sous-ligne de coupe d'une facture (quantité × longueur)."""

    quantity: float = Field(default=1, gt=0)
    length: float = Field(gt=0)
    unit_price: float | None = Field(default=None, ge=0)


class InvoiceLineCreate(BaseModel):
    """Ligne de facture saisie/éditée (brouillon).

    Même anatomie que la ligne de devis : c'est ce qui permet de réutiliser la
    validation produit/variante/prix du module Ventes.
    """

    product_id: int | None = None
    variant_id: int | None = None
    #: Valeurs d'attributs cochées (une par axe) — résolues côté serveur.
    variant_value_ids: list[int] = []
    description: str | None = None
    section_name: SectionName = None
    quantity: float = Field(default=1, gt=0)
    unit: str | None = None
    sell_by_length: bool = False
    unit_price: float = Field(default=0, ge=0)
    discount_percent: float = Field(default=0, ge=0, le=100)
    cuts: list[InvoiceCutCreate] = []


class InvoiceUpdate(BaseModel):
    """Édition d'une facture brouillon.

    ``discount_amount`` et ``shipping_amount`` pilotent les deux lignes
    forfaitaires de pied de facture (remise globale négative et expédition),
    reconstruites par le service — comme sur le devis.
    """

    partner_id: int | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    notes: str | None = None
    billing_address: str | None = None
    delivery_address: str | None = None
    tax_percent: float | None = None
    discount_amount: float | None = None
    shipping_amount: float | None = None
    lines: list[InvoiceLineCreate] | None = None


class InvoiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    order_id: int | None
    partner_id: int
    billing_address: str | None = None
    delivery_address: str | None = None
    status: str
    invoice_date: date
    due_date: date | None
    currency_code: str
    amount_untaxed: float
    tax_percent: float = 0
    tax_amount: float
    amount_total: float
    paid_amount: float
    amount_due: float
    payment_communication: str | None
    notes: str | None
    lines: list[InvoiceLineRead] = []


class BillableOrderRead(BaseModel):
    """Commande non annulée dont le reste à facturer est strictement positif."""

    id: int
    reference: str
    partner_id: int
    status: str
    order_date: date
    currency_code: str
    amount_total: float
    invoiced_amount: float
    remaining_amount: float


class InvoiceFromOrder(BaseModel):
    """Body : créer une facture depuis une commande.

    - ``mode="full"`` : facturation totale (ou du solde restant si des
      acomptes existent déjà).
    - ``mode="down_payment_percent"`` : acompte = ``value`` % du total.
    - ``mode="down_payment_fixed"`` : acompte = ``value`` (montant fixe).
    - ``post=False`` : la facture est créée en brouillon (comportement
      Odoo) ; ``post=True`` la comptabilise immédiatement.
    """

    order_id: int
    due_days: int = 0
    mode: Literal["full", "down_payment_percent", "down_payment_fixed"] = "full"
    value: float | None = None
    post: bool = False
