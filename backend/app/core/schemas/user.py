"""Schémas pour les utilisateurs."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.core.schemas.agency import AgencySummary
from app.core.schemas.company import AgencyRead
from app.core.schemas.role import RoleRead


# ------------------------------------------------------------------ #
# User
# ------------------------------------------------------------------ #
class UserBase(BaseModel):
    email: EmailStr
    phone: str | None = None
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    is_active: bool = True
    is_verified: bool = False


class UserCreate(UserBase):
    #: Facultatif : sans mot de passe, le serveur en génère un et l'affiche une
    #: seule fois dans la réponse (`UserAdminCreated.generated_password`), avec
    #: changement imposé à la première connexion (Q-14).
    password: str | None = Field(default=None, min_length=8, max_length=128)
    company_id: int
    agency_id: int | None = None
    #: Établissements auxquels l'utilisateur est affecté (multi-succursale).
    agency_ids: list[int] = Field(default_factory=list)
    role_ids: list[int] = Field(default_factory=list)


class UserUpdate(BaseModel):
    email: EmailStr | None = None
    phone: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    password: str | None = None
    is_active: bool | None = None
    is_verified: bool | None = None
    agency_id: int | None = None
    #: Remplace la liste des affectations si fournie.
    agency_ids: list[int] | None = None
    role_ids: list[int] | None = None


class UserRead(UserBase):
    id: int
    company_id: int
    agency_id: int | None = None
    #: Code de deux caractères porté par les devis établis sans internet.
    short_code: str | None = None
    is_superuser: bool
    #: Mot de passe initial communiqué par un administrateur : le changement est
    #: imposé avant d'ouvrir le moindre écran (Q-14).
    must_change_password: bool = False
    #: Dernière connexion réussie (`None` = jamais connecté).
    last_login_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class UserReadWithRoles(UserRead):
    """Utilisateur avec ses rôles, permissions et périmètre d'établissements."""

    roles: list[RoleRead] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    #: Établissement actif (issu du jeton) et ses informations.
    agency: AgencyRead | None = None
    #: Établissements autorisés pour cet utilisateur.
    agencies: list[AgencySummary] = Field(default_factory=list)
    #: ``True`` tant que le choix d'établissement n'a pas été effectué.
    requires_agency_selection: bool = False


# ------------------------------------------------------------------ #
# Console d'administration — comptes
# ------------------------------------------------------------------ #
class RoleBrief(BaseModel):
    """Rôle réduit à ce qu'affiche une liste de comptes."""

    id: int
    name: str
    code: str
    is_system: bool = False

    model_config = {"from_attributes": True}


class UserAdminRead(UserRead):
    """
    Compte enrichi pour la console.

    Les rôles et l'établissement principal sont **déjà chargés** côté service :
    la console n'a jamais à déclencher une requête par ligne.
    """

    roles: list[RoleBrief] = Field(default_factory=list)
    agency_name: str | None = None
    #: Établissements affectés (table `user_agencies`), établissement principal inclus.
    agency_ids: list[int] = Field(default_factory=list)


class UserAdminDetail(UserAdminRead):
    """Fiche compte : ajoute ce qui empêche une suppression."""

    #: Des actions ou des modifications sont journalisées pour ce compte : la
    #: suppression physique est refusée, seule la suspension reste possible (Q-06).
    has_history: bool = False


class UserAdminCreated(UserAdminDetail):
    """Création d'un compte : le mot de passe généré n'est montré qu'ici."""

    generated_password: str | None = Field(
        default=None,
        description=(
            "Mot de passe généré, affiché une seule fois. Null lorsque "
            "l'appelant a fourni lui-même le mot de passe."
        ),
    )


class UserRolesPayload(BaseModel):
    """Remplacement atomique des rôles d'un compte."""

    role_ids: list[int] = Field(default_factory=list)


class UserAgenciesPayload(BaseModel):
    """Remplacement atomique des affectations aux établissements."""

    agency_ids: list[int] = Field(default_factory=list)
    #: Établissement présélectionné à la connexion ; doit figurer dans `agency_ids`.
    default_agency_id: int | None = None


class PasswordResetPayload(BaseModel):
    """Nouveau mot de passe ; généré par le serveur s'il est absent."""

    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserIdentityPayload(BaseModel):
    """Identité d'un compte : seuls ces champs sont modifiables ici."""

    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    #: Code utilisateur ; vide ou absent : inchangé.
    short_code: str | None = Field(default=None, max_length=2)
