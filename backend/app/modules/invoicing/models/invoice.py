"""
Modèles Facturation — Invoice / InvoiceLine / InvoiceLineCut.

Une facture est générée depuis une commande client, en préservant les
sous-lignes de coupes BAC (listes de longueurs à découper).

Formule ligne BAC ::
    Montant = Σ(quantité × longueur × prix unitaire)
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import (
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
from app.shared.enums import InvoiceStatus


class Invoice(Base, TenantMixin, AgencyMixin):
    """Facture client (pro forma / émise / payée)."""

    __table_args__ = (
        #: La numérotation est isolée par entreprise (F-01) : deux sociétés
        #: peuvent donc avoir chacune leur FAC-000001 sans collision.
        UniqueConstraint(
            "company_id", "reference", name="uq_invoice_company_reference"
        ),
    )

    reference: Mapped[str] = MappedColumn(String(30), index=True)
    order_id: Mapped[int | None] = MappedColumn(ForeignKey("sales_orders.id"), nullable=True)
    partner_id: Mapped[int] = MappedColumn(
        ForeignKey("partners.id"), nullable=False, index=True
    )

    # Adresses imprimées sur la facture : instantanés modifiables tant que la
    # facture est en brouillon (à défaut, l'adresse du client est utilisée).
    billing_address: Mapped[str | None] = MappedColumn(String(500))
    delivery_address: Mapped[str | None] = MappedColumn(String(500))

    status: Mapped[str] = MappedColumn(
        String(20), default=InvoiceStatus.DRAFT.value, index=True
    )
    invoice_date: Mapped[date] = MappedColumn(Date, default=date.today)
    due_date: Mapped[date | None] = MappedColumn(Date)

    currency_code: Mapped[str] = MappedColumn(String(3), default="XOF")

    # Contact commercial hérité de la commande (pas de saisie sur la facture).
    salesperson_id: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    amount_untaxed: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    # Taux de TVA appliqué (hérité de la commande, éditable en brouillon) : il
    # permet de recalculer la taxe quand les lignes sont modifiées.
    tax_percent: Mapped[float] = MappedColumn(Numeric(6, 2), default=0, nullable=False)
    tax_amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    amount_total: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    paid_amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)

    notes: Mapped[str | None] = MappedColumn(String(2000))
    payment_communication: Mapped[str | None] = MappedColumn(String(200))

    lines: Mapped[list["InvoiceLine"]] = relationship(
        "InvoiceLine", back_populates="invoice",
        cascade="all, delete-orphan", lazy="selectin",
        order_by="InvoiceLine.id",
    )

    partner: Mapped["Partner"] = relationship("Partner")
    company: Mapped["Company"] = relationship("Company")
    salesperson: Mapped["User | None"] = relationship(
        "User", foreign_keys=[salesperson_id], lazy="selectin"
    )

    @property
    def amount_due(self) -> float:
        return max(float(self.amount_total) - float(self.paid_amount), 0.0)

    def __repr__(self) -> str:
        return f"<Invoice {self.reference} [{self.status}]>"


class InvoiceLine(Base, TenantMixin, AgencyMixin):
    """Ligne de facture — standard ou BAC (cuts)."""

    invoice_id: Mapped[int] = MappedColumn(
        ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int | None] = MappedColumn(ForeignKey("products.id"), nullable=True)
    # Variante du produit (optionnelle) — ``variant_name`` est un instantané
    # du libellé (réimpression fidèle des documents).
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

    invoice: Mapped["Invoice"] = relationship("Invoice", back_populates="lines")
    product: Mapped["Product"] = relationship("Product", lazy="selectin")
    variant: Mapped["ProductVariant | None"] = relationship(
        "ProductVariant", lazy="selectin"
    )
    cuts: Mapped[list["InvoiceLineCut"]] = relationship(
        "InvoiceLineCut", back_populates="line",
        cascade="all, delete-orphan", lazy="selectin",
    )

    def compute_totals(self) -> None:
        """Calcule les totaux de la ligne (standard ou BAC multi-longueurs).

        Même formule que la ligne de devis : c'est ce calcul qui permet de
        recalculer une facture brouillon après édition de ses lignes.
        """
        price = float(self.unit_price or 0)
        if self.sell_by_length and self.cuts:
            total_len = sum(float(c.quantity) * float(c.length) for c in self.cuts)
            self.total_length = total_len
            self.subtotal = sum(
                float(c.quantity) * float(c.length) * float(c.unit_price or price)
                for c in self.cuts
            )
        else:
            qty = float(self.quantity or 0)
            self.total_length = qty
            self.subtotal = qty * price
        if self.discount_percent:
            self.subtotal = float(self.subtotal) * (
                1 - float(self.discount_percent) / 100
            )


class InvoiceLineCut(Base):
    """Sous-ligne de coupe BAC d'une facture (quantité × longueur)."""

    __tablename__ = "invoice_line_cuts"

    id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=True)
    line_id: Mapped[int] = MappedColumn(
        ForeignKey("invoice_lines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity: Mapped[float] = MappedColumn(Numeric(14, 4), default=1)
    length: Mapped[float] = MappedColumn(Numeric(12, 4), nullable=False)
    unit_price: Mapped[float | None] = MappedColumn(Numeric(14, 4))

    line: Mapped["InvoiceLine"] = relationship("InvoiceLine", back_populates="cuts")