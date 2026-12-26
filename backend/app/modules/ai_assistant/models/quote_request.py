"""Demande analysée par l'IA et vocabulaire appris des corrections."""
from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, MappedColumn

from app.core.database import AgencyMixin, Base, TenantMixin


class AiQuoteRequest(Base, TenantMixin, AgencyMixin):
    """Demande d'un client (texte, photo, document) et son brouillon de devis.

    Les lignes vivent ici tant qu'elles ne sont pas toutes identifiées ; seules
    les lignes complètes sont recopiées dans le devis lié. Le fichier d'origine
    n'est pas conservé : seul le texte de chaque ligne l'est.
    """

    source_type: Mapped[str] = MappedColumn(String(20), nullable=False)
    source_name: Mapped[str | None] = MappedColumn(String(255))
    client_hint: Mapped[str | None] = MappedColumn(String(200))
    remarks: Mapped[str | None] = MappedColumn(Text)

    partner_id: Mapped[int | None] = MappedColumn(
        ForeignKey("partners.id", ondelete="SET NULL"), nullable=True, index=True
    )
    quote_id: Mapped[int | None] = MappedColumn(
        ForeignKey("quotes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    #: Empreinte du devis à la dernière synchronisation : détecte les
    #: modifications faites entre-temps dans l'éditeur de devis.
    quote_fingerprint: Mapped[str | None] = MappedColumn(String(64))

    lines: Mapped[list[dict[str, Any]]] = MappedColumn(JSON, default=list)
    messages: Mapped[list[dict[str, Any]]] = MappedColumn(JSON, default=list)
    undo_stack: Mapped[list[dict[str, Any]]] = MappedColumn(JSON, default=list)
    tax_percent: Mapped[float] = MappedColumn(Numeric(6, 2), default=0)

    #: Verrou optimiste : un appel IA dure plusieurs secondes, une correction
    #: manuelle faite pendant ce temps ne doit pas être écrasée.
    version: Mapped[int] = MappedColumn(Integer, nullable=False, default=1)

    __mapper_args__ = {"version_id_col": version}


class AiProductAlias(Base, TenantMixin):
    """Libellé client → produit, appris lorsqu'un vendeur corrige une ligne."""

    __table_args__ = (UniqueConstraint("company_id", "label", name="uq_ai_alias_label"),)

    label: Mapped[str] = MappedColumn(String(200), nullable=False, index=True)
    product_id: Mapped[int] = MappedColumn(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
