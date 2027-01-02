"""Registre des codes utilisateur attribués (numérotation hors ligne)."""
from __future__ import annotations

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, MappedColumn

from app.core.database import Base, TenantMixin


class UserCode(Base, TenantMixin):
    """Code de deux caractères donné un jour à un compte.

    Un code figure dans des numéros de documents : il n'est jamais redonné à
    quelqu'un d'autre, même après un changement de code ou la suppression du
    compte (``user_id`` devient alors nul et la ligne reste).
    """

    __table_args__ = (
        UniqueConstraint("company_id", "code", name="uq_user_code_company_code"),
    )

    code: Mapped[str] = MappedColumn(String(2), nullable=False)
    user_id: Mapped[int | None] = MappedColumn(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    def __repr__(self) -> str:
        return f"<UserCode {self.code}>"
