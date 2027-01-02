"""Modèle de devis dessiné par l'entreprise dans l'éditeur."""
from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, MappedColumn

from app.core.database import Base, TenantMixin


class DocumentTemplate(Base, TenantMixin):
    """Mise en page enregistrée depuis l'éditeur.

    ``design`` suit le schéma de ``app.core.documents.design.Design``. ``base``
    est le modèle fourni qui imprime les autres documents (factures, bons…).
    """

    __tablename__ = "document_templates"

    name: Mapped[str] = MappedColumn(String(80), nullable=False)
    base: Mapped[str] = MappedColumn(String(20), nullable=False)
    design: Mapped[dict[str, Any]] = MappedColumn(JSON, nullable=False)
