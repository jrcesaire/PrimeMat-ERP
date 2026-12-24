"""Lot 1 — transaction unique POS et refus du stock négatif.

Vérifie que :
1. un POS insuffisamment encaissé ne laisse **aucune** commande, facture,
   paiement ou mouvement de stock ;
2. un POS valide crée l'ensemble et décrémente le stock ;
3. une sortie supérieure au stock est refusée sans mouvement.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Agency, Company
from app.core.services.setting_service import _CACHE
from app.core.tenant import (
    reset_tenant_context,
    set_current_agency,
    set_current_company,
)
from app.modules.catalogue.models.product import Product
from app.modules.crm.models.partner import Partner
from app.modules.invoicing.models.invoice import Invoice
from app.modules.payments.models.payment import Payment
from app.modules.sales.models.order import SalesOrder
from app.modules.sales.schemas import CutBase, OrderLineCreate, PosSaleCreate
from app.modules.sales.services.pos_service import PosService
from app.modules.stock.models.inventory import StockLevel, StockMovement, Warehouse
from app.modules.stock.services.stock_service import StockService

import app.main  # noqa: E402, F401  (enregistre tous les modèles)


async def _make_context(session):
    company = Company(name="GEA", code="GEA")
    session.add(company)
    await session.flush()
    set_current_company(company.id)
    agency = Agency(company_id=company.id, name="Yopougon", short_code="YOP")
    partner = Partner(
        company_id=company.id,
        name="Client comptoir",
        role="client",
        entity_type="entreprise",
    )
    warehouse = Warehouse(company_id=company.id, name="Dépôt", code="DEP")
    product = Product(
        company_id=company.id,
        reference="CIM-50",
        name="Ciment 50 kg",
        sale_mode="unit",
        selling_price=5000,
        purchase_price=4000,
    )
    session.add_all([agency, partner, warehouse, product])
    await session.flush()
    set_current_agency(agency.id)
    session.add(
        StockLevel(
            company_id=company.id,
            warehouse_id=warehouse.id,
            product_id=product.id,
            quantity_on_hand=10,
            quantity_reserved=0,
        )
    )
    await session.commit()
    return company, partner, warehouse, product


def test_pos_insufficient_payment_rolls_back() -> None:
    asyncio.run(_insufficient_payment_scenario())


async def _insufficient_payment_scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync, tables=list(Base.metadata.sorted_tables)
                )
            )
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company, partner, warehouse, product = await _make_context(session)
            data = PosSaleCreate(
                partner_id=partner.id,
                warehouse_id=warehouse.id,
                amount=1,
                lines=[
                    OrderLineCreate(
                        product_id=product.id,
                        quantity_ordered=2,
                        unit_price=5000,
                    )
                ],
            )
            try:
                await PosService(session).create_pos_sale(data, company.id, 1)
            except ValueError:
                pass
            else:
                raise AssertionError("Le POS aurait dû refuser le sous-paiement.")

            await session.rollback()
            for model in (SalesOrder, Invoice, Payment, StockMovement):
                count = await session.scalar(select(func.count()).select_from(model))
                assert count == 0, f"{model.__name__} ne doit pas exister"
            level = await session.scalar(select(StockLevel))
            assert float(level.quantity_on_hand) == 10
    finally:
        reset_tenant_context()
        await engine.dispose()


def test_pos_success_is_atomic_and_moves_stock() -> None:
    asyncio.run(_success_scenario())


async def _success_scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync, tables=list(Base.metadata.sorted_tables)
                )
            )
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company, partner, warehouse, product = await _make_context(session)
            data = PosSaleCreate(
                partner_id=partner.id,
                warehouse_id=warehouse.id,
                amount=12000,
                lines=[
                    OrderLineCreate(
                        product_id=product.id,
                        quantity_ordered=2,
                        unit_price=5000,
                    )
                ],
            )
            result = await PosService(session).create_pos_sale(data, company.id, 1)
            assert result["total"] == 10000
            assert result["change_amount"] == 2000
            assert result["payment_id"] is not None

            level = await session.scalar(select(StockLevel))
            assert float(level.quantity_on_hand) == 8
            assert await session.scalar(select(func.count()).select_from(SalesOrder)) == 1
            assert await session.scalar(select(func.count()).select_from(Invoice)) == 1
            assert await session.scalar(select(func.count()).select_from(Payment)) == 1
            assert (
                await session.scalar(select(func.count()).select_from(StockMovement))
                == 1
            )
    finally:
        reset_tenant_context()
        await engine.dispose()


def test_stock_negative_is_refused() -> None:
    asyncio.run(_negative_stock_scenario())


async def _negative_stock_scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync, tables=list(Base.metadata.sorted_tables)
                )
            )
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            _company, _partner, warehouse, product = await _make_context(session)
            try:
                await StockService(session).record_movement(
                    movement_type="outbound",
                    warehouse_id=warehouse.id,
                    product_id=product.id,
                    quantity=11,
                )
            except ValueError:
                pass
            else:
                raise AssertionError("Le stock négatif aurait dû être refusé.")

            await session.rollback()
            assert (
                await session.scalar(select(func.count()).select_from(StockMovement))
                == 0
            )
            level = await session.scalar(select(StockLevel))
            assert float(level.quantity_on_hand) == 10
    finally:
        reset_tenant_context()
        await engine.dispose()



def test_pos_length_line_consumes_total_length() -> None:
    asyncio.run(_length_scenario())


async def _length_scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync, tables=list(Base.metadata.sorted_tables)
                )
            )
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company, partner, warehouse, _product = await _make_context(session)
            bac = Product(
                company_id=company.id,
                reference="BAC-1",
                name="Tôle BAC",
                sale_mode="length",
                sell_by_length=True,
                price_per_meter=1000,
                selling_price=1000,
            )
            session.add(bac)
            await session.flush()
            session.add(
                StockLevel(
                    company_id=company.id,
                    warehouse_id=warehouse.id,
                    product_id=bac.id,
                    quantity_on_hand=20,
                    quantity_reserved=0,
                )
            )
            await session.commit()

            data = PosSaleCreate(
                partner_id=partner.id,
                warehouse_id=warehouse.id,
                amount=10000,
                lines=[
                    OrderLineCreate(
                        product_id=bac.id,
                        quantity_ordered=2,
                        unit_price=1000,
                        sell_by_length=True,
                        cuts=[CutBase(quantity=2, length=5)],
                    )
                ],
            )
            result = await PosService(session).create_pos_sale(data, company.id, 1)
            assert result["total"] == 10000
            level = await session.scalar(
                select(StockLevel).where(StockLevel.product_id == bac.id)
            )
            assert float(level.quantity_on_hand) == 10
    finally:
        reset_tenant_context()
        await engine.dispose()

