"""Modèle User — authentification et identité."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, text
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import Base, TenantMixin


class User(Base, TenantMixin):
    """
    Un utilisateur appartient à une entreprise et éventuellement à une agence.

    - ``is_superuser`` : accès complet à toutes les entreprises
    - ``is_active`` : peut se connecter
    - ``roles`` : rôles attribués (via UserRole)
    """

    email: Mapped[str] = MappedColumn(String(255), unique=True, nullable=False, index=True)
    phone: Mapped[str | None] = MappedColumn(String(50))
    first_name: Mapped[str] = MappedColumn(String(100), nullable=False)
    last_name: Mapped[str] = MappedColumn(String(100), nullable=False)
    password_hash: Mapped[str] = MappedColumn(String(255), nullable=False)

    #: Code de deux caractères, unique dans l'entreprise, porté par les devis
    #: établis sans internet. Attribué par ``user_code_service``.
    short_code: Mapped[str | None] = MappedColumn(String(2), nullable=True)

    is_active: Mapped[bool] = MappedColumn(Boolean, default=True)
    is_superuser: Mapped[bool] = MappedColumn(Boolean, default=False)
    is_verified: Mapped[bool] = MappedColumn(Boolean, default=False)

    #: Version des jetons émis pour ce compte (D-10). Un jeton dont la claim
    #: ``tv`` ne correspond pas est refusé : incrémenter cette valeur invalide
    #: toutes les sessions ouvertes (changement de mot de passe, révocation).
    token_version: Mapped[int] = MappedColumn(
        Integer, nullable=False, default=1, server_default="1"
    )

    #: Dernière connexion réussie — colonne « dernière activité » de la
    #: console d'administration (absente de l'identification d'origine).
    last_login_at: Mapped[datetime | None] = MappedColumn(
        DateTime, nullable=True, default=None
    )

    #: Mot de passe initial communiqué par un administrateur (Q-14) : tant que
    #: ce drapeau est vrai, l'application impose le choix d'un nouveau mot de
    #: passe avant d'ouvrir le moindre écran.
    must_change_password: Mapped[bool] = MappedColumn(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    # Relations
    agency_id: Mapped[int | None] = MappedColumn(
        ForeignKey("agencies.id", ondelete="SET NULL"), nullable=True
    )
    agency: Mapped["Agency | None"] = relationship("Agency", back_populates="users")

    #: Affectations aux établissements (N-N). ``agency_id`` ci-dessus reste
    #: l'établissement principal, présélectionné à la connexion.
    agency_links: Mapped[list["UserAgency"]] = relationship(
        "UserAgency",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    user_roles: Mapped[list["UserRole"]] = relationship(
        "UserRole",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    # On ne redéfinit pas company_id ici car TenantMixin le fournit,
    # mais on a besoin de la relation company -> users
    company: Mapped["Company"] = relationship("Company", back_populates="users")

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def __repr__(self) -> str:
        return f"<User {self.email}>"


class UserRole(Base):
    """Table d'association many-to-many User <-> Role."""

    __tablename__ = "users_roles"

    user_id: Mapped[int] = MappedColumn(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[int] = MappedColumn(
        Integer, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )

    user: Mapped["User"] = relationship("User", back_populates="user_roles")
    role: Mapped["Role"] = relationship("Role", back_populates="user_roles")
