"""
Schémas de la console d'administration.

Deux principes, dictés par la conception de l'interface :

1. **Aucun indicateur n'est calculé côté client.** Les écrans affichent ce que
   le serveur renvoie ; une liste ne s'additionne jamais dans le navigateur.
2. **Chaque chiffre porte sa base de comparaison**, sinon il ne dit rien
   (« comparé à quoi ? »). Les périodes de référence sont explicites dans les
   noms de champs (``*_last_30_days`` / ``*_previous_30_days``…).

Les indicateurs liés à la disponibilité du catalogue par établissement
arrivent avec la table ``product_agencies`` (phase 6) : ils ne sont pas
annoncés ici avant d'exister.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AdminAccounts(BaseModel):
    """Population des comptes de l'entreprise administrée."""

    total: int = Field(..., description="Comptes existants, tous statuts")
    active: int = Field(..., description="Comptes autorisés à se connecter")
    suspended: int = Field(..., description="Comptes révoqués ou désactivés")
    without_role: int = Field(..., description="Comptes sans aucun rôle : accès vide")
    never_connected: int = Field(
        ..., description="Comptes jamais connectés depuis leur création"
    )
    created_last_30_days: int = Field(..., description="Comptes créés sur 30 jours")
    created_previous_30_days: int = Field(
        ..., description="Comptes créés sur les 30 jours précédents (comparaison)"
    )


class AdminEstablishments(BaseModel):
    """État des établissements (succursales)."""

    total: int
    active: int = Field(..., description="Établissements proposés à la connexion")
    archived: int = Field(..., description="Établissements archivés (historique conservé)")
    without_user: int = Field(
        ..., description="Établissements sans aucun compte affecté"
    )


class AdminRoles(BaseModel):
    """Rôles disponibles."""

    total: int
    custom: int = Field(..., description="Rôles personnalisés (non système)")
    in_use: int = Field(..., description="Rôles portés par au moins un compte")


class AdminSessions(BaseModel):
    """Révocations d'accès : la contrepartie de « couper un accès »."""

    revoked_last_7_days: int
    revoked_previous_7_days: int = Field(
        ..., description="Même compteur sur les 7 jours précédents (comparaison)"
    )


class AdminProducts(BaseModel):
    """Disponibilité du catalogue par établissement (phase 6 → 7).

    Compteurs fournis par le module catalogue : le Core ne lit pas sa table, il
    reçoit la valeur et la met en forme avec les autres indicateurs.
    """

    disabled: int = Field(
        ..., description="Couples (produit, établissement) retirés de la vente"
    )
    agencies_affected: int = Field(
        ..., description="Établissements concernés par au moins un retrait"
    )
    catalogue_total: int = Field(
        ..., description="Produits au catalogue (base de comparaison)"
    )


class AdminAttentionItem(BaseModel):
    """Anomalie actionnable affichée sur l'accueil.

    ``href`` pointe la liste déjà filtrée : le lecteur n'a pas à retrouver
    lui-même les lignes concernées.
    """

    key: str
    label: str
    count: int
    href: str
    severity: Literal["warning", "info"] = "warning"


class AdminOverview(BaseModel):
    """Charge utile de l'accueil de la console."""

    generated_at: datetime
    scope_company_id: int | None = Field(
        None, description="Entreprise administrée (None = toutes, superutilisateur)"
    )
    accounts: AdminAccounts
    establishments: AdminEstablishments
    roles: AdminRoles
    sessions: AdminSessions
    #: ``None`` si le module catalogue n'est pas chargé (installation partielle).
    products: AdminProducts | None = None
    attention: list[AdminAttentionItem] = Field(default_factory=list)


class AdminAuditItem(BaseModel):
    """Ligne du journal d'administration."""

    id: int
    created_at: datetime
    action: str
    entity_type: str
    entity_id: int | None = None
    user_id: int | None = None
    user_email: str | None = None
    ip_address: str | None = None

    model_config = {"from_attributes": True}


class AdminAuditPage(BaseModel):
    """Page du journal, avec le total **du filtre** (pas de la table)."""

    items: list[AdminAuditItem] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 25
    pages: int = 1


class AdminAuditAction(BaseModel):
    """Action réellement présente dans le journal, avec son volume."""

    action: str
    count: int


#: Alias historique : le flux d'activité de l'accueil utilise le même schéma.
AdminActivityItem = AdminAuditItem
