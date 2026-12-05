"""Schémas pour l'authentification — JWT, login, refresh."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.schemas.agency import AgencySummary


class LoginRequest(BaseModel):
    """Payload pour la connexion."""

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1)
    company_code: str | None = Field(
        default=None,
        description="Code d'entreprise (requis si multi-entreprise)",
    )


class RefreshRequest(BaseModel):
    """Payload pour rafraîchir le token."""

    refresh_token: str


class ChangePasswordRequest(BaseModel):
    """Changement de mot de passe par l'utilisateur lui-même.

    Le mot de passe **actuel** est exigé même lorsque le changement est imposé :
    sans lui, un jeton volé (ou une session laissée ouverte) suffirait à prendre
    le compte. C'est le seul contrôle qui distingue le titulaire d'un porteur de
    jeton.
    """

    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class Token(BaseModel):
    """Token JWT retourné après authentification.

    Les trois derniers champs décrivent le **périmètre établissement** : ils
    sont renseignés à la connexion et au changement d'établissement, et ignorés
    par les clients qui ne les connaissent pas.
    """

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # secondes

    #: Établissement actif porté par le jeton (``None`` = aucun/choix en attente).
    agency_id: int | None = None
    #: ``True`` tant que l'utilisateur doit choisir son établissement.
    requires_agency_selection: bool = False
    #: Établissements autorisés pour cet utilisateur.
    agencies: list[AgencySummary] = Field(default_factory=list)


class TokenPayload(BaseModel):
    """Payload décodé d'un JWT."""

    sub: str | None = None
    company_id: int | None = None
    agency_id: int | None = None
    pending_agency: bool = False
    scopes: list[str] = []
    exp: int | None = None
    iat: int | None = None
    type: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
