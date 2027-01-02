"""
Service d'authentification.

Gère :
- la connexion (vérification mot de passe, génération de tokens)
- le rafraîchissement de token
- la récupération de l'utilisateur par email
- le **périmètre d'établissements** (choix après connexion, revalidation)
"""
from __future__ import annotations

import logging
from datetime import datetime

from app.core.security import JWTError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.relay import state as relay_state
from app.core.models.company import Agency
from app.core.models.role import Permission, Role, RolePermission
from app.core.models.user import User, UserRole
from app.core.schemas.agency import AgencySummary
from app.core.schemas.auth import Token
from app.core.security import (
    create_access_token,
    create_refresh_token,
    verify_password,
)

logger = logging.getLogger(__name__)


class AgencyForbidden(ValueError):
    """L'établissement demandé n'est pas dans le périmètre de l'utilisateur."""


class AuthService:
    """Service d'authentification — sans dépendance à un module métier."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self._codes: dict[int, set[str]] = {}

    # ------------------------------------------------------------------ #
    # Login / Logout
    # ------------------------------------------------------------------ #
    async def authenticate(self, email: str, password: str) -> User | None:
        """
        Vérifie les identifiants et retourne l'utilisateur si valide.

        Retourne ``None`` si l'email ou le mot de passe est incorrect.
        """
        result = await self.session.execute(
            select(User)
            .options(selectinload(User.company))
            .where(User.email == email)
        )
        user: User | None = result.scalar_one_or_none()

        if not user or not user.is_active:
            return None

        if not verify_password(password, user.password_hash):
            logger.warning("Tentative de connexion échouée pour %s", email)
            return None

        logger.info("Connexion réussie pour %s", email)
        return user

    # ------------------------------------------------------------------ #
    # Périmètre d'établissements
    # ------------------------------------------------------------------ #
    async def permission_codes(self, user: User) -> set[str]:
        """Codes de permission de l'utilisateur (``{"*"}`` pour un superadmin).

        Le droit inter-établissements est porté par le **RBAC** (D-02, D-09) :
        `agency:admin_all` (administrer tous les sites) et `agency:view_all`
        (les consulter). Aucun booléen dédié sur ``users``.

        La requête joint directement les tables d'association : toucher
        ``user.user_roles[].role`` déclencherait un chargement paresseux
        interdit hors session (``MissingGreenlet``).
        """
        if user.is_superuser:
            return {"*"}
        # Le service vit le temps d'une requête : les droits y sont relus une
        # seule fois, alors qu'ils sont consultés trois ou quatre fois.
        if user.id in self._codes:
            return self._codes[user.id]
        result = await self.session.execute(
            select(Permission.resource, Permission.action)
            .join(RolePermission, Permission.id == RolePermission.permission_id)
            .join(Role, Role.id == RolePermission.role_id)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user.id)
        )
        self._codes[user.id] = {
            f"{resource}:{action}" for resource, action in result.fetchall()
        }
        return self._codes[user.id]

    async def is_group_admin(self, user: User) -> bool:
        """L'utilisateur administre-t-il tous les établissements de son entreprise ?"""
        codes = await self.permission_codes(user)
        return bool({"*", "agency:admin_all"} & codes)

    async def sees_all_agencies(self, user: User) -> bool:
        """Voit-il tous les établissements (administration ou audit) ?"""
        codes = await self.permission_codes(user)
        return bool({"*", "agency:admin_all", "agency:view_all"} & codes)

    async def allowed_agencies(self, user: User) -> list[Agency]:
        """
        Établissements que l'utilisateur peut sélectionner.

        - superadmin / `agency:admin_all` / `agency:view_all` : tous les
          établissements actifs de l'entreprise ;
        - autres : ses affectations (``user_agencies``) et son établissement
          principal (``users.agency_id``), par compatibilité ascendante.
        """
        if user.company_id is None:
            return []

        stmt = select(Agency).where(
            Agency.company_id == user.company_id,
            Agency.is_active.is_(True),
            # T-5.3 : un établissement archivé n'est plus proposé à la connexion.
            # Il reste visible dans la console (pour être restauré) et ses pièces
            # restent consultables — mais on ne peut plus y entrer.
            Agency.is_archived.is_(False),
        )
        if relay_state.active():
            # Un poste relais ne sert que sa succursale.
            stmt = stmt.where(Agency.id == relay_state.link.agency_id)

        if not await self.sees_all_agencies(user):
            member_ids = {
                link.agency_id for link in (getattr(user, "agency_links", None) or [])
            }
            if user.agency_id is not None:
                member_ids.add(user.agency_id)
            if not member_ids:
                return []
            stmt = stmt.where(Agency.id.in_(member_ids))

        stmt = stmt.order_by(Agency.is_headquarters.desc(), Agency.name)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    def summarize(
        self, agencies: list[Agency], *, can_admin: bool
    ) -> list[AgencySummary]:
        """Convertit les établissements en vue de sélection."""
        out: list[AgencySummary] = []
        for agency in agencies:
            address = agency.address if isinstance(agency.address, dict) else {}
            city = address.get("city") or address.get("ville") or None
            out.append(
                AgencySummary(
                    id=agency.id,
                    name=agency.name,
                    code=agency.code,
                    is_headquarters=bool(agency.is_headquarters),
                    is_active=bool(agency.is_active),
                    city=city,
                    can_admin=can_admin,
                )
            )
        return out

    async def login_scope(
        self, user: User
    ) -> tuple[int | None, bool, list[Agency]]:
        """
        Détermine le périmètre à la connexion.

        Retour : ``(agency_id, requires_selection, agencies)``.

        - aucun établissement   → ``(None, False, [])`` (mode historique)
        - un seul établissement → sélection automatique
        - plusieurs             → ``(None, True, [...])``, choix obligatoire
        """
        agencies = await self.allowed_agencies(user)
        if not agencies:
            return None, False, []
        if len(agencies) == 1:
            return agencies[0].id, False, agencies
        return None, True, agencies

    async def mark_login(self, user: User) -> None:
        """
        Horodate la connexion réussie (colonne « dernière connexion »).

        Appelé par l'endpoint de connexion **uniquement** : ``get_tokens``
        sert aussi au changement d'établissement et au rafraîchissement, qui
        ne sont pas des connexions.

        Un échec d'horodatage ne doit jamais empêcher une connexion : l'erreur
        est journalisée et le jeton est tout de même émis.
        """
        user.last_login_at = datetime.utcnow()
        try:
            await self.session.commit()
        except SQLAlchemyError:
            await self.session.rollback()
            logger.warning(
                "Horodatage de connexion non enregistré (utilisateur %s)", user.id
            )

    async def resolve_agency_id(self, user: User, claimed: int | None) -> int | None:
        """
        Revalide en base l'établissement porté par un jeton.

        Lève ``AgencyForbidden`` si l'établissement n'est plus autorisé (droit
        retiré, établissement désactivé ou inexistant).
        """
        if claimed is None:
            return None

        if user.is_superuser:
            agency = await self.session.get(Agency, claimed)
            if agency is None:
                raise AgencyForbidden("Établissement introuvable")
            # Un site archivé ou désactivé n'est plus sélectionnable, même pour
            # le superutilisateur : il n'est pas dans `allowed_agencies`.
            if agency.is_archived or not agency.is_active:
                raise AgencyForbidden("Cet établissement n'est plus disponible")
            return claimed

        allowed = await self.allowed_agencies(user)
        if claimed not in {a.id for a in allowed}:
            raise AgencyForbidden("Vous n'êtes plus affecté à cet établissement")
        return claimed

    async def get_tokens(
        self,
        user: User,
        *,
        agency_id: int | None = None,
        pending_agency: bool = False,
        agencies: list[Agency] | None = None,
    ) -> Token:
        """Génère les tokens d'accès et de rafraîchissement pour un périmètre."""
        access_token = create_access_token(
            subject=str(user.id),
            company_id=user.company_id,
            agency_id=agency_id,
            pending_agency=pending_agency,
            token_version=int(getattr(user, "token_version", 1) or 1),
            scopes=[],
        )
        refresh_token = create_refresh_token(
            subject=str(user.id),
            agency_id=agency_id,
            pending_agency=pending_agency,
            token_version=int(getattr(user, "token_version", 1) or 1),
        )

        expires_in = settings.access_token_expire_minutes * 60

        return Token(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=expires_in,
            agency_id=agency_id,
            requires_agency_selection=pending_agency,
            agencies=self.summarize(
                agencies or [], can_admin=await self.is_group_admin(user)
            ),
        )

    # ------------------------------------------------------------------ #
    # Token refresh
    # ------------------------------------------------------------------ #
    async def refresh_access_token(self, refresh_token: str) -> Token:
        """
        Rafraîchit le token d'accès en **conservant** le périmètre.

        L'établissement est revalidé : un droit retiré entre-temps invalide le
        rafraîchissement au lieu de perpétuer l'accès.
        """
        try:
            from app.core.security import decode_refresh_token
            payload = decode_refresh_token(refresh_token)
        except JWTError as exc:
            raise ValueError(f"Refresh token invalide : {exc}") from exc

        user_id = int(payload["sub"])
        result = await self.session.execute(
            select(User).where(User.id == user_id)
        )
        user: User | None = result.scalar_one_or_none()
        if not user or not user.is_active:
            raise ValueError("Utilisateur introuvable ou inactif")

        # D-10 : un jeton émis avant une invalidation (changement de mot de
        # passe, révocation) n'est plus rafraîchissable.
        if int(payload.get("tv") or 0) != int(getattr(user, "token_version", 1) or 1):
            raise ValueError("Session expirée — reconnectez-vous")

        pending = bool(payload.get("pending_agency"))
        claimed = payload.get("agency_id")
        agency_id: int | None = None
        agencies: list[Agency] = []

        if pending:
            agency_id, pending, agencies = await self.login_scope(user)
        else:
            try:
                agency_id = await self.resolve_agency_id(user, claimed)
            except AgencyForbidden as exc:
                raise ValueError(str(exc)) from exc

        return await self.get_tokens(
            user,
            agency_id=agency_id,
            pending_agency=pending,
            agencies=agencies,
        )

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    async def get_user_by_email(self, email: str) -> User | None:
        """Récupère un utilisateur par email."""
        result = await self.session.execute(
            select(User).where(User.email == email)
        )
        return result.scalar_one_or_none()
