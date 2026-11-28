"""
Journal des relances d'impayés (lot L5).

Une ligne par relance effectivement adressée à un client, quelle que soit son
origine : envoi automatique (e-mail, WhatsApp) ou marquage manuel depuis la
file d'actions.

La contrainte d'unicité ``(invoice_id, level, sent_on)`` est le garde-fou
d'idempotence : si la tâche planifiée est rejouée le même jour (relance
manuelle d'un opérateur, redémarrage du worker), une seule ligne est écrite et
le client ne reçoit pas deux fois la même relance.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, MappedColumn

from app.core.database import Base, TenantMixin


class DunningEvent(Base, TenantMixin):
    """Relance d'une facture échue pour un palier donné."""

    __tablename__ = "dunning_events"
    __table_args__ = (
        UniqueConstraint("invoice_id", "level", "sent_on", name="uq_dunning_event"),
    )

    invoice_id: Mapped[int] = MappedColumn(
        ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True
    )

    #: Palier en jours après échéance (3, 7, 15…), pas un niveau de sévérité.
    level: Mapped[int] = MappedColumn(Integer, nullable=False)

    sent_on: Mapped[date] = MappedColumn(Date, nullable=False, index=True)

    #: ``queue`` (marquage manuel), ``email`` ou ``whatsapp``.
    channel: Mapped[str] = MappedColumn(String(20), default="queue", nullable=False)

    #: Envoi effectif correspondant (lot L3), s'il y en a eu un.
    delivery_id: Mapped[int | None] = MappedColumn(
        ForeignKey("document_deliveries.id", ondelete="SET NULL")
    )

    note: Mapped[str | None] = MappedColumn(String(255))

    #: Auteur du marquage en mode « file d'actions ».
    created_by_id: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id", ondelete="SET NULL")
    )
