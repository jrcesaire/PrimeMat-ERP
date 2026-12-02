"""Modèle Setting — paramètres configurables."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, MappedColumn, relationship

from app.core.database import Base


class Setting(Base):
    """
    Paramètre clé/valeur configurable.

    - ``key`` : identifiant unique (ex: ``invoice_prefix``)
    - ``value`` : valeur stockée en texte (convertie selon ``type``)
    - ``type`` : ``string``, ``integer``, ``boolean``, ``json``
    - ``is_public`` : visible par les modules métier
    - ``company_id`` : null → paramètre global
    - ``agency_id`` : null → règle de l'entreprise ; renseigné → **surcharge
      propre à un établissement** (D-07)

    Résolution hiérarchique (``SettingService.get``) : la valeur la plus
    spécifique l'emporte — établissement, puis entreprise, puis global.

    L'unicité est garantie sur (company_id, agency_id, key) via
    ``UniqueConstraint``.
    """

    id: Mapped[int] = MappedColumn(Integer, primary_key=True, autoincrement=True)

    company_id: Mapped[int | None] = MappedColumn(
        Integer,
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    #: Établissement porteur d'une surcharge locale (``NULL`` = niveau
    #: entreprise ou global, selon ``company_id``).
    agency_id: Mapped[int | None] = MappedColumn(
        Integer,
        ForeignKey("agencies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    key: Mapped[str] = MappedColumn(String(100), nullable=False, index=True)
    value: Mapped[str] = MappedColumn(Text, nullable=False)
    type: Mapped[str] = MappedColumn(String(20), default="string")
    is_public: Mapped[bool] = MappedColumn(Boolean, default=False)
    description: Mapped[str | None] = MappedColumn(String(500))

    created_at: Mapped[datetime] = MappedColumn(default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = MappedColumn(
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # Relations
    company: Mapped["Company | None"] = relationship("Company", back_populates="settings")

    #: La portée d'un paramètre est **explicite** (D-07) : global, entreprise ou
    #: établissement. L'estampillage automatique de ``agency_id`` à l'écriture
    #: transformerait silencieusement toute règle d'entreprise en surcharge du
    #: site qui l'a saisie — d'où l'exclusion, comme pour le socle (D-06).
    __agency_socle__ = True

    __table_args__ = (
        UniqueConstraint("company_id", "agency_id", "key", name="uq_settings_scope_key"),
    )
