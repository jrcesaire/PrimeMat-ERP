"""Livraison P1 — BL unique, quantité livrée et retours."""

from __future__ import annotations

import asyncio

from sqlalchemy import select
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
from app.modules.delivery.models.delivery import DeliveryNote
from app.modules.delivery.services.delivery_service import DeliveryService
from app.modules.sales.models.order import SalesOrder, SalesOrderLine
from app.modules.stock.models.inventory import StockLevel, Warehouse
from app.modules.stock.services.stock_service import StockService
from app.shared.enums import DeliveryStatus

import app.main  # noqa: E402, F401


def test_bl_unique_et_quantite_livree() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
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
            company = Company(name="GEA", code="GEA")
            session.add(company)
            await session.flush()
            agency = Agency(company_id=company.id, name="Yopougon", short_code="YOP")
            partner = Partner(
                company_id=company.id,
                name="Client Chantier",
                role="client",
                entity_type="entreprise",
            )
            session.add_all([agency, partner])
            await session.flush()

            warehouse = Warehouse(company_id=company.id, name="Dépôt", code="DEP")
            product = Product(
                company_id=company.id,
                reference="CIM-50",
                name="Ciment 50 kg",
                sale_mode="unit",
                selling_price=5000,
            )
            session.add_all([warehouse, product])
            await session.flush()
            session.add(
                StockLevel(
                    company_id=company.id,
                    warehouse_id=warehouse.id,
                    product_id=product.id,
                    quantity_on_hand=5,
                )
            )
            order = SalesOrder(
                company_id=company.id,
                agency_id=agency.id,
                reference="COM-P1-1",
                partner_id=partner.id,
                status="confirmed",
                fulfillment_mode="stock",
                amount_total=15000,
            )
            order.lines.append(
                SalesOrderLine(
                    company_id=company.id,
                    agency_id=agency.id,
                    product_id=product.id,
                    description="Ciment 50 kg",
                    quantity_ordered=3,
                    unit_price=5000,
                    subtotal=15000,
                )
            )
            draft = SalesOrder(
                company_id=company.id,
                agency_id=agency.id,
                reference="COM-P1-BROUILLON",
                partner_id=partner.id,
                status="draft",
                amount_total=0,
            )
            session.add_all([order, draft])
            await session.commit()
            order_id = order.id
            draft_id = draft.id

            set_current_company(company.id)
            set_current_agency(agency.id)

            try:
                await DeliveryService(session).create_from_order(draft_id)
            except ValueError as exc:
                assert "confirm" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError("un BL ne doit pas être créé sur un brouillon")

            await StockService(session).reserve_across_warehouses(
                product.id, 3, order_id=order_id
            )
            delivery = await DeliveryService(session).create_from_order(order_id)
            assert delivery.lines[0].order_line_id is not None

            try:
                await DeliveryService(session).create_from_order(order_id)
            except ValueError as exc:
                assert "déjà" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError("un second BL actif doit être refusé")

            await DeliveryService(session).update_status(
                delivery.id, DeliveryStatus.DELIVERED.value,
                credit_override=True,
            )
            order_line = (
                await session.execute(
                    select(SalesOrderLine).where(
                        SalesOrderLine.order_id == order_id
                    )
                )
            ).scalar_one()
            assert float(order_line.quantity_delivered) == 3

            # Un retour total remet la quantité livrée à zéro.
            await DeliveryService(session).return_delivery(delivery.id, "Client absent")
            await session.refresh(order_line)
            assert float(order_line.quantity_delivered) == 0

            notes = (
                await session.execute(
                    select(DeliveryNote).where(DeliveryNote.order_id == order_id)
                )
            ).scalars().all()
            assert len(notes) == 1
    finally:
        reset_tenant_context()
        await engine.dispose()
