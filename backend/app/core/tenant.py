"""
Isolation multi-tenant — contexte « entreprise / établissement courants ».

Deux axes d'isolation, appliqués du plus large au plus fin :

1. **Entreprise** (``companies``) — axe historique.
2. **Établissement** (``agencies``) — axe ajouté pour le multi-succursale.

Le contexte est défini par la dépendance d'authentification
(``get_current_user``) à partir de l'utilisateur authentifié et du jeton :

- superadmin         → ``None`` / ``None``  (aucun filtre, voit tout)
- utilisateur simple → son ``company_id`` (source de vérité : la base)
                       + l'établissement actif porté par le jeton

Le listener SQLAlchemy (``database.py``) applique ensuite automatiquement
``WHERE company_id = ?`` puis ``WHERE agency_id IS NULL OR agency_id = ?``
sur les modèles concernés, empêchant toute fuite entre entreprises ou
entre établissements.

Convention d'héritage : une ligne dont ``agency_id`` est ``NULL`` appartient au
**socle hérité** de l'entreprise (tiers, catalogue, plan comptable…) et reste
visible de tous ses établissements.
"""
from __future__ import annotations

from contextvars import ContextVar

_current_company_id: ContextVar[int | None] = ContextVar(
    "current_company_id", default=None
)

_current_agency_id: ContextVar[int | None] = ContextVar(
    "current_agency_id", default=None
)

#: Auteur des actions de la requête : ``(identifiant, nom affiché)``. Le nom est
#: conservé avec chaque trace, qui reste lisible si le compte est supprimé.
_current_actor: ContextVar[tuple[int | None, str | None]] = ContextVar(
    "current_actor", default=(None, None)
)

# Modèles exclus du filtrage automatique :
# - Role / Permission : partagés entre entreprises (rôles système, catalogues
#   de permissions) — les filtrer casserait le RBAC des autres tenants.
TENANT_EXCLUDED_MODELS: frozenset[str] = frozenset({"Permission", "Role"})

# Modèles exclus du **filtrage par établissement** : l'identité (utilisateurs,
# affectations, établissements, entreprise) est déjà bornée par l'entreprise.
# Filtrer ``users`` par ``agency_id`` rendrait un compte invisible dès qu'il
# change d'établissement actif.
#
# ``ProductAgency`` décrit un **couple** (établissement, produit) : la console
# doit pouvoir le lire et le modifier pour l'établissement qu'elle a
# sélectionné, qui n'est pas forcément celui du jeton. Le borner par le contexte
# rendrait la fonctionnalité inutilisable dès qu'on administre un autre site.
#
# ``Relay`` : l'administrateur gère les postes de toutes les succursales.
#
# ``Warehouse.agency_id`` est un **rattachement**, pas une frontière : une
# succursale sans dépôt continue de vendre depuis celui du siège.
AGENCY_EXCLUDED_MODELS: frozenset[str] = frozenset(
    {"User", "UserAgency", "Agency", "Company", "ProductAgency", "Warehouse", "Relay"}
)

# Options d'exécution permettant de lever ponctuellement un filtre.
INCLUDE_ALL_TENANTS = "include_all_tenants"
INCLUDE_ALL_AGENCIES = "include_all_agencies"


def set_current_company(company_id: int | None) -> None:
    """Définit l'entreprise du contexte d'exécution courant."""
    _current_company_id.set(company_id)


def get_current_company() -> int | None:
    """Retourne l'entreprise courante (``None`` = pas de filtrage)."""
    return _current_company_id.get()


def set_current_agency(agency_id: int | None) -> None:
    """Définit l'établissement du contexte d'exécution courant.

    ``None`` désactive le filtrage par établissement : c'est le cas des
    jetons antérieurs à la fonctionnalité, des tâches système et du
    superadministrateur.
    """
    _current_agency_id.set(agency_id)


def get_current_agency() -> int | None:
    """Retourne l'établissement courant (``None`` = pas de filtrage)."""
    return _current_agency_id.get()


def set_current_actor(user_id: int | None, name: str | None) -> None:
    """Définit l'auteur des actions (``None`` + nom : client hors ERP)."""
    _current_actor.set((user_id, name))


def get_current_actor() -> tuple[int | None, str | None]:
    """Auteur courant, ``(None, None)`` pour une tâche du système."""
    return _current_actor.get()


def reset_tenant_context() -> None:
    """Réinitialise les axes et l'auteur (fin de requête, tests, tâches)."""
    _current_actor.set((None, None))
    _current_company_id.set(None)
    _current_agency_id.set(None)
