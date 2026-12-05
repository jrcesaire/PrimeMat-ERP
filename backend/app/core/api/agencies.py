"""
Endpoints de gestion des établissements (succursales).

Réservés aux utilisateurs habilités (``agency:*``) et bornés par le périmètre :

- un **administrateur groupe** (ou le superadmin) voit tous les établissements
  de son entreprise ;
- les autres ne voient que leurs affectations.

Le filtrage par entreprise est appliqué par le listener ORM ; ces endpoints
ajoutent le contrôle de périmètre et les règles métier (siège unique, code
unique, cohérence des affectations).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import SessionDep
from app.core.dependencies.permissions import require_permission
from app.core.models.user import User
from app.core.schemas.agency import (
    AgencyMemberRead,
    AgencyUsersPayload,
    GroupRolePayload,
)
from app.core.schemas.company import (
    AgencyAdminRead,
    AgencyCreate,
    AgencyUpdate,
)
from app.core.schemas.user import UserRead
from app.core.services.agency_service import (
    AgencyArchiveForbidden,
    AgencyCodeConflict,
    AgencyHasDocuments,
    AgencyNotFound,
    AgencyScopeError,
    AgencyService,
)

router = APIRouter()


def _handle(exc: Exception) -> HTTPException:
    """Traduit les erreurs du service en réponses HTTP stables."""
    if isinstance(exc, AgencyNotFound):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "agency_not_found", "message": str(exc)},
        )
    if isinstance(exc, AgencyCodeConflict):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "agency_code_exists", "message": str(exc)},
        )
    if isinstance(exc, AgencyHasDocuments):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "agency_has_documents",
                "message": str(exc),
                "table": getattr(exc, "table", None),
            },
        )
    if isinstance(exc, AgencyArchiveForbidden):
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "agency_archive_forbidden", "message": str(exc)},
        )
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"code": "agency_admin_required", "message": str(exc)},
    )


def _with_count(agency: object, count: int) -> AgencyAdminRead:
    """Réponse enrichie d'un établissement (compteur de comptes)."""
    payload = AgencyAdminRead.model_validate(agency)
    payload.user_count = count
    return payload


@router.get("/", response_model=list[AgencyAdminRead])
async def list_agencies(
    session: SessionDep,
    current_user: User = Depends(require_permission("agency", "view")),
):
    """Établissements visibles, avec le nombre de comptes affectés."""
    service = AgencyService(session)
    agencies = await service.list_for_user(current_user)
    counts = await service.user_counts([agency.id for agency in agencies])
    return [_with_count(agency, counts.get(agency.id, 0)) for agency in agencies]


@router.post("/", response_model=AgencyAdminRead, status_code=status.HTTP_201_CREATED)
async def create_agency(
    session: SessionDep,
    request: Request,
    body: AgencyCreate,
    current_user: User = Depends(require_permission("agency", "create")),
):
    """Crée un établissement (administrateur groupe ou superadmin)."""
    service = AgencyService(session)
    try:
        agency = await service.create(current_user, body, request)
    except (AgencyScopeError, AgencyCodeConflict) as exc:
        raise _handle(exc) from exc
    counts = await service.user_counts([agency.id])
    return _with_count(agency, counts.get(agency.id, 0))


@router.get("/{agency_id}", response_model=AgencyAdminRead)
async def get_agency(
    session: SessionDep,
    agency_id: int,
    current_user: User = Depends(require_permission("agency", "view")),
):
    """Détail d'un établissement du périmètre."""
    service = AgencyService(session)
    try:
        agency = await service.get_for_user(current_user, agency_id)
    except (AgencyNotFound, AgencyScopeError) as exc:
        raise _handle(exc) from exc
    counts = await service.user_counts([agency.id])
    return _with_count(agency, counts.get(agency.id, 0))


@router.delete("/{agency_id}", response_model=AgencyAdminRead)
async def archive_agency(
    session: SessionDep,
    agency_id: int,
    request: Request,
    current_user: User = Depends(require_permission("agency", "admin_all")),
):
    """
    Archive un établissement — jamais de suppression physique (Q-08).

    Refusé si c'est le siège, le dernier site actif, ou si des pièces y sont
    rattachées (`409 agency_has_documents`).
    """
    service = AgencyService(session)
    try:
        agency = await service.archive(current_user, agency_id, request)
    except (
        AgencyNotFound,
        AgencyScopeError,
        AgencyHasDocuments,
        AgencyArchiveForbidden,
    ) as exc:
        raise _handle(exc) from exc
    counts = await service.user_counts([agency.id])
    return _with_count(agency, counts.get(agency.id, 0))


@router.post("/{agency_id}/restore", response_model=AgencyAdminRead)
async def restore_agency(
    session: SessionDep,
    agency_id: int,
    request: Request,
    current_user: User = Depends(require_permission("agency", "admin_all")),
):
    """Rouvre un établissement archivé : il réapparaît à la sélection."""
    service = AgencyService(session)
    try:
        agency = await service.restore(current_user, agency_id, request)
    except (AgencyNotFound, AgencyScopeError) as exc:
        raise _handle(exc) from exc
    counts = await service.user_counts([agency.id])
    return _with_count(agency, counts.get(agency.id, 0))


@router.put("/{agency_id}", response_model=AgencyAdminRead)
async def update_agency(
    session: SessionDep,
    request: Request,
    agency_id: int,
    body: AgencyUpdate,
    current_user: User = Depends(require_permission("agency", "edit")),
):
    """Met à jour un établissement (mise à jour partielle)."""
    service = AgencyService(session)
    try:
        agency = await service.update(current_user, agency_id, body, request)
    except (AgencyNotFound, AgencyScopeError, AgencyCodeConflict) as exc:
        raise _handle(exc) from exc
    counts = await service.user_counts([agency.id])
    return _with_count(agency, counts.get(agency.id, 0))


def _members(
    users: list[User], codes: dict[int, set[str]]
) -> list[AgencyMemberRead]:
    """Compose la vue « membres » avec les rôles de portée groupe (D-02/D-09)."""
    return [
        AgencyMemberRead(
            id=user.id,
            email=user.email,
            first_name=user.first_name,
            last_name=user.last_name,
            is_active=user.is_active,
            is_superuser=user.is_superuser,
            agency_id=user.agency_id,
            group_admin="group_admin" in codes.get(user.id, set()),
            group_auditor="group_auditor" in codes.get(user.id, set()),
        )
        for user in users
    ]


@router.get("/{agency_id}/users", response_model=list[AgencyMemberRead])
async def list_agency_users(
    session: SessionDep,
    agency_id: int,
    current_user: User = Depends(require_permission("user", "view")),
):
    """Utilisateurs affectés à un établissement."""
    service = AgencyService(session)
    try:
        users = await service.list_users(current_user, agency_id)
    except (AgencyNotFound, AgencyScopeError) as exc:
        raise _handle(exc) from exc
    return _members(users, await service.role_codes([u.id for u in users]))


@router.post("/{agency_id}/users", response_model=list[AgencyMemberRead])
async def assign_agency_users(
    session: SessionDep,
    request: Request,
    agency_id: int,
    body: AgencyUsersPayload,
    current_user: User = Depends(require_permission("user", "edit")),
):
    """Affecte un lot d'utilisateurs à un établissement."""
    service = AgencyService(session)
    try:
        users = await service.assign_users(
            current_user, agency_id, body.user_ids, request
        )
    except (AgencyNotFound, AgencyScopeError) as exc:
        raise _handle(exc) from exc
    return _members(users, await service.role_codes([u.id for u in users]))


@router.delete("/{agency_id}/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_agency_user(
    session: SessionDep,
    request: Request,
    agency_id: int,
    user_id: int,
    current_user: User = Depends(require_permission("user", "edit")),
):
    """Retire l'affectation d'un utilisateur à un établissement."""
    try:
        await AgencyService(session).remove_user(
            current_user, agency_id, user_id, request
        )
    except (AgencyNotFound, AgencyScopeError) as exc:
        raise _handle(exc) from exc
    return None


@router.put("/{agency_id}/roles", response_model=UserRead)
async def set_group_role(
    session: SessionDep,
    request: Request,
    agency_id: int,
    body: GroupRolePayload,
    current_user: User = Depends(require_permission("agency", "edit")),
):
    """Attribue ou retire un rôle de portée groupe (superadmin).

    ``agency_id`` sert de contexte de lecture : la délégation porte sur
    l'entreprise de l'établissement ciblé.
    """
    service = AgencyService(session)
    try:
        await service.get_for_user(current_user, agency_id)
        return await service.set_group_role(
            current_user,
            body.user_id,
            group_admin=body.group_admin,
            group_auditor=body.group_auditor,
            request=request,
        )
    except (AgencyNotFound, AgencyScopeError) as exc:
        raise _handle(exc) from exc
