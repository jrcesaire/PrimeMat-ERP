"""
Service de gestion des établissements.

Responsabilités : lister les établissements visibles, vérifier le périmètre,
créer / modifier un établissement, gérer les affectations (``user_agencies``).

Le filtrage par entreprise reste assuré par le listener ORM : un administrateur
d'établissement ne peut pas lire les établissements des autres entreprises,
même en forgeant un identifiant.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models.agency_membership import UserAgency
from app.core.models.company import Agency
from app.core.models.role import Role
from app.core.models.user import User, UserRole
from app.core.schemas.company import AgencyCreate, AgencyUpdate
from app.core.services.auth_service import AuthService

logger = logging.getLogger(__name__)


class AgencyScopeError(PermissionError):
    """Action hors du périmètre d'administration de l'utilisateur."""


class AgencyNotFound(LookupError):
    """Établissement inexistant (ou hors entreprise)."""


class AgencyCodeConflict(ValueError):
    """Code d'établissement déjà utilisé dans l'entreprise."""


class AgencyService:
    """Gestion des établissements et de leurs affectations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------ #
    # Périmètre
    # ------------------------------------------------------------------ #
    async def _is_group_admin(self, user: User) -> bool:
        """Administre-t-il tous les établissements (permission `agency:admin_all`) ?

        Le droit est porté par le RBAC (D-02) : rôle système `group_admin`.
        """
        return await AuthService(self.session).is_group_admin(user)

    async def role_codes(self, user_ids: list[int]) -> dict[int, set[str]]:
        """Codes des rôles portés par chaque utilisateur (une seule requête)."""
        if not user_ids:
            return {}
        rows = await self.session.execute(
            select(UserRole.user_id, Role.code)
            .join(Role, Role.id == UserRole.role_id)
            .where(UserRole.user_id.in_(user_ids))
        )
        codes: dict[int, set[str]] = {}
        for user_id, code in rows.fetchall():
            codes.setdefault(user_id, set()).add(code)
        return codes

    async def list_for_user(self, user: User) -> list[Agency]:
        """Établissements visibles par l'utilisateur."""
        stmt = select(Agency).order_by(
            Agency.is_headquarters.desc(), Agency.name
        )
        if not await self._is_group_admin(user):
            member_ids = {
                link.agency_id for link in (getattr(user, "agency_links", None) or [])
            }
            if user.agency_id is not None:
                member_ids.add(user.agency_id)
            if not member_ids:
                return []
            stmt = stmt.where(Agency.id.in_(member_ids))
        result = await self.session.execute(stmt)
        return list(result.scalars().unique().all())

    async def get_for_user(self, user: User, agency_id: int) -> Agency:
        """Charge un établissement en vérifiant le périmètre."""
        agency = await self.session.get(Agency, agency_id)
        if agency is None:
            raise AgencyNotFound("Établissement introuvable")
        if not await self._is_group_admin(user):
            allowed = {a.id for a in await self.list_for_user(user)}
            if agency.id not in allowed:
                raise AgencyScopeError("Établissement hors de votre périmètre")
        return agency

    def _ensure_company(self, user: User) -> int:
        if user.company_id is None:
            raise AgencyScopeError("Aucune entreprise associée à ce compte")
        return user.company_id

    # ------------------------------------------------------------------ #
    # CRUD
    # ------------------------------------------------------------------ #
    async def create(self, user: User, payload: AgencyCreate) -> Agency:
        """Crée un établissement dans l'entreprise de l'administrateur."""
        if not await self._is_group_admin(user):
            raise AgencyScopeError(
                "Seul un administrateur habilité peut créer un établissement"
            )
        company_id = self._ensure_company(user)

        if payload.code:
            existing = await self.session.execute(
                select(Agency).where(
                    Agency.company_id == company_id,
                    Agency.code == payload.code,
                )
            )
            if existing.scalars().first() is not None:
                raise AgencyCodeConflict(
                    f"Le code {payload.code} est déjà utilisé dans l'entreprise"
                )

        # D-03 : code court de numérotation, unique par entreprise.
        short_code = (payload.short_code or "").strip().upper()
        if len(short_code) != 3:
            raise AgencyCodeConflict(
                "Le code établissement doit contenir exactement 3 caractères"
            )
        clash = await self.session.execute(
            select(Agency).where(
                Agency.company_id == company_id,
                Agency.short_code == short_code,
            )
        )
        if clash.scalars().first() is not None:
            raise AgencyCodeConflict(
                f"Le code établissement {short_code} est déjà utilisé"
            )

        count = await self.session.execute(
            select(Agency).where(Agency.company_id == company_id)
        )
        is_first = count.scalars().first() is None

        data = payload.model_dump()
        data["short_code"] = short_code
        if is_first:
            # Le premier établissement devient naturellement le siège.
            data["is_headquarters"] = True

        agency = Agency(**data, company_id=company_id)
        self.session.add(agency)
        await self.session.flush()

        if agency.is_headquarters:
            await self._demote_other_headquarters(agency)

        await self.session.commit()
        await self.session.refresh(agency)
        logger.info(
            "Établissement %s créé par %s", agency.code or agency.id, user.email
        )
        return agency

    async def update(
        self, user: User, agency_id: int, payload: AgencyUpdate
    ) -> Agency:
        """Met à jour un établissement (mise à jour partielle)."""
        agency = await self.get_for_user(user, agency_id)
        if not await self._is_group_admin(user) and agency.id != getattr(
            user, "agency_id", None
        ):
            raise AgencyScopeError("Vous ne pouvez pas modifier cet établissement")

        data = payload.model_dump(exclude_unset=True)
        if data.get("code"):
            existing = await self.session.execute(
                select(Agency).where(
                    Agency.company_id == agency.company_id,
                    Agency.code == data["code"],
                    Agency.id != agency.id,
                )
            )
            if existing.scalars().first() is not None:
                raise AgencyCodeConflict(
                    f"Le code {data['code']} est déjà utilisé dans l'entreprise"
                )

        if data.get("short_code"):
            normalized = str(data["short_code"]).strip().upper()
            clash = await self.session.execute(
                select(Agency).where(
                    Agency.company_id == agency.company_id,
                    Agency.short_code == normalized,
                    Agency.id != agency.id,
                )
            )
            if clash.scalars().first() is not None:
                raise AgencyCodeConflict(
                    f"Le code établissement {normalized} est déjà utilisé"
                )
            data["short_code"] = normalized

        for field, value in data.items():
            if field == "name" and not value:
                continue
            setattr(agency, field, value)

        if data.get("is_headquarters"):
            await self._demote_other_headquarters(agency)

        await self.session.commit()
        await self.session.refresh(agency)
        return agency

    async def _demote_other_headquarters(self, agency: Agency) -> None:
        """Un seul siège par entreprise."""
        result = await self.session.execute(
            select(Agency).where(
                Agency.company_id == agency.company_id,
                Agency.id != agency.id,
                Agency.is_headquarters.is_(True),
            )
        )
        for other in result.scalars().all():
            other.is_headquarters = False

    # ------------------------------------------------------------------ #
    # Affectations
    # ------------------------------------------------------------------ #
    async def list_users(self, user: User, agency_id: int) -> list[User]:
        """Utilisateurs affectés à un établissement (ou de rattachement principal)."""
        agency = await self.get_for_user(user, agency_id)
        result = await self.session.execute(
            select(User)
            .outerjoin(UserAgency, UserAgency.user_id == User.id)
            .where(User.company_id == agency.company_id)
            .where(
                (UserAgency.agency_id == agency.id)
                | (User.agency_id == agency.id)
            )
            .order_by(User.first_name, User.last_name)
        )
        return list(result.scalars().unique().all())

    async def assign_users(
        self, user: User, agency_id: int, user_ids: list[int]
    ) -> list[User]:
        """Affecte un lot d'utilisateurs à un établissement."""
        agency = await self.get_for_user(user, agency_id)
        if not await self._is_group_admin(user) and agency.id != getattr(
            user, "agency_id", None
        ):
            raise AgencyScopeError("Affectation non autorisée pour cet établissement")

        if not user_ids:
            return []

        result = await self.session.execute(
            select(User).where(
                User.id.in_(user_ids), User.company_id == agency.company_id
            )
        )
        users = list(result.scalars().unique().all())
        unknown = set(user_ids) - {u.id for u in users}
        if unknown:
            raise AgencyNotFound(
                f"Utilisateur(s) hors entreprise : {sorted(unknown)}"
            )

        existing = await self.session.execute(
            select(UserAgency).where(UserAgency.agency_id == agency.id)
        )
        already = {link.user_id for link in existing.scalars().all()}

        for target in users:
            if target.id in already:
                continue
            self.session.add(UserAgency(user_id=target.id, agency_id=agency.id))
            # Établissement principal par défaut s'il n'en a pas encore.
            if getattr(target, "agency_id", None) is None:
                target.agency_id = agency.id

        await self.session.commit()
        logger.info(
            "Utilisateurs %s affectés à l'établissement %s par %s",
            sorted(user_ids), agency.id, user.email,
        )
        return users

    async def remove_user(self, user: User, agency_id: int, user_id: int) -> None:
        """Retire l'affectation d'un utilisateur à un établissement."""
        agency = await self.get_for_user(user, agency_id)
        if not await self._is_group_admin(user) and agency.id != getattr(
            user, "agency_id", None
        ):
            raise AgencyScopeError("Retrait non autorisé pour cet établissement")

        result = await self.session.execute(
            select(UserAgency).where(
                UserAgency.agency_id == agency.id,
                UserAgency.user_id == user_id,
            )
        )
        link = result.scalars().first()
        if link is not None:
            await self.session.delete(link)

        target = await self.session.get(User, user_id)
        if target is not None and target.agency_id == agency.id:
            # L'établissement principal doit rester cohérent : bascule sur
            # l'affectation restante la plus ancienne, sinon aucun.
            remaining = await self.session.execute(
                select(UserAgency)
                .where(UserAgency.user_id == user_id)
                .order_by(UserAgency.created_at)
            )
            others = list(remaining.scalars().all())
            target.agency_id = others[0].agency_id if others else None

        await self.session.commit()

    async def set_group_role(
        self,
        actor: User,
        user_id: int,
        *,
        group_admin: bool | None = None,
        group_auditor: bool | None = None,
    ) -> User:
        """Attribue ou retire un rôle de portée groupe (D-02, D-09).

        Le droit est porté par le RBAC : `group_admin` (permission
        `agency:admin_all`) administre tous les établissements, `group_auditor`
        (`agency:view_all`) les consulte en lecture seule.

        Réservé au superadministrateur : la délégation élargit le périmètre d'un
        autre compte et n'est pas transitive.
        """
        if not actor.is_superuser:
            raise AgencyScopeError(
                "Seul le superadministrateur peut déléguer ces rôles"
            )
        target = await self.session.get(User, user_id)
        if target is None:
            raise AgencyNotFound("Utilisateur introuvable")

        for role_code, enabled in (
            ("group_admin", group_admin),
            ("group_auditor", group_auditor),
        ):
            if enabled is None:
                continue
            await self._set_role(target, role_code, bool(enabled))

        await self.session.commit()
        await self.session.refresh(target)
        logger.warning(
            "Rôles groupe de %s : admin=%s auditeur=%s (par %s)",
            target.email, group_admin, group_auditor, actor.email,
        )
        return target

    async def _set_role(self, target: User, role_code: str, enabled: bool) -> None:
        """Ajoute ou retire un rôle système à un utilisateur (idempotent)."""
        role = (
            await self.session.execute(
                select(Role).where(
                    Role.company_id == target.company_id,
                    Role.code == role_code,
                    Role.is_system.is_(True),
                )
            )
        ).scalars().first()
        if role is None:
            raise AgencyNotFound(f"Rôle système « {role_code} » introuvable")

        existing = (
            await self.session.execute(
                select(UserRole).where(
                    UserRole.user_id == target.id, UserRole.role_id == role.id
                )
            )
        ).scalars().first()

        if enabled and existing is None:
            self.session.add(UserRole(user_id=target.id, role_id=role.id))
        elif not enabled and existing is not None:
            await self.session.delete(existing)
