"""Lien public d'un devis : consultation et validation en ligne par le client."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, MappedColumn

from app.core.database import Base, TenantMixin


class QuoteShareLink(Base, TenantMixin):
    """Un lien par devis. Le jeton fait office de clé : il ne se devine pas."""

    quote_id: Mapped[int] = MappedColumn(
        ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    token: Mapped[str] = MappedColumn(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = MappedColumn(DateTime, nullable=False)
    #: Dernière ouverture de la page par le destinataire.
    viewed_at: Mapped[datetime | None] = MappedColumn(DateTime)

    # --- Accord du client ---
    accepted_at: Mapped[datetime | None] = MappedColumn(DateTime)
    accepted_name: Mapped[str | None] = MappedColumn(String(200))
    accepted_ip: Mapped[str | None] = MappedColumn(String(64))
    #: Empreinte du devis accepté : un devis modifié ensuite redemande l'accord.
    accepted_version: Mapped[str | None] = MappedColumn(String(64))
    #: Motif pour lequel l'accord n'a pas pu confirmer le devis tout seul.
    blocked_reason: Mapped[str | None] = MappedColumn(String(500))
