"""
Journal des envois de documents (lot L3).

Une ligne par tentative d'envoi, quel que soit le canal. Sert à la fois de
preuve d'envoi (qui, quand, à qui, par quel canal) et de source pour les
statuts `Remis` / `Lu` remontés par le webhook WhatsApp.
"""
from __future__ import annotations

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, MappedColumn

from app.core.database import Base, TenantMixin


class DocumentDelivery(Base, TenantMixin):
    """Tentative de diffusion d'un document commercial.

    ``doc_type`` + ``doc_id`` identifient le document (``invoice``,
    ``quote``…) sans clé étrangère : le journal doit survivre à une
    suppression de document et reste interrogeable pour l'audit.
    """

    __tablename__ = "document_deliveries"

    doc_type: Mapped[str] = MappedColumn(String(20), nullable=False, index=True)
    doc_id: Mapped[int] = MappedColumn(Integer, nullable=False, index=True)

    #: ``email`` ou ``whatsapp``.
    channel: Mapped[str] = MappedColumn(String(20), nullable=False)
    #: ``email``, ``free`` (fenêtre WhatsApp ouverte) ou ``template``.
    mode: Mapped[str | None] = MappedColumn(String(20))

    recipient: Mapped[str | None] = MappedColumn(String(200))
    subject: Mapped[str | None] = MappedColumn(String(300))
    message: Mapped[str | None] = MappedColumn(String(2000))

    #: ``queued``, ``sent``, ``delivered``, ``read``, ``failed``, ``manual``.
    status: Mapped[str] = MappedColumn(String(20), default="queued", nullable=False)
    provider: Mapped[str | None] = MappedColumn(String(30))
    #: Référence fournisseur (``wamid`` WhatsApp, identifiant SMTP…).
    provider_ref: Mapped[str | None] = MappedColumn(String(120))
    error: Mapped[str | None] = MappedColumn(String(500))

    #: ``open`` / ``closed`` / ``unknown`` au moment de l'envoi.
    window_state: Mapped[str | None] = MappedColumn(String(20))
    template_name: Mapped[str | None] = MappedColumn(String(100))
