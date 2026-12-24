"""
Modèles Devis (Quote) — avec lignes multi-longueurs pour tôles BAC.

Formule ligne BAC ::
    Montant = Σ(quantité × longueur × prix unitaire)
"""
from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import AgencyMixin, Base, TenantMixin


class Quote(Base, TenantMixin, AgencyMixin):
    """Devis client."""

    __table_args__ = (
        UniqueConstraint(
            "company_id", "reference", name="uq_quote_company_reference"
        ),
    )

    reference: Mapped[str] = MappedColumn(String(30), index=True)
    partner_id: Mapped[int] = MappedColumn(
        ForeignKey("partners.id"), nullable=False, index=True
    )
    site_id: Mapped[int | None] = MappedColumn(ForeignKey("sites.id"), nullable=True)
    # Adresse de facturation imprimée sur le document : instantané saisi sur le
    # devis (à défaut, l'adresse du client est utilisée par le gabarit).
    billing_address: Mapped[str | None] = MappedColumn(String(500))

    status: Mapped[str] = MappedColumn(String(20), default="draft", index=True)
    quote_date: Mapped[date] = MappedColumn(Date, default=date.today)
    valid_until: Mapped[date | None] = MappedColumn(Date)

    currency_code: Mapped[str] = MappedColumn(String(3), default="XOF")

    # Contact commercial (vendeur) : utilisateur avec privilèges commerciaux.
    # - choisi à la création du devis (si admin), sinon = créateur (commercial)
    # - hérité par la commande puis la facture (facture : pas de saisie)
    salesperson_id: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    amount_untaxed: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    discount_amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    tax_amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    # Frais d'expédition forfaitaires : ajoutés **après** la remise globale
    # (donc jamais remisés) et affichés juste avant le total — même convention
    # que ``SalesOrder.shipping_amount``.
    shipping_amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    # Expédition annoncée « incluse » (port offert) : le montant est alors
    # forcé à 0 et le document imprime « Expédition : Incluse ». Quand le
    # drapeau est faux, le montant ci-dessus est imprimé s'il est renseigné,
    # sinon le document affiche « Expédition : Non incluse ».
    shipping_included: Mapped[bool] = MappedColumn(
        Boolean, default=False, nullable=False
    )
    amount_total: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)

    # Marge prévisionnelle
    expected_cost: Mapped[float | None] = MappedColumn(Numeric(14, 4))
    expected_margin: Mapped[float | None] = MappedColumn(Numeric(14, 4))

    notes: Mapped[str | None] = MappedColumn(String(2000))
    terms: Mapped[str | None] = MappedColumn(String(2000))
    metadata_json: Mapped[dict[str, Any]] = MappedColumn(JSON, default=dict)

    lines: Mapped[list["QuoteLine"]] = relationship(
        "QuoteLine", back_populates="quote",
        cascade="all, delete-orphan", lazy="selectin",
        order_by="QuoteLine.id",
    )

    partner: Mapped["Partner"] = relationship("Partner")
    company: Mapped["Company"] = relationship("Company")
    salesperson: Mapped["User | None"] = relationship(
        "User", foreign_keys=[salesperson_id], lazy="selectin"
    )

    def __repr__(self) -> str:
        return f"<Quote {self.reference} [{self.status}]>"


class QuoteLine(Base, TenantMixin, AgencyMixin):
    """
    Ligne de devis.

    - Standard : ``quantity × unit_price``
    - Tôle BAC : ``sell_by_length=True`` → ``cuts`` (multi-longueurs)
    """

    quote_id: Mapped[int] = MappedColumn(
        ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int | None] = MappedColumn(
        ForeignKey("products.id"), nullable=True
    )
    # Variante du produit (optionnelle) — ``variant_name`` est un instantané du
    # libellé, conservé même si la variante est renommée ou supprimée
    # (réimpression fidèle des documents).
    variant_id: Mapped[int | None] = MappedColumn(
        ForeignKey("product_variants.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    variant_name: Mapped[str | None] = MappedColumn(String(300))
    # Titre de la section du document (lignes consécutives de même titre).
    section_name: Mapped[str | None] = MappedColumn(String(200))

    description: Mapped[str | None] = MappedColumn(String(500))
    quantity: Mapped[float] = MappedColumn(Numeric(14, 4), default=1)
    unit: Mapped[str | None] = MappedColumn(String(20))

    sell_by_length: Mapped[bool] = MappedColumn(Boolean, default=False)
    unit_price: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    discount_percent: Mapped[float] = MappedColumn(Numeric(6, 2), default=0)

    total_length: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    subtotal: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    position: Mapped[int] = MappedColumn(Integer, default=0)

    quote: Mapped["Quote"] = relationship("Quote", back_populates="lines")
    product: Mapped["Product"] = relationship("Product", lazy="selectin")
    variant: Mapped["ProductVariant | None"] = relationship(
        "ProductVariant", lazy="selectin"
    )
    cuts: Mapped[list["QuoteLineCut"]] = relationship(
        "QuoteLineCut", back_populates="line",
        cascade="all, delete-orphan", lazy="selectin",
    )

    def compute_totals(self) -> None:
        """Calcule les totaux de la ligne (standard ou BAC multi-longueurs)."""
        price = float(self.unit_price or 0)
        if self.sell_by_length and self.cuts:
            total_len = sum(float(c.quantity) * float(c.length) for c in self.cuts)
            self.total_length = total_len
            raw = sum(
                float(c.quantity) * float(c.length) * float(c.unit_price or price)
                for c in self.cuts
            )
            self.subtotal = raw
        else:
            qty = float(self.quantity or 0)
            self.total_length = qty
            raw = qty * price
            self.subtotal = raw
        if self.discount_percent:
            self.subtotal = float(self.subtotal) * (
                1 - float(self.discount_percent) / 100
            )


class QuoteLineCut(Base):
    """Sous-ligne de coupe BAC d'une ligne de devis (quantité × longueur)."""

    __tablename__ = "quote_line_cuts"

    id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=True)
    line_id: Mapped[int] = MappedColumn(
        ForeignKey("quote_lines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity: Mapped[float] = MappedColumn(Numeric(14, 4), default=1)
    length: Mapped[float] = MappedColumn(Numeric(12, 4), nullable=False)
    unit_price: Mapped[float | None] = MappedColumn(Numeric(14, 4))

    line: Mapped["QuoteLine"] = relationship("QuoteLine", back_populates="cuts")