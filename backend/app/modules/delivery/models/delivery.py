"""
Modèles Livraison — DeliveryNote / DeliveryLine / DeliveryLineCut.

Un bon de livraison est généré depuis une commande confirmée. Il présente
la commande de référence et les quantités à livrer, avec les listes de
longueurs à découper (coupes BAC) pour la préparation.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import AgencyMixin, Base, TenantMixin
from app.modules.accounting.models.credit_note import CreditNote
from app.shared.enums import DeliveryStatus


class DeliveryNote(Base, TenantMixin, AgencyMixin):
    """Bon de livraison attaché à une commande client."""

    __table_args__ = (
        UniqueConstraint(
            "company_id", "reference", name="uq_delivery_company_reference"
        ),
    )

    reference: Mapped[str] = MappedColumn(String(30), index=True)
    #: Commande d'origine. Nul pour une livraison **planifiée automatiquement**
    #: après encaissement d'une facture sans commande (vente directe).
    order_id: Mapped[int | None] = MappedColumn(
        ForeignKey("sales_orders.id"), nullable=True, index=True
    )
    partner_id: Mapped[int] = MappedColumn(
        ForeignKey("partners.id"), nullable=False, index=True
    )

    status: Mapped[str] = MappedColumn(
        String(20), default=DeliveryStatus.PENDING.value, index=True
    )
    delivery_date: Mapped[date | None] = MappedColumn(Date)
    expected_date: Mapped[date | None] = MappedColumn(Date)

    notes: Mapped[str | None] = MappedColumn(String(2000))
    shipping_address: Mapped[str | None] = MappedColumn(String(500))

    # --- Livraison planifiée par l'encaissement (acompte ou solde) --------- #
    #: Vrai quand le bon a été **créé automatiquement** au paiement d'une
    #: facture : le tableau de bord le présente comme une livraison à venir.
    is_planned: Mapped[bool] = MappedColumn(
        Boolean, default=False, nullable=False, server_default="0", index=True
    )
    #: Horodatage du paiement déclencheur (la date attendue en découle).
    planned_at: Mapped[datetime | None] = MappedColumn(DateTime, nullable=True)
    #: Facture à l'origine de la planification (traçabilité + idempotence).
    source_invoice_id: Mapped[int | None] = MappedColumn(
        ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True
    )
    #: Référence de cette facture, figée pour l'affichage (pas de jointure).
    source_invoice_reference: Mapped[str | None] = MappedColumn(String(30))

    #: Horodatage de la sortie de stock (une seule fois par bon). Nul tant que
    #: le bon n'a pas atteint ``delivered``/``completed`` : la validation est
    #: alors idempotente et la remise en brouillon reste possible.
    stock_consumed_at: Mapped[datetime | None] = MappedColumn(DateTime, nullable=True)
    #: Horodatage du retour de marchandise (stock réintégré). Un bon retourné
    #: peut être remis en brouillon / supprimé s'il n'a plus de paiement.
    stock_returned_at: Mapped[datetime | None] = MappedColumn(DateTime, nullable=True)

    @property
    def date_to_confirm(self) -> bool:
        """Vrai quand la date prévue est volontairement **« à préciser »**.

        Sémantique métier : le client a réglé (au moins un acompte) mais n'est
        pas prêt à réceptionner — ou la marchandise n'est pas disponible. Le bon
        reste au programme, sans échéance, donc jamais compté en retard.
        """
        return self.expected_date is None

    lines: Mapped[list["DeliveryLine"]] = relationship(
        "DeliveryLine", back_populates="delivery",
        cascade="all, delete-orphan", lazy="selectin",
    )
    returns: Mapped[list["DeliveryReturn"]] = relationship(
        "DeliveryReturn", back_populates="delivery",
        cascade="all, delete-orphan", lazy="selectin",
        order_by="DeliveryReturn.id",
    )

    partner: Mapped["Partner"] = relationship("Partner")
    company: Mapped["Company"] = relationship("Company")
    order: Mapped["SalesOrder"] = relationship("SalesOrder")

    def __repr__(self) -> str:
        return f"<DeliveryNote {self.reference} [{self.status}]>"


class DeliveryLine(Base, TenantMixin, AgencyMixin):
    """Ligne de bon de livraison — quantité commandée vs livrée."""

    delivery_id: Mapped[int] = MappedColumn(
        ForeignKey("delivery_notes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    #: Ligne de commande d'origine — permet de suivre la quantité livrée.
    order_line_id: Mapped[int | None] = MappedColumn(
        ForeignKey("sales_order_lines.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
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

    description: Mapped[str | None] = MappedColumn(String(500))
    quantity: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    quantity_ordered: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    #: Quantité déjà retournée (retours partiels successifs). Le reliquat
    #: retournable est ``quantity - quantity_returned``.
    quantity_returned: Mapped[float] = MappedColumn(
        Numeric(14, 4), default=0, nullable=False, server_default="0"
    )
    unit: Mapped[str | None] = MappedColumn(String(20))

    sell_by_length: Mapped[bool] = MappedColumn(Boolean, default=False)
    total_length: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)

    delivery: Mapped["DeliveryNote"] = relationship("DeliveryNote", back_populates="lines")
    product: Mapped["Product"] = relationship("Product", lazy="selectin")
    variant: Mapped["ProductVariant | None"] = relationship(
        "ProductVariant", lazy="selectin"
    )
    cuts: Mapped[list["DeliveryLineCut"]] = relationship(
        "DeliveryLineCut", back_populates="line",
        cascade="all, delete-orphan", lazy="selectin",
    )
    return_lines: Mapped[list["DeliveryReturnLine"]] = relationship(
        "DeliveryReturnLine", back_populates="delivery_line",
        lazy="selectin",
    )


class DeliveryLineCut(Base):
    """Sous-ligne de coupe BAC d'un bon de livraison."""

    __tablename__ = "delivery_line_cuts"

    id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=True)
    line_id: Mapped[int] = MappedColumn(
        ForeignKey("delivery_lines.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity: Mapped[float] = MappedColumn(Numeric(14, 4), default=1)
    length: Mapped[float] = MappedColumn(Numeric(12, 4), nullable=False)

    line: Mapped["DeliveryLine"] = relationship("DeliveryLine", back_populates="cuts")


class DeliveryReturn(Base, TenantMixin, AgencyMixin):
    """Retour de marchandise — total ou partiel — d'un bon de livraison.

    Chaque retour porte les quantités réellement reprises, leur valorisation
    commerciale et, si une facture est rattachable, l'avoir client généré.
    """

    delivery_id: Mapped[int] = MappedColumn(
        ForeignKey("delivery_notes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    #: Avoir généré automatiquement (client) — nul si aucun rattachement
    #: facture/valorisation n'était possible.
    credit_note_id: Mapped[int | None] = MappedColumn(
        ForeignKey("credit_notes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    reason: Mapped[str | None] = MappedColumn(String(1000))
    returned_at: Mapped[datetime] = MappedColumn(
        DateTime, default=datetime.utcnow, nullable=False
    )
    amount_untaxed: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    tax_amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    amount_total: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)

    delivery: Mapped["DeliveryNote"] = relationship(
        "DeliveryNote", back_populates="returns"
    )
    credit_note: Mapped["CreditNote | None"] = relationship(
        CreditNote, lazy="selectin"
    )
    lines: Mapped[list["DeliveryReturnLine"]] = relationship(
        "DeliveryReturnLine", back_populates="return_",
        cascade="all, delete-orphan", lazy="selectin", order_by="DeliveryReturnLine.id",
    )

    @property
    def credit_note_reference(self) -> str | None:
        return self.credit_note.reference if self.credit_note else None

    def __repr__(self) -> str:
        return f"<DeliveryReturn delivery={self.delivery_id} total={self.amount_total}>"


class DeliveryReturnLine(Base, TenantMixin, AgencyMixin):
    """Ligne d'un retour de marchandise (quantité reprise et valorisation)."""

    return_id: Mapped[int] = MappedColumn(
        ForeignKey("delivery_returns.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    delivery_line_id: Mapped[int] = MappedColumn(
        ForeignKey("delivery_lines.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quantity: Mapped[float] = MappedColumn(Numeric(14, 4), nullable=False)
    unit_price: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    tax_rate: Mapped[float] = MappedColumn(Numeric(6, 4), default=0)
    amount_untaxed: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)
    tax_amount: Mapped[float] = MappedColumn(Numeric(14, 4), default=0)

    return_: Mapped["DeliveryReturn"] = relationship(
        "DeliveryReturn", back_populates="lines"
    )
    delivery_line: Mapped["DeliveryLine"] = relationship(
        "DeliveryLine", back_populates="return_lines"
    )
