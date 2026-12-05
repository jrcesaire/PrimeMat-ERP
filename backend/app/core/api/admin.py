"""
Endpoints de la console d'administration.

Toutes les routes exigent ``admin:view`` (via ``require_admin_console``) : le
backoffice est une application séparée, mais la garde est **serveur**. L'URL
n'est pas un secret, la permission en est un.

- GET /admin/overview       — indicateurs de l'accueil et anomalies actionnables
- GET /admin/activity       — dernières actions (flux de l'accueil)
- GET /admin/audit          — journal filtrable et paginé
- GET /admin/audit/actions  — actions réellement présentes (filtre)

L'API est le **point de composition** : c'est ici, et pas dans les services du
Core, que l'indicateur « produits retirés » est obtenu du module catalogue. Le
Core n'importe donc pas une table qui ne lui appartient pas.
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.deps import SessionDep
from app.core.dependencies.permissions import require_admin_console
from app.core.models.company import Agency
from app.core.models.user import User
from app.core.schemas.admin import (
    AdminActivityItem,
    AdminAuditAction,
    AdminAuditPage,
    AdminOverview,
    AdminProducts,
)
from app.core.services.admin_overview_service import AdminOverviewService

router = APIRouter()


async def _products_kpi(session: SessionDep, user: User) -> AdminProducts | None:
    """Indicateur catalogue, fourni par le module — ``None`` s'il est absent."""
    try:
        from app.modules.catalogue.services.product_agency_service import (
            ProductAvailabilityService,
        )
    except Exception:  # noqa: BLE001 — module désactivé/absent : pas d'indicateur
        return None

    scope = [] if user.is_superuser else [Agency.company_id == user.company_id]
    agency_ids = list(
        (
            await session.execute(
                select(Agency.id).where(Agency.is_archived.is_(False), *scope)
            )
        ).scalars().all()
    )
    counts = await ProductAvailabilityService(
        session, company_id=None if user.is_superuser else user.company_id
    ).overview_counts(agency_ids)
    return AdminProducts(**counts)


@router.get("/overview", response_model=AdminOverview)
async def get_overview(
    session: SessionDep,
    current_user: User = Depends(require_admin_console),
):
    """Indicateurs de l'accueil, agrégés côté serveur."""
    products = await _products_kpi(session, current_user)
    return await AdminOverviewService(session, current_user).overview(
        products=products
    )


@router.get("/activity", response_model=list[AdminActivityItem])
async def get_activity(
    session: SessionDep,
    limit: int = Query(20, ge=1, le=100, description="Nombre d'entrées à renvoyer"),
    current_user: User = Depends(require_admin_console),
):
    """Journal d'administration — dernières actions, toutes entités confondues."""
    return await AdminOverviewService(session, current_user).activity(limit=limit)


@router.get("/audit/actions", response_model=list[AdminAuditAction])
async def get_audit_actions(
    session: SessionDep,
    current_user: User = Depends(require_admin_console),
):
    """Actions présentes dans le journal (filtre de l'écran).

    Déclaré **avant** ``/audit`` pour rester explicite : un chemin littéral ne
    doit jamais dépendre de l'ordre de déclaration (leçon C-1, phase 4).
    """
    rows = await AdminOverviewService(session, current_user).audit_actions()
    return [AdminAuditAction(action=action, count=count) for action, count in rows]


@router.get("/audit", response_model=AdminAuditPage)
async def get_audit(
    session: SessionDep,
    action: str | None = None,
    actor: str | None = Query(
        None, description="Fragments d'e-mail ou identifiant du compte"
    ),
    entity_type: str | None = None,
    date_from: datetime | None = Query(None, description="Début (inclus)"),
    date_to: datetime | None = Query(
        None, description="Fin (inclus) — la borne suivante est exclusive"
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    current_user: User = Depends(require_admin_console),
):
    """Journal filtrable : action, auteur, entité, période, pagination."""
    items, total = await AdminOverviewService(session, current_user).audit(
        action=action,
        actor=actor,
        entity_type=entity_type,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    pages = max(1, (total + page_size - 1) // page_size)
    return AdminAuditPage(
        items=items, total=total, page=page, page_size=page_size, pages=pages
    )

