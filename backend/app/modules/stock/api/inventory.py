"""
Endpoints API du module Stock — entrepôts, niveaux, mouvements.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import or_, select

from app.api.deps import SessionDep
from app.core.dependencies.auth import get_current_active_user
from app.core.dependencies.permissions import require_permission
from app.core.models.company import Agency
from app.core.models.user import User
from app.modules.catalogue.models.product import Product
from app.modules.stock.models.inventory import (
    Warehouse,
    StockLevel,
    StockMovement,
)
from app.modules.stock.schemas import (
    MovementCreate,
    MovementRead,
    StockLevelRead,
    WarehouseCreate,
    WarehouseRead,
    WarehouseUpdate,
)
from app.modules.stock.services.stock_service import StockService
from app.shared.pagination import Limit, set_total_count, Skip
from app.shared.query import apply_sort, count_query

router = APIRouter()


@router.get("/warehouses", response_model=list[WarehouseRead])
async def list_warehouses(
    session: SessionDep,
    _: User = Depends(require_permission("warehouse", "view")),
):
    warehouses = (
        await session.execute(select(Warehouse).order_by(Warehouse.id))
    ).scalars().all()
    return await _with_agency(session, warehouses)


async def _with_agency(session, warehouses) -> list[WarehouseRead]:  # noqa: ANN001
    """Entrepôts accompagnés du nom de leur succursale."""
    ids = {w.agency_id for w in warehouses if w.agency_id}
    names = {}
    if ids:
        rows = await session.execute(select(Agency.id, Agency.name).where(Agency.id.in_(ids)))
        names = dict(rows.tuples().all())
    return [
        WarehouseRead.model_validate(w).model_copy(
            update={"agency_name": names.get(w.agency_id)}
        )
        for w in warehouses
    ]


async def _check_agency(session, agency_id: int | None, company_id: int) -> None:  # noqa: ANN001
    """La succursale de rattachement appartient à l'entreprise de l'entrepôt."""
    if agency_id is None:
        return
    agency = await session.get(Agency, agency_id)
    if agency is None or agency.company_id != company_id:
        raise HTTPException(status_code=400, detail="Succursale introuvable.")


@router.post("/warehouses", response_model=WarehouseRead, status_code=status.HTTP_201_CREATED)
async def create_warehouse(
    body: WarehouseCreate,
    session: SessionDep,
    user: User = Depends(require_permission("warehouse", "create")),
):
    await _check_agency(session, body.agency_id, user.company_id)
    # company_id est NOT NULL (TenantMixin) et doit venir de l'utilisateur.
    warehouse = Warehouse(**body.model_dump(), company_id=user.company_id)
    session.add(warehouse)
    await session.commit()
    await session.refresh(warehouse)
    return (await _with_agency(session, [warehouse]))[0]


@router.patch("/warehouses/{warehouse_id}", response_model=WarehouseRead)
async def update_warehouse(
    warehouse_id: int,
    body: WarehouseUpdate,
    session: SessionDep,
    _: User = Depends(require_permission("warehouse", "edit")),
):
    """Renomme un entrepôt ou change sa succursale (nulle : commun à toutes)."""
    warehouse = (
        await session.execute(select(Warehouse).where(Warehouse.id == warehouse_id))
    ).scalar_one_or_none()
    if warehouse is None:
        raise HTTPException(status_code=404, detail="Entrepôt introuvable")
    values = body.model_dump(exclude_unset=True)
    if "agency_id" in values:
        await _check_agency(session, values["agency_id"], warehouse.company_id)
        warehouse.agency_id = values["agency_id"]
    if values.get("name"):
        warehouse.name = values["name"].strip()
    await session.commit()
    await session.refresh(warehouse)
    return (await _with_agency(session, [warehouse]))[0]


@router.get("/levels", response_model=list[StockLevelRead])
async def list_stock_levels(
    session: SessionDep,
    response: Response,
    skip: Skip = 0,
    limit: Limit = 1000,
    product_id: int | None = None,
    warehouse_id: int | None = None,
    q: str | None = None,
    sort: Literal["product", "warehouse", "quantity_on_hand", "available"] | None = None,
    order: Literal["asc", "desc"] = "asc",
    _: User = Depends(require_permission("stock_level", "view")),
):
    """Niveaux de stock enrichis (produit + entrepôt), triables et paginés.

    Le libellé du produit et de l'entrepôt sont renvoyés par le serveur : le
    frontend n'a plus à reconstituer les noms depuis un catalogue tronqué à
    100 lignes (ce qui affichait « Produit #42 » au-delà).

    ``limit`` vaut 1000 par défaut plutôt que 100 : les appelants historiques
    (catalogue, POS) demandent « tous les niveaux » pour agréger le stock par
    produit. Les listes paginées passent leur propre ``limit``.
    """
    filters = []
    if product_id:
        filters.append(StockLevel.product_id == product_id)
    if warehouse_id:
        filters.append(StockLevel.warehouse_id == warehouse_id)
    if q:
        like = f"%{q}%"
        filters.append(or_(Product.name.ilike(like), Product.reference.ilike(like)))

    joins = (
        select(StockLevel, Product.name, Product.reference, Warehouse.name)
        .join(Product, Product.id == StockLevel.product_id)
        .join(Warehouse, Warehouse.id == StockLevel.warehouse_id)
        .where(*filters)
    )
    joins = apply_sort(
        joins,
        {
            "product": Product.name,
            "warehouse": Warehouse.name,
            "quantity_on_hand": StockLevel.quantity_on_hand,
            "available": StockLevel.quantity_on_hand - StockLevel.quantity_reserved,
        },
        sort,
        order,
        default_column=Product.name,
    )
    rows = (await session.execute(joins.offset(skip).limit(limit))).all()

    count_stmt = (
        select(StockLevel.id)
        .join(Product, Product.id == StockLevel.product_id)
        .join(Warehouse, Warehouse.id == StockLevel.warehouse_id)
        .where(*filters)
    )
    set_total_count(response, await session.scalar(count_query(count_stmt)) or 0)

    return [
        StockLevelRead(
            id=level.id,
            warehouse_id=level.warehouse_id,
            product_id=level.product_id,
            quantity_on_hand=float(level.quantity_on_hand or 0),
            quantity_reserved=float(level.quantity_reserved or 0),
            quantity_incoming=float(level.quantity_incoming or 0),
            available=level.available,
            product_name=product_name,
            product_reference=reference,
            warehouse_name=warehouse_name,
        )
        for level, product_name, reference, warehouse_name in rows
    ]


@router.get("/levels/available")
async def get_available(
    session: SessionDep,
    product_id: int,
    warehouse_id: int | None = None,
    _: User = Depends(require_permission("stock_level", "view")),
):
    service = StockService(session)
    available = await service.get_available_stock(product_id, warehouse_id)
    return {"product_id": product_id, "available": available}


@router.get("/movements", response_model=list[MovementRead])
async def list_movements(
    session: SessionDep,
    skip: Skip = 0,
    limit: Limit = 100,
    product_id: int | None = None,
    _: User = Depends(require_permission("stock_movement", "view")),
):
    stmt = select(StockMovement).offset(skip).limit(limit).order_by(StockMovement.id.desc())
    if product_id:
        stmt = stmt.where(StockMovement.product_id == product_id)
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.post("/movements", response_model=MovementRead, status_code=status.HTTP_201_CREATED)
async def create_movement(
    body: MovementCreate,
    session: SessionDep,
    _: User = Depends(require_permission("stock_movement", "create")),
):
    """Enregistre un mouvement de stock (entrée, sortie, transfert...)."""
    service = StockService(session)
    try:
        return await service.record_movement(**body.model_dump())
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc))