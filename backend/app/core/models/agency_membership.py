"""
Modèle d'affectation Utilisateur ↔ Établissement.

Un utilisateur appartient à une entreprise et peut travailler dans **un ou
plusieurs** établissements de cette entreprise. Cette table porte les
affectations ; ``users.agency_id`` reste l'établissement *principal*
(historique) et sert de valeur par défaut à la première connexion.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, Integer
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import Base


class UserAgency(Base):
    """Affectation d'un utilisateur à un établissement (N-N)."""

    __tablename__ = "user_agencies"

    user_id: Mapped[int] = MappedColumn(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    agency_id: Mapped[int] = MappedColumn(
        Integer,
        ForeignKey("agencies.id", ondelete="CASCADE"),
        primary_key=True,
    )
    #: Établissement proposé par défaut à la connexion.
    is_default: Mapped[bool] = MappedColumn(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = MappedColumn(
        default=datetime.utcnow, nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="agency_links")
    agency: Mapped["Agency"] = relationship("Agency", back_populates="user_links")

    def __repr__(self) -> str:
        return f"<UserAgency user={self.user_id} agency={self.agency_id}>"
