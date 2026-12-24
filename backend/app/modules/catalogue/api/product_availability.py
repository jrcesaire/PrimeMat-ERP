"""
Disponibilité produit × établissement — A-12 → A-14 (phase 6).

Un produit est vendable **partout par défaut** : cette API ne gère que les
exceptions (Q-07). Deux conséquences visibles dans les réponses :

- la disponibilité renvoyée est **effective** (pas seulement la ligne stockée) :
  un produit sans ligne est actif ;
- réactiver un produit **supprime** la ligne — la table ne contient jamais
  d'état par défaut, donc elle reste petite.

Chemins : ils sont exposés sous ``/catalogue/agencies/{id}/...`` plutôt que sous
``/core/agencies/...`` comme prévu au plan, pour une raison de dépendance : le
module catalogue dépend du Core, l'inverse n'est pas vrai. Les permissions sont
celles du domaine (`product:view`, `product:edit`).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select

from app.api.deps import SessionDep
from app.core.dependencies.permissions import require_permission
from app.core.models.company import Agency
from app.core.models.user import User
from app.modules.catalogue.models.product import Product
from app.modules.catalogue.schemas.availability import (
    AgencyAvailabilitySummary,
    AvailabilityBulk,
    AvailabilityItem,
    AvailabilityPage,
    AvailabilityResult,
    AvailabilitySummary,
    AvailabilityUpdate,
)
from app.modules.catalogue.services.product_agency_service import (
    AgencyNotFound,
    ProductAvailabilityService,
    ProductNotFound,
)
from app.shared.pagination import set_total_count, Skip

logger = logging.getLogger(__name__)

router = APIRouter()


def _service(session: SessionDep, user: User) -> ProductAvailabilityService:
    """Service borné à l'entreprise de l'appelant (``None`` = superadmin)."""
    company_id = None if user.is_superuser else user.company_id
    return ProductAvailabilityService(session, company_id=company_id)


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (AgencyNotFound, ProductNotFound)):
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "not_found", "message": str(exc)},
        )
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail={"code": "availability_error", "message": str(exc)},
    )


@router.get(
    "/agencies/availability",
    response_model=AvailabilitySummary,
)
async def availability_summary(
    session: SessionDep,
    current_user: User = Depends(require_permission("product", "view")),
):
    """Compteurs de produits retirés, par établissement (console).

    Déclaré **avant** ``/agencies/{agency_id}/products`` : un chemin littéral
    placé après un chemin paramétré du même préfixe serait capturé comme un
    identifiant (leçon de C-1, phase 4).
    """
    service = _service(session, current_user)
    scope = (
        []
        if current_user.is_superuser
        else [Agency.company_id == current_user.company_id]
    )

    agency_ids = list(
        (
            await session.execute(
                select(Agency.id).where(Agency.is_archived.is_(False), *scope)
            )
        ).scalars().all()
    )
    counts = await service.disabled_counts(agency_ids)
    products_total = int(
        await session.scalar(
            select(func.count())
            .select_from(Product)
            .where(
                *(
                    []
                    if current_user.is_superuser
                    else [Product.company_id == current_user.company_id]
                )
            )
        )
        or 0
    )

    return AvailabilitySummary(
        items=[
            AgencyAvailabilitySummary(agency_id=agency_id, disabled_products=count)
            for agency_id, count in sorted(counts.items())
        ],
        total_disabled=sum(counts.values()),
        agencies_affected=sum(1 for count in counts.values() if count),
        products_total=products_total,
    )


@router.get(
    "/agencies/{agency_id}/products",
    response_model=AvailabilityPage,
)
async def list_availability(
    session: SessionDep,
    response: Response,
    agency_id: int,
    q: str | None = None,
    status_filter: str | None = Query(
        default=None,
        alias="status",
        pattern="^(enabled|disabled)$",
        description="`enabled` / `disabled` (défaut : tout)",
    ),
    category_id: int | None = None,
    skip: Skip = 0,
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_permission("product", "view")),
):
    """Produits du catalogue avec leur disponibilité pour cet établissement."""
    service = _service(session, current_user)
    try:
        rows, total = await service.page(
            agency_id,
            q=q,
            status=status_filter,
            category_id=category_id,
            skip=skip,
            limit=limit,
        )
        disabled_total = await service.disabled_count(agency_id)
    except (AgencyNotFound, ProductNotFound) as exc:
        raise _http_error(exc) from exc

    set_total_count(response, total)
    response.headers["X-Disabled-Count"] = str(disabled_total)
    return AvailabilityPage(
        agency_id=agency_id,
        items=[
            AvailabilityItem(
                product_id=product.id,
                reference=product.reference,
                name=product.name,
                category_id=product.category_id,
                category_name=category_name,
                status=product.status,
                is_active_for_agency=link_active,
                enable_sales=bool(product.enable_sales),
            )
            for product, link_active, category_name in rows
        ],
        total=total,
        skip=skip,
        limit=limit,
        disabled_total=disabled_total,
    )


@router.put(
    "/agencies/{agency_id}/products",
    response_model=AvailabilityResult,
)
async def update_availability(
    session: SessionDep,
    request: Request,
    agency_id: int,
    body: AvailabilityUpdate,
    current_user: User = Depends(require_permission("product", "edit")),
):
    """Mise à jour par lot — **idempotente** (rejouable sans effet de bord)."""
    if not body.items:
        return AvailabilityResult(agency_id=agency_id)

    service = _service(session, current_user)
    try:
        result = await service.apply(
            agency_id,
            [(item.product_id, item.is_active) for item in body.items],
            actor=current_user,
            request=request,
        )
    except (AgencyNotFound, ProductNotFound) as exc:
        raise _http_error(exc) from exc

    logger.info(
        "Disponibilité établissement %s : %s désactivé(s), %s réactivé(s) — par %s",
        agency_id,
        result["disabled"],
        result["enabled"],
        current_user.email,
    )
    return AvailabilityResult(**result)


@router.post(
    "/agencies/{agency_id}/products/bulk",
    response_model=AvailabilityResult,
)
async def bulk_availability(
    session: SessionDep,
    request: Request,
    agency_id: int,
    body: AvailabilityBulk,
    current_user: User = Depends(require_permission("product", "edit")),
):
    """Application de masse par catégorie (descendance incluse) ou sélection."""
    if body.category_id is None and not body.product_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "bulk_target_required",
                "message": "Indiquez une catégorie ou une liste de produits.",
            },
        )

    service = _service(session, current_user)
    try:
        result = await service.apply_bulk(
            agency_id,
            is_active=body.is_active,
            category_id=body.category_id,
            product_ids=body.product_ids or None,
            actor=current_user,
            request=request,
        )
    except (AgencyNotFound, ProductNotFound) as exc:
        raise _http_error(exc) from exc

    logger.info(
        "Disponibilité en masse établissement %s : %s produit(s) → is_active=%s par %s",
        agency_id,
        result["products"],
        body.is_active,
        current_user.email,
    )
    return AvailabilityResult(**result)
