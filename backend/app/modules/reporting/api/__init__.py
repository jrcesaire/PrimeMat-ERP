"""Endpoints API du module Reporting — tableaux de bord BI.

- GET /reporting/kpis                — indicateurs consolidés
- GET /reporting/sales-trend         — CA / encaissements / dépenses par mois
- GET /reporting/top-products        — top produits par CA
- GET /reporting/top-partners        — top clients par CA
- GET /reporting/invoice-status      — répartition factures par statut
- GET /reporting/payments-by-method  — encaissements par mode de paiement
- GET /reporting/expenses-by-category — dépenses par catégorie

Lecture seule, accessible à tout utilisateur authentifié (le filtrage
multi-tenant est appliqué automatiquement par le listener).
"""
from __future__ import annotations

from typing import Sequence

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user
from app.core.models.user import User
from app.modules.reporting.services.analytics import AnalyticsService

router = APIRouter()


def resolve_report_scope(
    *,
    sees_all: bool,
    allowed_ids: Sequence[int],
    include_all: bool = False,
    requested: Sequence[int] = (),
) -> list[int] | None:
    """Établissements à agréger — ``None`` = portée du site actif (D-04).

    - profil sans portée groupe : ``None``, les paramètres de consolidation
      sont ignorés (le filtre tenant garde le site actif) ;
    - ``include_all`` : tous les établissements autorisés de l'entreprise ;
    - ``requested`` : intersection avec les droits — jamais d'élargissement.
    """
    if not sees_all:
        return None
    if requested:
        allowed = {int(agency) for agency in allowed_ids}
        return [int(agency) for agency in requested if int(agency) in allowed]
    if include_all:
        return [int(agency) for agency in allowed_ids]
    return None


async def reporting_scope(
    session: SessionDep,
    user: User = Depends(get_current_active_user),
    include_all_agencies: bool = Query(
        False, description="Agréger tous les établissements de l'entreprise"
    ),
    agency_ids: list[int] = Query(
        default_factory=list,
        description="Restreindre l'agrégation à ces établissements",
    ),
) -> list[int] | None:
    """Portée d'agrégation des rapports (D-04).

    Seuls les profils de portée groupe obtiennent une liste ; les autres
    restent bornés à leur établissement actif.
    """
    from app.core.services.auth_service import AuthService

    service = AuthService(session)
    sees_all = await service.sees_all_agencies(user)
    allowed = [agency.id for agency in await service.allowed_agencies(user)]
    return resolve_report_scope(
        sees_all=sees_all,
        allowed_ids=allowed,
        include_all=include_all_agencies,
        requested=agency_ids,
    )


@router.get("/kpis")
async def reporting_kpis(
    session: SessionDep,
    scope: list[int] | None = Depends(reporting_scope),
):
    """Indicateurs consolidés (CA, encaissements, dépenses, impayés...).

    `include_all_agencies=1` ou `agency_ids=…` agrègent plusieurs établissements
    (D-04) ; sans droit de portée groupe, la lecture reste celle du site actif.
    """
    return await AnalyticsService(session, scope).kpis()


@router.get("/sales-trend")
async def reporting_sales_trend(
    session: SessionDep,
    months: int = Query(6, ge=1, le=24),
    scope: list[int] | None = Depends(reporting_scope),
):
    """CA facturé / encaissé / dépenses, par mois (n derniers mois)."""
    return await AnalyticsService(session, scope).sales_trend(months)


@router.get("/top-products")
async def reporting_top_products(
    session: SessionDep,
    limit: int = Query(10, ge=1, le=50),
    scope: list[int] | None = Depends(reporting_scope),
):
    """Top produits par chiffre d'affaires facturé."""
    return await AnalyticsService(session, scope).top_products(limit)


@router.get("/top-partners")
async def reporting_top_partners(
    session: SessionDep,
    limit: int = Query(10, ge=1, le=50),
    scope: list[int] | None = Depends(reporting_scope),
):
    """Top clients par chiffre d'affaires facturé."""
    return await AnalyticsService(session, scope).top_partners(limit)


@router.get("/invoice-status")
async def reporting_invoice_status(
    session: SessionDep,
    scope: list[int] | None = Depends(reporting_scope),
):
    """Répartition des factures par statut (montants + nombre)."""
    return await AnalyticsService(session, scope).invoice_status()


@router.get("/payments-by-method")
async def reporting_payments_by_method(
    session: SessionDep,
    scope: list[int] | None = Depends(reporting_scope),
):
    """Encaissements par mode de paiement."""
    return await AnalyticsService(session, scope).payments_by_method()


@router.get("/expenses-by-category")
async def reporting_expenses_by_category(
    session: SessionDep,
    scope: list[int] | None = Depends(reporting_scope),
):
    """Dépenses par catégorie."""
    return await AnalyticsService(session, scope).expenses_by_category()


# ------------------------------------------------------------------ #
# Consolidation multi-établissements (D-04)
# ------------------------------------------------------------------ #
@router.get("/agencies")
async def reporting_agencies(
    session: SessionDep,
    user: User = Depends(get_current_active_user),
):
    """Établissements proposés au filtre de consolidation.

    ``can_aggregate`` indique si le profil peut consulter plusieurs sites à la
    fois (portée groupe) : l'interface n'affiche la tuile consolidée que dans ce
    cas, et retombe sinon sur la lecture du site actif.
    """
    from app.core.services.auth_service import AuthService

    service = AuthService(session)
    sees_all = await service.sees_all_agencies(user)
    agencies = await service.allowed_agencies(user)
    return {
        "can_aggregate": sees_all,
        "agencies": [
            {
                "id": agency.id,
                "name": agency.name,
                "short_code": agency.short_code or "",
                "is_headquarters": bool(agency.is_headquarters),
            }
            for agency in agencies
        ],
    }


@router.get("/agencies-summary")
async def reporting_agencies_summary(
    session: SessionDep,
    user: User = Depends(get_current_active_user),
    include_all_agencies: bool = Query(
        True, description="Consolider tous les établissements de l'entreprise"
    ),
    agency_ids: list[int] = Query(
        default_factory=list,
        description="Restreindre la consolidation à ces établissements",
    ),
):
    """CA facturé, encaissements et dépenses **par établissement** (D-04)."""
    from app.core.services.auth_service import AuthService

    service = AuthService(session)
    if not await service.sees_all_agencies(user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "aggregate_forbidden",
                "message": "Consolidation réservée aux profils de portée groupe",
            },
        )
    allowed = [agency.id for agency in await service.allowed_agencies(user)]
    scope = resolve_report_scope(
        sees_all=True,
        allowed_ids=allowed,
        include_all=include_all_agencies,
        requested=agency_ids,
    )
    return await AnalyticsService(session, scope).agencies_summary()


# Point d'entrée du loader dynamique (app/api/api.py)
routers = [router]

