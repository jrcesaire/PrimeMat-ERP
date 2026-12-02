"""
Schémas du multi-établissement.

- ``AgencySummary``      : carte de choix affichée après connexion
- ``AgencySelectRequest`` : choix / changement d'établissement
- ``AgencyUsersPayload`` : affectation d'utilisateurs à un établissement
- ``GroupAdminPayload``  : délégation du droit « administre tous les
  établissements » (réservée au superadministrateur)
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class AgencySummary(BaseModel):
    """Vue minimale d'un établissement, pour l'écran de sélection."""

    id: int
    name: str
    code: str | None = None
    short_code: str | None = None
    is_headquarters: bool = False
    is_active: bool = True
    #: Ville extraite de ``address`` (commodité d'affichage).
    city: str | None = None
    #: L'utilisateur administre-t-il tous les établissements ?
    can_admin: bool = False

    model_config = {"from_attributes": True}


class AgencySelectRequest(BaseModel):
    """Choix de l'établissement à administrer / utiliser."""

    agency_id: int = Field(..., gt=0)


class AgencyUsersPayload(BaseModel):
    """Affectation d'un lot d'utilisateurs à un établissement."""

    user_ids: list[int] = Field(default_factory=list)


class GroupRolePayload(BaseModel):
    """Attribution d'un rôle de portée groupe à un utilisateur (D-02, D-09).

    Le droit est porté par le RBAC : `group_admin` donne `agency:admin_all`,
    `group_auditor` donne `agency:view_all` (lecture seule). `None` = ne pas
    toucher à ce rôle.
    """

    user_id: int = Field(..., gt=0)
    group_admin: bool | None = Field(
        default=None, description="Rôle « Administrateur groupe »"
    )
    group_auditor: bool | None = Field(
        default=None, description="Rôle « Auditeur groupe » (lecture seule)"
    )


class AgencyMemberRead(BaseModel):
    """Utilisateur affecté, avec ses rôles de portée groupe."""

    id: int
    email: str
    first_name: str
    last_name: str
    is_active: bool = True
    is_superuser: bool = False
    agency_id: int | None = None
    group_admin: bool = False
    group_auditor: bool = False

    model_config = {"from_attributes": True}
