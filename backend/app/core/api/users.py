"""
Endpoints de gestion des utilisateurs.

- GET    /users         — liste paginée
- POST   /users         — création
- GET    /users/{id}    — détail
- PUT    /users/{id}    — mise à jour
- DELETE /users/{id}    — suppression
- GET    /users/{id}/roles — rôles de l'utilisateur
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.permissions import require_permission
from app.core.models.role import Role
from app.core.models.user import User, UserRole
from app.core.schemas.common import PaginatedResponse
from app.core.schemas.role import RoleRead
from app.core.schemas.user import (
    PasswordResetPayload,
    UserAdminCreated,
    UserAdminDetail,
    UserAdminRead,
    UserAgenciesPayload,
    UserCreate,
    UserIdentityPayload,
    UserRead,
    UserRolesPayload,
    UserUpdate,
)
from app.core.services.admin_user_service import (
    AdminUserError,
    AdminUserService,
)
from app.core.services.user_service import UserService

router = APIRouter()


def _http_error(exc: AdminUserError) -> HTTPException:
    """Traduit une erreur du service en réponse HTTP stable (`detail.code`)."""
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": str(exc)},
    )


@router.get("/", response_model=PaginatedResponse[UserAdminRead])
async def list_users(
    session: SessionDep,
    current_user: User = Depends(require_permission("user", "view")),
    q: str | None = Query(None, description="Recherche sur nom, prénom ou e-mail"),
    agency_id: int | None = Query(None, description="Établissement (principal ou affecté)"),
    role_id: int | None = Query(None, description="Rôle porté"),
    is_active: bool | None = Query(None, description="Comptes actifs ou suspendus"),
    without_role: bool = Query(False, description="Comptes sans aucun rôle"),
    never_connected: bool = Query(False, description="Comptes jamais connectés"),
    sort: Literal["name", "email", "created_at", "last_login_at"] = Query("name"),
    order: Literal["asc", "desc"] = Query("asc"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
):
    """
    Liste paginée et **filtrée côté serveur**.

    Les filtres reprennent ceux de l'accueil de la console : chaque indicateur
    mène à la liste correspondante, sans recalcul dans le navigateur.
    """
    service = AdminUserService(session, current_user)
    items, total = await service.list_users(
        q=q,
        agency_id=agency_id,
        role_id=role_id,
        is_active=is_active,
        without_role=without_role,
        never_connected=never_connected,
        sort=sort,
        order=order,
        skip=skip,
        limit=limit,
    )
    return PaginatedResponse(
        items=items,
        total=total,
        skip=skip,
        limit=limit,
        has_more=(skip + len(items)) < total,
    )



@router.post("/", response_model=UserAdminCreated, status_code=status.HTTP_201_CREATED)
async def create_user(
    session: SessionDep,
    body: UserCreate,
    request: Request,
    current_user: User = Depends(require_permission("user", "create")),
):
    """
    Crée un compte.

    Sans `password`, le serveur en **génère un** et le renvoie une seule fois
    (`generated_password`), avec changement imposé à la première connexion (Q-14).
    """
    service = AdminUserService(session, current_user, request)
    try:
        return await service.create(body)
    except AdminUserError as exc:
        raise _http_error(exc) from exc


@router.get("/salespersons", response_model=list[UserRead])
async def list_salespersons(
    session: SessionDep,
    current_user: User = Depends(require_permission("quote", "view")),
):
    """Liste de choix du contact commercial (utilisateurs actifs aux privilèges commerciaux)."""
    company_id = None if current_user.is_superuser else current_user.company_id
    result = await session.execute(
        select(User)
        .where(User.is_active.is_(True))
        # Eager : la lecture des codes de rôles ne doit pas déclencher de
        # lazy-load async (MissingGreenlet).
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .order_by(User.first_name, User.last_name)
    )
    users = list(result.scalars().unique().all())
    if company_id is not None:
        users = [u for u in users if u.company_id == company_id]
    out: list[User] = []
    for u in users:
        if u.is_superuser:
            out.append(u)
            continue
        codes = {
            (getattr(getattr(ur, "role", None), "code", None) or "").strip().lower()
            for ur in getattr(u, "user_roles", None) or []
        }
        if codes & {"admin", "manager", "administrateur", "vendeur", "commercial", "sales", "salesperson"}:
            out.append(u)
    return out


@router.get("/{user_id}", response_model=UserAdminDetail)
async def get_user(
    session: SessionDep,
    user_id: int,
    current_user: User = Depends(require_permission("user", "view")),
):
    """Fiche d'un compte du périmètre, avec rôles et affectations."""
    service = AdminUserService(session, current_user)
    try:
        return await service.detail(user_id)
    except AdminUserError as exc:
        raise _http_error(exc) from exc


@router.put("/{user_id}", response_model=UserRead)
async def update_user(
    session: SessionDep,
    user_id: int,
    body: UserUpdate,
    _: User = Depends(require_permission("user", "edit")),
):
    """Met à jour un utilisateur."""
    svc = UserService(session)
    try:
        return await svc.update(user_id, body)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    session: SessionDep,
    user_id: int,
    request: Request,
    current_user: User = Depends(require_permission("user", "delete")),
):
    """
    Supprime un compte **sans historique**.

    Un compte ayant réalisé des actions journalisées, ou référencé par une pièce,
    est refusé (`409`) : la suspension est alors la seule issue (Q-06).
    """
    service = AdminUserService(session, current_user, request)
    try:
        await service.delete(user_id)
    except AdminUserError as exc:
        raise _http_error(exc) from exc


@router.put("/{user_id}/identity", response_model=UserAdminDetail)
async def update_user_identity(
    session: SessionDep,
    user_id: int,
    body: UserIdentityPayload,
    request: Request,
    current_user: User = Depends(require_permission("user", "edit")),
):
    """Modifie l'identité d'un compte (nom, prénom, e-mail, téléphone)."""
    service = AdminUserService(session, current_user, request)
    try:
        return await service.update_identity(
            user_id,
            first_name=body.first_name,
            last_name=body.last_name,
            email=str(body.email) if body.email else None,
            phone=body.phone,
            short_code=body.short_code,
        )
    except AdminUserError as exc:
        raise _http_error(exc) from exc


@router.put("/{user_id}/roles", response_model=UserAdminDetail)
async def set_user_roles(
    session: SessionDep,
    user_id: int,
    body: UserRolesPayload,
    request: Request,
    current_user: User = Depends(require_permission("user", "edit")),
):
    """Remplace les rôles du compte (atomique, avec garde d'élévation)."""
    service = AdminUserService(session, current_user, request)
    try:
        return await service.set_roles(user_id, body.role_ids)
    except AdminUserError as exc:
        raise _http_error(exc) from exc


@router.put("/{user_id}/agencies", response_model=UserAdminDetail)
async def set_user_agencies(
    session: SessionDep,
    user_id: int,
    body: UserAgenciesPayload,
    request: Request,
    current_user: User = Depends(require_permission("user", "edit")),
):
    """Remplace les affectations aux établissements et l'établissement par défaut."""
    service = AdminUserService(session, current_user, request)
    try:
        return await service.set_agencies(
            user_id, body.agency_ids, body.default_agency_id
        )
    except AdminUserError as exc:
        raise _http_error(exc) from exc


@router.post("/{user_id}/revoke", response_model=UserAdminDetail)
async def revoke_user(
    session: SessionDep,
    user_id: int,
    request: Request,
    current_user: User = Depends(require_permission("user", "edit")),
):
    """Révoque l'accès : suspension **et** invalidation des sessions ouvertes."""
    service = AdminUserService(session, current_user, request)
    try:
        return await service.revoke(user_id)
    except AdminUserError as exc:
        raise _http_error(exc) from exc


@router.post("/{user_id}/reactivate", response_model=UserAdminDetail)
async def reactivate_user(
    session: SessionDep,
    user_id: int,
    request: Request,
    current_user: User = Depends(require_permission("user", "edit")),
):
    """Rouvre un accès suspendu."""
    service = AdminUserService(session, current_user, request)
    try:
        return await service.reactivate(user_id)
    except AdminUserError as exc:
        raise _http_error(exc) from exc


@router.post("/{user_id}/reset-password", response_model=UserAdminCreated)
async def reset_user_password(
    session: SessionDep,
    user_id: int,
    body: PasswordResetPayload,
    request: Request,
    current_user: User = Depends(require_permission("user", "edit")),
):
    """
    Réinitialise le mot de passe.

    Sans `password`, le serveur en génère un, l'affiche **une seule fois**, coupe
    les sessions ouvertes et impose le changement à la prochaine connexion (Q-14).
    """
    service = AdminUserService(session, current_user, request)
    try:
        detail, generated = await service.reset_password(user_id, body.password)
    except AdminUserError as exc:
        raise _http_error(exc) from exc

    payload = detail.model_dump()
    payload["generated_password"] = generated
    return UserAdminCreated(**payload)


@router.get("/{user_id}/roles", response_model=list[RoleRead])
async def get_user_roles(
    session: SessionDep,
    user_id: int,
    current_user: User = Depends(require_permission("user", "view")),
):
    """Retourne les rôles d'un utilisateur (même entreprise uniquement)."""
    target = await session.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")
    if not current_user.is_superuser and target.company_id != current_user.company_id:
        raise HTTPException(status_code=403, detail="Accès restreint")
    result = await session.execute(
        select(Role)
        .join(UserRole, Role.id == UserRole.role_id)
        .where(UserRole.user_id == user_id)
        .order_by(Role.id)
    )
    return list(result.scalars().all())
