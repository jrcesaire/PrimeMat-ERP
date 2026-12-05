"""
Endpoints des rôles et des permissions.

**Ordre de déclaration.** `GET /permissions` et `POST /permissions` sont déclarés
**avant** `GET /{role_id}` : sinon FastAPI fait capturer `/permissions` par la
route dynamique (`role_id: int`) et répond `422`. C'est le correctif **C-1** — la
console ne pouvait pas charger le catalogue de permissions.

Autres contrats :

- `GET /` renvoie un rôle enrichi de deux compteurs (permissions, comptes) ;
- `PUT /{id}` applique réellement `permission_ids` (**C-2**) ;
- `POST /{id}/duplicate` est la seule façon d'adapter un rôle système (Q-09) ;
- `DELETE /{id}` refuse un rôle système (`400`) ou porté par un compte (`409`).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.dependencies.permissions import require_permission
from app.core.models.role import Permission
from app.core.models.user import User
from app.core.schemas.role import (
    PermissionBrief,
    PermissionCreate,
    PermissionRead,
    RoleCreate,
    RoleDetail,
    RoleDuplicate,
    RoleSummary,
    RoleUpdate,
)
from app.core.services.role_service import RoleError, RoleService

router = APIRouter()


def _http_error(exc: RoleError) -> HTTPException:
    """Traduit une erreur du service en réponse HTTP stable (`detail.code`)."""
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": str(exc)},
    )


# ------------------------------------------------------------------ #
# Rôles
# ------------------------------------------------------------------ #
@router.get("/", response_model=list[RoleSummary])
async def list_roles(
    session: SessionDep,
    current_user: User = Depends(require_permission("role", "view")),
):
    """Rôles de l'entreprise, avec le nombre de permissions et de comptes."""
    return await RoleService(session, current_user).list_roles()


@router.post("/", response_model=RoleDetail, status_code=status.HTTP_201_CREATED)
async def create_role(
    session: SessionDep,
    body: RoleCreate,
    request: Request,
    current_user: User = Depends(require_permission("role", "create")),
):
    """Crée un rôle personnalisé (jamais un rôle système)."""
    try:
        return await RoleService(session, current_user, request).create(body)
    except RoleError as exc:
        raise _http_error(exc) from exc


# ------------------------------------------------------------------ #
# Catalogue de permissions — DOIT précéder /{role_id} (C-1)
# ------------------------------------------------------------------ #
@router.get("/permissions", response_model=list[PermissionBrief])
async def list_permissions(
    session: SessionDep,
    current_user: User = Depends(require_permission("role", "view")),
):
    """Catalogue des permissions disponibles pour composer un rôle."""
    return await RoleService(session, current_user).catalog()


@router.post("/permissions", response_model=PermissionRead)
async def create_permission(
    session: SessionDep,
    body: PermissionCreate,
    current_user: User = Depends(require_permission("permission", "create")),
):
    """Crée une permission (extension du référentiel, cas rare et tracé)."""
    existing = (
        (
            await session.execute(
                select(Permission).where(
                    Permission.resource == body.resource,
                    Permission.action == body.action,
                    Permission.company_id == current_user.company_id,
                )
            )
        )
        .scalars()
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "permission_exists",
                "message": f"La permission {body.resource}:{body.action} existe déjà.",
            },
        )

    permission = Permission(
        resource=body.resource,
        action=body.action,
        description=body.description,
        company_id=current_user.company_id,
    )
    session.add(permission)
    await session.commit()
    await session.refresh(permission)
    return permission


# ------------------------------------------------------------------ #
# Un rôle
# ------------------------------------------------------------------ #
@router.get("/{role_id}", response_model=RoleDetail)
async def get_role(
    session: SessionDep,
    role_id: int,
    current_user: User = Depends(require_permission("role", "view")),
):
    """Fiche d'un rôle et ses permissions réelles."""
    try:
        return await RoleService(session, current_user).detail(role_id)
    except RoleError as exc:
        raise _http_error(exc) from exc


@router.put("/{role_id}", response_model=RoleDetail)
async def update_role(
    session: SessionDep,
    role_id: int,
    body: RoleUpdate,
    request: Request,
    current_user: User = Depends(require_permission("role", "edit")),
):
    """Met à jour un rôle personnalisé, permissions comprises (C-2)."""
    try:
        return await RoleService(session, current_user, request).update(role_id, body)
    except RoleError as exc:
        raise _http_error(exc) from exc


@router.post("/{role_id}/duplicate", response_model=RoleDetail, status_code=201)
async def duplicate_role(
    session: SessionDep,
    role_id: int,
    body: RoleDuplicate,
    request: Request,
    current_user: User = Depends(require_permission("role", "create")),
):
    """Duplique un rôle (système inclus) en rôle personnalisé (Q-09)."""
    try:
        return await RoleService(session, current_user, request).duplicate(
            role_id, body
        )
    except RoleError as exc:
        raise _http_error(exc) from exc


@router.delete("/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_role(
    session: SessionDep,
    role_id: int,
    request: Request,
    current_user: User = Depends(require_permission("role", "delete")),
):
    """Supprime un rôle personnalisé non porté par un compte."""
    try:
        await RoleService(session, current_user, request).delete(role_id)
    except RoleError as exc:
        raise _http_error(exc) from exc

