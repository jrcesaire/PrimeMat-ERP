"""
Service d'administration des rôles (console).

Deux défauts de l'API historique sont corrigés ici, et ils étaient bloquants pour
la console :

- **C-1** — le catalogue `/roles/permissions` était déclaré *après* la route
  `/{role_id}` : FastAPI le faisait capturer par `role_id: int` et répondait `422`.
  Il est désormais déclaré avant ;
- **C-2** — `PUT /roles/{id}` ignorait purement et simplement `permission_ids` :
  on pouvait composer les droits d'un rôle dans l'interface sans que rien ne soit
  enregistré. Le remplacement est maintenant transactionnel.

Règles de fond :

- un rôle **système** (`is_system`) ne se modifie ni ne se supprime : il est
  dupliqué (Q-09). Les endpoints de l'API et du seed en dépendent (codes
  `admin`, `group_admin`…) ;
- un code de rôle est unique **par entreprise** ;
- un rôle porté par au moins un compte ne peut pas être supprimé (`409`).
"""
from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.models.role import Permission, Role, RolePermission
from app.core.models.user import UserRole
from app.core.schemas.role import (
    PermissionBrief,
    RoleCreate,
    RoleDetail,
    RoleDuplicate,
    RoleSummary,
    RoleUpdate,
)
from app.core.services.audit_service import AuditService


class RoleError(Exception):
    """Erreur métier traduite en réponse HTTP stable par le routeur."""

    status_code = 400
    code = "invalid_request"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code:
            self.code = code


class RoleNotFound(RoleError):
    status_code = 404
    code = "role_not_found"


class RoleLocked(RoleError):
    """Rôle système : verrouillé en écriture (Q-09)."""

    status_code = 400
    code = "role_system_locked"


class RoleConflict(RoleError):
    status_code = 409
    code = "role_conflict"


class RoleInvalid(RoleError):
    status_code = 400
    code = "invalid_request"


_LOAD_OPTIONS = (
    selectinload(Role.role_permissions).selectinload(RolePermission.permission),
)


class RoleService:
    """Rôles et permissions vus depuis la console."""

    def __init__(
        self,
        session: AsyncSession,
        actor: Any,
        request: Request | None = None,
    ) -> None:
        self.session = session
        self.actor = actor
        self.request = request

    # ------------------------------------------------------------------ #
    # Chargement et sérialisation
    # ------------------------------------------------------------------ #
    async def load(self, role_id: int) -> Role:
        """Charge un rôle de l'entreprise ; sinon « introuvable »."""
        stmt = (
            select(Role)
            .where(Role.id == role_id, Role.company_id == self.actor.company_id)
            .options(*_LOAD_OPTIONS)
            .execution_options(populate_existing=True)
        )
        role = (await self.session.execute(stmt)).scalars().unique().first()
        if role is None:
            raise RoleNotFound("Rôle introuvable")
        return role

    @staticmethod
    def _brief(permission: Permission) -> PermissionBrief:
        return PermissionBrief(
            id=permission.id,
            resource=permission.resource,
            action=permission.action,
            description=permission.description,
        )

    async def _counts(
        self, role_ids: list[int]
    ) -> tuple[dict[int, int], dict[int, int]]:
        """Deux requêtes agrégées, jamais une par rôle."""
        if not role_ids:
            return {}, {}

        permission_counts = dict(
            (
                await self.session.execute(
                    select(RolePermission.role_id, func.count())
                    .where(RolePermission.role_id.in_(role_ids))
                    .group_by(RolePermission.role_id)
                )
            ).all()
        )
        user_counts = dict(
            (
                await self.session.execute(
                    select(UserRole.role_id, func.count())
                    .where(UserRole.role_id.in_(role_ids))
                    .group_by(UserRole.role_id)
                )
            ).all()
        )
        return (
            {int(key): int(value) for key, value in permission_counts.items()},
            {int(key): int(value) for key, value in user_counts.items()},
        )

    def _summary(
        self, role: Role, permission_count: int, user_count: int
    ) -> RoleSummary:
        return RoleSummary(
            id=role.id,
            name=role.name,
            code=role.code,
            description=role.description,
            is_system=bool(role.is_system),
            is_global=bool(role.is_global),
            is_active=bool(role.is_active),
            company_id=role.company_id,
            created_at=role.created_at,
            updated_at=role.updated_at,
            permission_count=permission_count,
            user_count=user_count,
        )

    async def _detail(self, role: Role) -> RoleDetail:
        permission_counts, user_counts = await self._counts([role.id])
        summary = self._summary(
            role,
            permission_counts.get(role.id, 0),
            user_counts.get(role.id, 0),
        )
        permissions = sorted(
            (
                self._brief(link.permission)
                for link in (role.role_permissions or [])
                if link.permission is not None
            ),
            key=lambda permission: (permission.resource, permission.action),
        )
        return RoleDetail(
            **summary.model_dump(exclude={"permissions"}),
            permissions=permissions,
        )

    # ------------------------------------------------------------------ #
    # Lecture
    # ------------------------------------------------------------------ #
    async def list_roles(self) -> list[RoleSummary]:
        roles = list(
            (
                await self.session.execute(
                    select(Role)
                    .where(Role.company_id == self.actor.company_id)
                    .order_by(Role.is_system.desc(), Role.name.asc())
                )
            )
            .scalars()
            .all()
        )
        permission_counts, user_counts = await self._counts([role.id for role in roles])
        return [
            self._summary(
                role,
                permission_counts.get(role.id, 0),
                user_counts.get(role.id, 0),
            )
            for role in roles
        ]

    async def detail(self, role_id: int) -> RoleDetail:
        return await self._detail(await self.load(role_id))

    async def catalog(self) -> list[PermissionBrief]:
        """Toutes les permissions de l'entreprise, triées par ressource."""
        permissions = list(
            (
                await self.session.execute(
                    select(Permission)
                    .where(Permission.company_id == self.actor.company_id)
                    .order_by(Permission.resource.asc(), Permission.action.asc())
                )
            )
            .scalars()
            .all()
        )
        return [self._brief(permission) for permission in permissions]

    # ------------------------------------------------------------------ #
    # Garde-fous
    # ------------------------------------------------------------------ #
    async def _permissions_or_fail(self, permission_ids: list[int]) -> list[Permission]:
        ids = list(dict.fromkeys(permission_ids))
        if not ids:
            return []
        permissions = list(
            (
                await self.session.execute(
                    select(Permission).where(
                        Permission.id.in_(ids),
                        Permission.company_id == self.actor.company_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        if len(permissions) != len(ids):
            raise RoleInvalid("Permission inconnue ou hors périmètre de l'entreprise")
        return permissions

    async def _assert_code_free(self, code: str, exclude_id: int | None = None) -> None:
        stmt = select(Role.id).where(
            Role.company_id == self.actor.company_id,
            func.lower(Role.code) == code.strip().lower(),
        )
        if exclude_id is not None:
            stmt = stmt.where(Role.id != exclude_id)
        if (await self.session.execute(stmt)).first() is not None:
            raise RoleConflict(
                f"Un rôle porte déjà le code « {code} »", code="role_code_exists"
            )

    async def _audit(
        self,
        action: str,
        role_id: int,
        *,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
    ) -> None:
        await AuditService(self.session).log(
            action=action,
            entity_type="role",
            entity_id=role_id,
            company_id=self.actor.company_id,
            user_id=self.actor.id,
            old_values=old_values,
            new_values=new_values,
            request=self.request,
        )

    # ------------------------------------------------------------------ #
    # Écritures
    # ------------------------------------------------------------------ #
    async def create(self, body: RoleCreate) -> RoleDetail:
        """Crée un rôle personnalisé avec ses permissions.

        `is_system` est **forcé à False** : laisser l'API fabriquer un rôle système
        reviendrait à créer un rôle que plus personne ne pourrait corriger.
        """
        await self._assert_code_free(body.code)
        permissions = await self._permissions_or_fail(body.permission_ids)

        role = Role(
            name=body.name.strip(),
            code=body.code.strip().lower(),
            description=body.description,
            is_system=False,
            is_global=body.is_global,
            is_active=True,
            company_id=self.actor.company_id,
        )
        self.session.add(role)
        await self.session.flush()

        for permission in permissions:
            self.session.add(
                RolePermission(role_id=role.id, permission_id=permission.id)
            )

        await self._audit(
            "role.create",
            role.id,
            new_values={
                "code": role.code,
                "name": role.name,
                "permissions": len(permissions),
            },
        )
        await self.session.commit()
        return await self.detail(role.id)

    async def update(self, role_id: int, body: RoleUpdate) -> RoleDetail:
        """Met à jour un rôle personnalisé, permissions comprises (C-2)."""
        role = await self.load(role_id)
        if role.is_system:
            raise RoleLocked(
                "Un rôle système ne se modifie pas : dupliquez-le pour l'adapter."
            )

        old_codes = sorted(
            link.permission.code
            for link in (role.role_permissions or [])
            if link.permission is not None
        )

        if body.code is not None and body.code.strip().lower() != role.code:
            await self._assert_code_free(body.code, exclude_id=role.id)
            role.code = body.code.strip().lower()
        if body.name is not None:
            role.name = body.name.strip()
        if body.description is not None:
            role.description = body.description
        if body.is_active is not None:
            role.is_active = body.is_active

        new_codes = old_codes
        if body.permission_ids is not None:
            permissions = await self._permissions_or_fail(body.permission_ids)
            # Remplacement transactionnel : aucune permission orpheline ne survit.
            await self.session.execute(
                RolePermission.__table__.delete().where(
                    RolePermission.role_id == role.id
                )
            )
            for permission in permissions:
                self.session.add(
                    RolePermission(role_id=role.id, permission_id=permission.id)
                )
            new_codes = sorted(permission.code for permission in permissions)

        await self._audit(
            "role.update",
            role.id,
            old_values={"permissions": old_codes},
            new_values={
                "name": role.name,
                "code": role.code,
                "permissions": new_codes,
            },
        )
        await self.session.commit()
        return await self.detail(role.id)

    async def duplicate(self, role_id: int, body: RoleDuplicate) -> RoleDetail:
        """Copie un rôle (y compris système) en rôle personnalisable (Q-09)."""
        source = await self.load(role_id)
        await self._assert_code_free(body.code)

        clone = Role(
            name=body.name.strip(),
            code=body.code.strip().lower(),
            description=(
                body.description
                if body.description is not None
                else f"Copie de {source.name}"
            ),
            is_system=False,
            is_global=bool(source.is_global),
            is_active=True,
            company_id=self.actor.company_id,
        )
        self.session.add(clone)
        await self.session.flush()

        permission_ids = [
            link.permission_id
            for link in (source.role_permissions or [])
            if link.permission_id is not None
        ]
        for permission_id in permission_ids:
            self.session.add(
                RolePermission(role_id=clone.id, permission_id=permission_id)
            )

        await self._audit(
            "role.duplicate",
            clone.id,
            new_values={
                "code": clone.code,
                "from_role_id": source.id,
                "from_code": source.code,
                "permissions": len(permission_ids),
            },
        )
        await self.session.commit()
        return await self.detail(clone.id)

    async def delete(self, role_id: int) -> None:
        """Supprime un rôle personnalisé non porté par un compte."""
        role = await self.load(role_id)
        if role.is_system:
            raise RoleLocked("Un rôle système ne se supprime pas.")

        _, user_counts = await self._counts([role.id])
        users = user_counts.get(role.id, 0)
        if users:
            raise RoleConflict(
                f"Ce rôle est porté par {users} compte(s) : retirez-le avant de le "
                "supprimer.",
                code="role_in_use",
            )

        code = role.code
        await self._audit("role.delete", role.id, old_values={"code": code})
        await self.session.delete(role)

        try:
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise RoleConflict(
                "Ce rôle est encore référencé : retirez-le des comptes concernés.",
                code="role_in_use",
            ) from None


