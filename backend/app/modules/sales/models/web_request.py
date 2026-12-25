"""Demande de devis envoyée depuis le site web (jamais un devis en soi)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import Base, TenantMixin


class WebRequest(Base, TenantMixin):
    """Demande du site, visible de tous les établissements de l'entreprise.

    Le devis qui y répond (``quote``) porte, lui, l'établissement qui l'a créé.
    """

    __table_args__ = (
        UniqueConstraint("company_id", "reference", name="uq_web_request_reference"),
    )

    #: Référence donnée par le site (``DEM-AAAAMMJJ-NNNN``).
    reference: Mapped[str] = MappedColumn(String(40), nullable=False)
    #: ``new``, ``in_progress``, ``quoted`` ou ``closed`` (sans suite).
    status: Mapped[str] = MappedColumn(String(20), default="new", nullable=False, index=True)
    requested_at: Mapped[datetime] = MappedColumn(DateTime, nullable=False)

    full_name: Mapped[str] = MappedColumn(String(200), nullable=False)
    phone: Mapped[str] = MappedColumn(String(50), nullable=False)
    email: Mapped[str | None] = MappedColumn(String(200))
    city: Mapped[str | None] = MappedColumn(String(120))
    locality: Mapped[str | None] = MappedColumn(String(200))
    customer_type: Mapped[str | None] = MappedColumn(String(20))
    company_name: Mapped[str | None] = MappedColumn(String(200))
    response_channel: Mapped[str | None] = MappedColumn(String(20))
    delivery_requested: Mapped[bool] = MappedColumn(Boolean, default=False, nullable=False)
    delivery_location: Mapped[str | None] = MappedColumn(String(300))
    notes: Mapped[str | None] = MappedColumn(String(2000))
    #: Produits demandés, tels que le client les a vus sur le site.
    items: Mapped[list[dict[str, Any]]] = MappedColumn(JSON, default=list, nullable=False)

    quote_id: Mapped[int | None] = MappedColumn(
        ForeignKey("quotes.id", ondelete="SET NULL"), index=True
    )
    quote: Mapped["Quote | None"] = relationship("Quote", lazy="joined")  # noqa: F821
