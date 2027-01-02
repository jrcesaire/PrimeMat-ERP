"""
Service d'administration des comptes (console).

Il concentre les règles qui ne doivent **jamais** dépendre de l'interface :

- périmètre : un non-superutilisateur ne voit et ne modifie que son entreprise,
  et un compte hors périmètre répond « introuvable » (pas de fuite d'existence) ;
- révocation : `is_active = False` **et** `token_version + 1`, sinon la session
  ouverte survit à la décision ;
- élévation de privilège : seul un superutilisateur attribue un rôle qui porte
  `admin:view` ;
- auto-protection : personne ne retire ses propres droits, ni ne suspend le
  dernier superutilisateur ;
- suppression : refusée dès qu'une trace existe (Q-06) — l'ERP ne perd pas son
  historique.

Chaque écriture produit une entrée `audit_log` : une administration qui ne
laisse pas de trace n'est pas une administration.
"""
from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.models.agency_membership import UserAgency
from app.core.models.audit_log import AuditLog
from app.core.models.company import Agency
from app.core.models.role import Permission, Role, RolePermission
from app.core.models.user import User, UserRole
from app.core.schemas.user import (
    RoleBrief,
    UserAdminCreated,
    UserAdminDetail,
    UserAdminRead,
    UserCreate,
)
from app.core.security import generate_password, hash_password
from app.core.services.audit_service import AuditService
from app.core.services.user_code_service import assign_user_code

#: Permission qui donne l'entrée de la console (Q-02).
ADMIN_PERMISSION = ("admin", "view")

#: Colonnes de tri acceptées (aucune autre : le tri ne vient jamais du client).
SORT_COLUMNS: dict[str, tuple[Any, ...]] = {
    "name": (User.last_name, User.first_name),
    "email": (User.email,),
    "created_at": (User.created_at,),
    "last_login_at": (User.last_login_at,),
}


class AdminUserError(Exception):
    """Erreur métier traduite en réponse HTTP stable par le routeur."""

    status_code = 400
    code = "invalid_request"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code:
            self.code = code


class AdminUserNotFound(AdminUserError):
    status_code = 404
    code = "user_not_found"


class AdminUserForbidden(AdminUserError):
    status_code = 403
    code = "admin_forbidden"


class AdminUserConflict(AdminUserError):
    status_code = 409
    code = "user_has_history"


class AdminUserEmailTaken(AdminUserError):
    status_code = 409
    code = "user_email_exists"


class AdminUserInvalid(AdminUserError):
    status_code = 400
    code = "invalid_request"


_LOAD_OPTIONS = (
    selectinload(User.user_roles).selectinload(UserRole.role),
    selectinload(User.agency),
    selectinload(User.agency_links),
)


class AdminUserService:
    """Gestion des comptes depuis la console d'administration."""

    def __init__(
        self,
        session: AsyncSession,
        actor: User,
        request: Request | None = None,
    ) -> None:
        self.session = session
        self.actor = actor
        self.request = request

    # ------------------------------------------------------------------ #
    # Périmètre et chargement
    # ------------------------------------------------------------------ #
    def _scope(self) -> list[Any]:
        if self.actor.is_superuser:
            return []
        return [User.company_id == self.actor.company_id]

    async def load(self, user_id: int) -> User:
        """Charge un compte du périmètre ; hors périmètre ⇒ « introuvable ».

        `populate_existing` est indispensable : après une écriture, le compte est
        déjà dans la session avec ses **anciennes** relations. Sans cette option,
        la nouvelle requête renverrait l'état périmé (rôles d'avant l'affectation,
        par exemple) et l'écran afficherait un résultat faux.
        """
        stmt = (
            select(User)
            .where(User.id == user_id, *self._scope())
            .options(*_LOAD_OPTIONS)
            .execution_options(populate_existing=True)
        )
        user = (await self.session.execute(stmt)).scalars().unique().first()
        if user is None:
            raise AdminUserNotFound("Compte introuvable")
        return user

    # ------------------------------------------------------------------ #
    # Sérialisation
    # ------------------------------------------------------------------ #
    @staticmethod
    def _roles_of(user: User) -> list[RoleBrief]:
        roles = [
            RoleBrief(
                id=link.role.id,
                name=link.role.name,
                code=link.role.code,
                is_system=bool(link.role.is_system),
            )
            for link in (user.user_roles or [])
            if link.role is not None
        ]
        return sorted(roles, key=lambda role: role.name.lower())

    @staticmethod
    def _agency_ids_of(user: User) -> list[int]:
        ids = {link.agency_id for link in (user.agency_links or [])}
        if user.agency_id:
            ids.add(user.agency_id)
        return sorted(ids)

    def _read(self, user: User) -> UserAdminRead:
        return UserAdminRead(
            id=user.id,
            email=user.email,
            phone=user.phone,
            first_name=user.first_name,
            last_name=user.last_name,
            is_active=bool(user.is_active),
            is_verified=bool(user.is_verified),
            company_id=user.company_id,
            agency_id=user.agency_id,
            short_code=user.short_code,
            is_superuser=bool(user.is_superuser),
            must_change_password=bool(user.must_change_password),
            created_at=user.created_at,
            updated_at=user.updated_at,
            roles=self._roles_of(user),
            agency_name=user.agency.name if user.agency else None,
            agency_ids=self._agency_ids_of(user),
        )

    async def _detail(self, user: User) -> UserAdminDetail:
        payload = self._read(user).model_dump()
        payload["has_history"] = await self._has_history(user.id)
        return UserAdminDetail(**payload)

    async def _reload(self, user_id: int) -> UserAdminDetail:
        """Recharge après écriture : les relations doivent être à jour."""
        return await self._detail(await self.load(user_id))

    async def detail(self, user_id: int) -> UserAdminDetail:
        """Fiche d'un compte : rôles, établissements et présence d'historique."""
        return await self._reload(user_id)

    async def _has_history(self, user_id: int) -> bool:
        """Le compte a-t-il *agi* ? (une simple modification ne compte pas.)

        Une action réalisée par le compte le rend indissociable de l'historique :
        on suspend alors au lieu de supprimer.
        """
        stmt = select(func.count()).select_from(AuditLog).where(
            AuditLog.user_id == user_id
        )
        return int((await self.session.execute(stmt)).scalar() or 0) > 0

    # ------------------------------------------------------------------ #
    # Journalisation
    # ------------------------------------------------------------------ #
    async def _audit(
        self,
        action: str,
        user_id: int,
        *,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
    ) -> None:
        await AuditService(self.session).log(
            action=action,
            entity_type="user",
            entity_id=user_id,
            company_id=self.actor.company_id,
            user_id=self.actor.id,
            old_values=old_values,
            new_values=new_values,
            request=self.request,
        )

    # ------------------------------------------------------------------ #
    # Liste
    # ------------------------------------------------------------------ #
    async def list_users(
        self,
        *,
        q: str | None = None,
        agency_id: int | None = None,
        role_id: int | None = None,
        is_active: bool | None = None,
        without_role: bool = False,
        never_connected: bool = False,
        sort: str = "name",
        order: str = "asc",
        skip: int = 0,
        limit: int = 100,
    ) -> tuple[list[UserAdminRead], int]:
        """Page de comptes filtrée **côté serveur** (jamais en mémoire)."""
        filters: list[Any] = list(self._scope())

        if q and q.strip():
            like = f"%{q.strip()}%"
            filters.append(
                or_(
                    User.first_name.ilike(like),
                    User.last_name.ilike(like),
                    User.email.ilike(like),
                )
            )
        if agency_id is not None:
            linked = select(UserAgency.user_id).where(
                UserAgency.agency_id == agency_id
            )
            filters.append(or_(User.id.in_(linked), User.agency_id == agency_id))
        if role_id is not None:
            filters.append(
                User.id.in_(
                    select(UserRole.user_id).where(UserRole.role_id == role_id)
                )
            )
        if is_active is not None:
            filters.append(User.is_active.is_(is_active))
        if without_role:
            filters.append(~User.id.in_(select(UserRole.user_id)))
        if never_connected:
            filters.append(User.last_login_at.is_(None))

        total_stmt = select(func.count()).select_from(User).where(*filters)
        total = int((await self.session.execute(total_stmt)).scalar() or 0)

        columns = SORT_COLUMNS.get(sort, SORT_COLUMNS["name"])
        direction = (lambda column: column.desc()) if order == "desc" else (
            lambda column: column.asc()
        )
        stmt = (
            select(User)
            .where(*filters)
            .options(*_LOAD_OPTIONS)
            .order_by(*[direction(column) for column in columns], User.id.asc())
            .offset(skip)
            .limit(limit)
        )
        users = list((await self.session.execute(stmt)).scalars().unique().all())
        return [self._read(user) for user in users], total

    # ------------------------------------------------------------------ #
    # Garde-fous
    # ------------------------------------------------------------------ #
    def _assert_target_manageable(self, target: User) -> None:
        """Un non-superutilisateur ne touche pas à un superutilisateur."""
        if target.is_superuser and not self.actor.is_superuser:
            raise AdminUserForbidden(
                "Un compte superadministrateur ne peut être modifié que par un "
                "superadministrateur."
            )

    async def _roles_or_fail(self, role_ids: list[int], company_id: int) -> list[Role]:
        ids = list(dict.fromkeys(role_ids))
        if not ids:
            return []
        stmt = select(Role).where(Role.id.in_(ids), Role.company_id == company_id)
        roles = list((await self.session.execute(stmt)).scalars().all())
        if len(roles) != len(ids):
            raise AdminUserInvalid("Rôle inconnu ou hors périmètre de l'entreprise")
        return roles

    async def _role_ids_opening_console(self, role_ids: list[int]) -> set[int]:
        """Identifiants des rôles qui portent `admin:view`."""
        if not role_ids:
            return set()
        resource, action = ADMIN_PERMISSION
        stmt = (
            select(RolePermission.role_id)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(
                RolePermission.role_id.in_(role_ids),
                Permission.resource == resource,
                Permission.action == action,
            )
        )
        return {row[0] for row in (await self.session.execute(stmt)).all()}

    async def _assert_can_grant(self, roles: list[Role]) -> None:
        """Élévation de privilège : seul un superutilisateur ouvre la console."""
        if self.actor.is_superuser:
            return
        privileged = await self._role_ids_opening_console([role.id for role in roles])
        if privileged:
            raise AdminUserForbidden(
                "Seul un superadministrateur peut attribuer un rôle qui ouvre la "
                "console d'administration."
            )

    async def _agencies_or_fail(
        self, agency_ids: list[int], company_id: int
    ) -> list[Agency]:
        ids = list(dict.fromkeys(agency_ids))
        if not ids:
            return []
        stmt = select(Agency).where(
            Agency.id.in_(ids), Agency.company_id == company_id
        )
        agencies = list((await self.session.execute(stmt)).scalars().all())
        if len(agencies) != len(ids):
            raise AdminUserInvalid("Établissement inconnu ou hors entreprise")
        archived = [agency.name for agency in agencies if agency.is_archived]
        if archived:
            raise AdminUserInvalid(
                "Établissement archivé : " + ", ".join(archived)
            )
        return agencies

    # ------------------------------------------------------------------ #
    # Écritures
    # ------------------------------------------------------------------ #
    async def create(self, body: UserCreate) -> UserAdminCreated:
        """Crée un compte. Sans mot de passe fourni, il est généré (Q-14)."""
        company_id = body.company_id
        if not self.actor.is_superuser and company_id != self.actor.company_id:
            raise AdminUserForbidden(
                "Vous ne pouvez créer un compte que dans votre propre entreprise."
            )

        existing = (
            await self.session.execute(select(User.id).where(User.email == body.email))
        ).first()
        if existing is not None:
            raise AdminUserEmailTaken(
                f"Un compte existe déjà avec l'adresse {body.email}"
            )

        roles = await self._roles_or_fail(body.role_ids, company_id)
        await self._assert_can_grant(roles)

        agency_ids = list(dict.fromkeys(body.agency_ids or []))
        if body.agency_id and body.agency_id not in agency_ids:
            agency_ids.insert(0, body.agency_id)
        agencies = await self._agencies_or_fail(agency_ids, company_id)

        provided = body.password
        plain = provided or generate_password()

        user = User(
            email=body.email,
            phone=body.phone,
            first_name=body.first_name,
            last_name=body.last_name,
            company_id=company_id,
            agency_id=agency_ids[0] if agency_ids else None,
            password_hash=hash_password(plain),
            is_active=body.is_active,
            is_verified=body.is_verified,
            must_change_password=provided is None,
            created_by=self.actor.id,
        )
        self.session.add(user)
        await self.session.flush()
        await assign_user_code(self.session, user)

        for role in roles:
            self.session.add(UserRole(user_id=user.id, role_id=role.id))
        for index, agency in enumerate(agencies):
            self.session.add(
                UserAgency(
                    user_id=user.id,
                    agency_id=agency.id,
                    is_default=index == 0,
                )
            )

        await self._audit(
            "user.create",
            user.id,
            new_values={
                "email": user.email,
                "roles": sorted(role.code for role in roles),
                "agency_ids": sorted(agency.id for agency in agencies),
            },
        )
        try:
            await self.session.commit()
        except IntegrityError:
            # Course entre deux créations (ou e-mail existant dans une autre
            # entreprise, hors du filtre de périmètre) : on répond 409, jamais 500.
            await self.session.rollback()
            raise AdminUserEmailTaken(
                f"Un compte existe déjà avec l'adresse {body.email}"
            ) from None

        payload = (await self._reload(user.id)).model_dump()
        payload["generated_password"] = plain if provided is None else None
        return UserAdminCreated(**payload)

    async def set_roles(self, user_id: int, role_ids: list[int]) -> UserAdminDetail:
        """Remplace les rôles d'un compte (opération atomique)."""
        target = await self.load(user_id)
        self._assert_target_manageable(target)

        roles = await self._roles_or_fail(role_ids, target.company_id)
        await self._assert_can_grant(roles)

        # Auto-protection : personne ne se retire ses propres droits d'entrée.
        opens_console = await self._role_ids_opening_console([r.id for r in roles])
        if (
            target.id == self.actor.id
            and not self.actor.is_superuser
            and not opens_console
        ):
            raise AdminUserForbidden(
                "Vous ne pouvez pas retirer vos propres droits d'administration."
            )

        old_codes = sorted(role.code for role in self._roles_of(target))

        await self.session.execute(
            UserRole.__table__.delete().where(UserRole.user_id == user_id)
        )
        for role in roles:
            self.session.add(UserRole(user_id=user_id, role_id=role.id))

        await self._audit(
            "user.role_change",
            user_id,
            old_values={"roles": old_codes},
            new_values={"roles": sorted(role.code for role in roles)},
        )
        await self.session.commit()
        return await self._reload(user_id)

    async def update_identity(
        self,
        user_id: int,
        *,
        first_name: str | None = None,
        last_name: str | None = None,
        email: str | None = None,
        phone: str | None = None,
        short_code: str | None = None,
    ) -> UserAdminDetail:
        """Modifie l'identité d'un compte (nom, prénom, e-mail, téléphone, code).

        L'e-mail est unique sur toute la base : un doublon renvoie `409` et non une
        erreur serveur. Aucun autre champ n'est modifiable ici — les rôles, les
        affectations et l'accès ont leurs propres opérations, tracées séparément.
        """
        target = await self.load(user_id)
        self._assert_target_manageable(target)

        old_values = {
            "first_name": target.first_name,
            "last_name": target.last_name,
            "email": target.email,
            "phone": target.phone,
            "short_code": target.short_code,
        }

        new_email = email.strip().lower() if email and email.strip() else None
        if new_email and new_email != target.email:
            existing = (
                await self.session.execute(
                    select(User.id).where(
                        User.email == new_email, User.id != target.id
                    )
                )
            ).first()
            if existing is not None:
                raise AdminUserEmailTaken(
                    f"Un compte existe déjà avec l'adresse {new_email}"
                )

        if first_name and first_name.strip():
            target.first_name = first_name.strip()
        if last_name and last_name.strip():
            target.last_name = last_name.strip()
        if new_email:
            target.email = new_email
        if phone is not None:
            target.phone = phone.strip() or None
        if short_code and short_code.strip().upper() != target.short_code:
            try:
                await assign_user_code(self.session, target, short_code)
            except ValueError as exc:
                await self.session.rollback()
                raise AdminUserInvalid(str(exc)) from None

        new_values = {
            "first_name": target.first_name,
            "last_name": target.last_name,
            "email": target.email,
            "phone": target.phone,
            "short_code": target.short_code,
        }

        await self._audit(
            "user.update",
            user_id,
            old_values=old_values,
            new_values=new_values,
        )
        try:
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise AdminUserEmailTaken(
                "Un compte existe déjà avec cette adresse e-mail"
            ) from None

        return await self._reload(user_id)

    async def set_agencies(
        self,
        user_id: int,
        agency_ids: list[int],
        default_agency_id: int | None = None,
    ) -> UserAdminDetail:
        """Remplace les affectations d'un compte à des établissements."""
        target = await self.load(user_id)
        self._assert_target_manageable(target)

        agencies = await self._agencies_or_fail(agency_ids, target.company_id)
        allowed = {agency.id for agency in agencies}

        resolved_default = default_agency_id
        if resolved_default is not None and resolved_default not in allowed:
            raise AdminUserInvalid(
                "L'établissement par défaut doit faire partie des affectations."
            )
        if resolved_default is None and agencies:
            resolved_default = agencies[0].id

        old_ids = self._agency_ids_of(target)

        await self.session.execute(
            UserAgency.__table__.delete().where(UserAgency.user_id == user_id)
        )
        for agency in agencies:
            self.session.add(
                UserAgency(
                    user_id=user_id,
                    agency_id=agency.id,
                    is_default=agency.id == resolved_default,
                )
            )
        # L'établissement principal historique reste synchronisé (R-11).
        target.agency_id = resolved_default

        await self._audit(
            "user.agency_change",
            user_id,
            old_values={"agency_ids": old_ids},
            new_values={
                "agency_ids": sorted(allowed),
                "default_agency_id": resolved_default,
            },
        )
        await self.session.commit()
        return await self._reload(user_id)

    # ------------------------------------------------------------------ #
    # Accès : révocation, réactivation, mot de passe, suppression
    # ------------------------------------------------------------------ #
    async def revoke(self, user_id: int) -> UserAdminDetail:
        """Coupe l'accès **et** les sessions ouvertes (Q-06, T-3.4)."""
        target = await self.load(user_id)
        self._assert_target_manageable(target)

        if target.id == self.actor.id:
            raise AdminUserForbidden("Vous ne pouvez pas révoquer votre propre accès.")

        if target.is_superuser:
            active_supers = int(
                (
                    await self.session.execute(
                        select(func.count())
                        .select_from(User)
                        .where(
                            User.is_superuser.is_(True),
                            User.is_active.is_(True),
                        )
                    )
                ).scalar()
                or 0
            )
            if active_supers <= 1:
                raise AdminUserConflict(
                    "Impossible de révoquer le dernier superadministrateur actif.",
                    code="last_superuser",
                )

        was_active = bool(target.is_active)
        target.is_active = False
        # Le jeton porte `token_version` : l'incrément invalide toutes les
        # sessions en cours, sans attendre leur expiration.
        target.token_version = int(target.token_version or 1) + 1

        await self._audit(
            "user.revoke",
            user_id,
            old_values={"is_active": was_active},
            new_values={
                "is_active": False,
                "token_version": target.token_version,
            },
        )
        await self.session.commit()
        return await self._reload(user_id)

    async def reactivate(self, user_id: int) -> UserAdminDetail:
        """Rouvre l'accès sans toucher aux sessions (il n'y en a plus)."""
        target = await self.load(user_id)
        self._assert_target_manageable(target)

        was_active = bool(target.is_active)
        target.is_active = True

        await self._audit(
            "user.reactivate",
            user_id,
            old_values={"is_active": was_active},
            new_values={"is_active": True},
        )
        await self.session.commit()
        return await self._reload(user_id)

    async def reset_password(
        self, user_id: int, password: str | None
    ) -> tuple[UserAdminDetail, str | None]:
        """Réinitialise le mot de passe et impose son changement (Q-14).

        Retourne le mot de passe généré s'il n'a pas été fourni : il n'est
        affiché qu'une fois, puis l'utilisateur doit en choisir un autre.
        """
        target = await self.load(user_id)
        self._assert_target_manageable(target)

        plain = password or generate_password()
        target.password_hash = hash_password(plain)
        target.token_version = int(target.token_version or 1) + 1
        target.must_change_password = True

        await self._audit(
            "user.reset_password",
            user_id,
            new_values={
                "token_version": target.token_version,
                "generated": password is None,
            },
        )
        await self.session.commit()
        return await self._reload(user_id), (plain if password is None else None)

    async def delete(self, user_id: int) -> None:
        """Supprime un compte **seulement** s'il n'a laissé aucune trace (Q-06)."""
        target = await self.load(user_id)
        self._assert_target_manageable(target)

        if target.id == self.actor.id:
            raise AdminUserForbidden("Vous ne pouvez pas supprimer votre propre compte.")

        if await self._has_history(user_id):
            raise AdminUserConflict(
                "Ce compte a réalisé des actions journalisées : suspendez-le au "
                "lieu de le supprimer."
            )

        email = target.email
        await self._audit("user.delete", user_id, old_values={"email": email})
        await self.session.delete(target)

        try:
            await self.session.commit()
        except IntegrityError:
            # Filet de sécurité : une pièce métier référence encore le compte.
            await self.session.rollback()
            raise AdminUserConflict(
                "Ce compte est référencé par des pièces existantes : suspendez-le "
                "plutôt que de le supprimer.",
                code="user_referenced",
            ) from None

