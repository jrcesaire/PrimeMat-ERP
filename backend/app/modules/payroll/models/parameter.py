"""Jeux de paramètres de paie versionnés.

Les taux, plafonds, barèmes, seuils et échéances sont des **données**. Un jeu
(``PayrollParameterSet``) est daté, versionné et activable ; ses valeurs sont
portées par des lignes ``PayrollParameter``.

Le moteur de calcul ne doit jamais lire une constante métier : il reçoit le
dictionnaire de valeurs du jeu actif à la date du bulletin. Les bulletins
conservent ``parameter_set_id`` pour rester reproductibles après un changement
de taux.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import Base, TenantMixin


class PayrollParameterSet(Base, TenantMixin):
    """Version datée d'un jeu de paramètres de paie."""

    name: Mapped[str] = MappedColumn(String(160), nullable=False)
    code: Mapped[str] = MappedColumn(String(40), nullable=False, index=True)
    country: Mapped[str] = MappedColumn(String(2), default="CI", nullable=False)
    version: Mapped[int] = MappedColumn(Integer, default=1, nullable=False)
    status: Mapped[str] = MappedColumn(
        String(20), default="draft", nullable=False, index=True
    )
    effective_from: Mapped[date] = MappedColumn(Date, nullable=False)
    effective_to: Mapped[date | None] = MappedColumn(Date, nullable=True)
    source: Mapped[str | None] = MappedColumn(String(500))
    notes: Mapped[str | None] = MappedColumn(Text)
    is_default: Mapped[bool] = MappedColumn(Boolean, default=False, nullable=False)
    activated_at: Mapped[datetime | None] = MappedColumn(DateTime, nullable=True)

    parameters: Mapped[list["PayrollParameter"]] = relationship(
        "PayrollParameter",
        back_populates="parameter_set",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="PayrollParameter.sort_order, PayrollParameter.id",
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id", "code", "version", name="uq_payroll_parameter_set_version"
        ),
    )

    def __repr__(self) -> str:
        return f"<PayrollParameterSet {self.code} v{self.version} [{self.status}]>"


class PayrollParameter(Base, TenantMixin):
    """Valeur unitaire d'un jeu de paramètres.

    ``value_type`` détermine la colonne lue :

    - ``amount`` / ``percent`` / ``integer`` / ``boolean`` → ``value_numeric`` ;
    - ``text`` → ``value_text`` ;
    - ``json`` → ``value_json`` (barèmes, échéanciers, comptes).
    """

    parameter_set_id: Mapped[int] = MappedColumn(
        ForeignKey("payroll_parameter_sets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = MappedColumn(String(80), nullable=False, index=True)
    label: Mapped[str] = MappedColumn(String(200), nullable=False)
    category: Mapped[str] = MappedColumn(String(40), default="general", nullable=False)
    value_type: Mapped[str] = MappedColumn(String(20), default="amount", nullable=False)
    value_numeric: Mapped[float | None] = MappedColumn(Numeric(18, 6), nullable=True)
    value_text: Mapped[str | None] = MappedColumn(String(500), nullable=True)
    value_json: Mapped[Any | None] = MappedColumn(JSON, nullable=True)
    unit: Mapped[str | None] = MappedColumn(String(30))
    legal_reference: Mapped[str | None] = MappedColumn(String(300))
    sort_order: Mapped[int] = MappedColumn(Integer, default=100, nullable=False)
    is_required: Mapped[bool] = MappedColumn(Boolean, default=False, nullable=False)
    is_editable: Mapped[bool] = MappedColumn(Boolean, default=True, nullable=False)

    parameter_set: Mapped["PayrollParameterSet"] = relationship(
        "PayrollParameterSet", back_populates="parameters"
    )

    __table_args__ = (
        UniqueConstraint(
            "company_id", "parameter_set_id", "code", name="uq_payroll_parameter_code"
        ),
    )

    def __repr__(self) -> str:
        return f"<PayrollParameter {self.code}={self.value_numeric or self.value_json}>"
