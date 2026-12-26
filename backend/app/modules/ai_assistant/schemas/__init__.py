"""Schémas du module Assistant IA."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.ai_assistant.services.ai_config import MAX_TIMEOUT, MIN_TIMEOUT


class AiStatus(BaseModel):
    configured: bool
    #: Machine qui reçoit les demandes, et si elle est sur place.
    host: str
    local: bool
    max_upload_mb: int


class AiConfigUpdate(BaseModel):
    """Réglages saisis ; un champ absent ou une clé masquée ne changent rien."""

    api_format: Literal["openai", "anthropic"] | None = None
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=1000)
    model: str | None = Field(default=None, max_length=200)
    timeout_seconds: int | None = Field(default=None, ge=MIN_TIMEOUT, le=MAX_TIMEOUT)


class AiTestResult(BaseModel):
    ok: bool
    message: str
    models: list[str] = Field(default_factory=list)


class Cut(BaseModel):
    quantity: float = Field(ge=1, le=1_000_000)
    length: float = Field(gt=0, le=1000)


class LineUpdate(BaseModel):
    """Correction manuelle d'une ligne (seuls les champs fournis changent)."""

    product_id: int | None = None
    quantity: float | None = Field(default=None, gt=0, le=10_000_000)
    cuts: list[Cut] | None = Field(default=None, max_length=50)
    #: Le vendeur valide la proposition telle quelle.
    confirm: bool = False


class PartnerUpdate(BaseModel):
    partner_id: int


class MessageCreate(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class Suggestion(BaseModel):
    product_id: int
    name: str
    reference: str


class LineRead(BaseModel):
    id: int
    raw_text: str
    product_id: int | None = None
    product_name: str | None = None
    reference: str | None = None
    variant_label: str | None = None
    by_length: bool = False
    unit: str | None = None
    quantity: float | None = None
    cuts: list[Cut] = Field(default_factory=list)
    discount_percent: float = 0
    #: Vrai si la ligne figure dans le devis.
    ready: bool
    #: Ce qu'il reste à régler, en clair.
    issue: str | None = None
    suggestions: list[Suggestion] = Field(default_factory=list)
    unit_price: float | None = None
    subtotal: float | None = None


class ChatMessage(BaseModel):
    role: str
    text: str


class QuoteSummary(BaseModel):
    id: int
    reference: str
    status: str
    currency_code: str
    amount_untaxed: float
    tax_amount: float
    amount_total: float


class RequestRead(BaseModel):
    id: int
    source_type: str
    source_name: str | None = None
    client_hint: str | None = None
    remarks: str | None = None
    partner_id: int | None = None
    partner_name: str | None = None
    created_at: datetime
    can_undo: bool
    lines: list[LineRead]
    messages: list[ChatMessage]
    quote: QuoteSummary | None = None


class RequestListItem(BaseModel):
    id: int
    created_at: datetime
    source_type: str
    source_name: str | None = None
    partner_name: str | None = None
    quote_reference: str | None = None
    lines_count: int
    pending_count: int
