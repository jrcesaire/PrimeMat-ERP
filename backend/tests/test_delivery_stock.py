"""Sortie de stock à la validation d'un bon de livraison (V-01).

Vérifie qu'un BL de commande consomme la réservation et le stock réel, écrit un
mouvement ``outbound`` une seule fois, et refuse une livraison sans stock.
"""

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
from app.modules.stock.models.inventory import (
    StockLevel,
    StockMovement,
    StockReservation,
    Warehouse,
)
from app.modules.stock.services.stock_service import StockService
from app.shared.enums import DeliveryStatus, StockMovementType

import app.main  # noqa: E402, F401  (enregistre tous les modèles)


def test_livraison_consomme_le_stock() -> None:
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
            product_out = Product(
                company_id=company.id,
                reference="FER-12",
                name="Fer 12",
                sale_mode="unit",
                selling_price=6000,
            )
            session.add_all([warehouse, product, product_out])
            await session.flush()
            product_id = product.id
            product_out_id = product_out.id
            warehouse_id = warehouse.id

            session.add(
                StockLevel(
                    company_id=company.id,
                    warehouse_id=warehouse.id,
                    product_id=product.id,
                    quantity_on_hand=10,
                )
            )
            order = SalesOrder(
                company_id=company.id,
                agency_id=agency.id,
                reference="COM-TEST-1",
                partner_id=partner.id,
                status="confirmed",
                fulfillment_mode="stock",
                amount_total=10000,
            )
            order.lines.append(
                SalesOrderLine(
                    company_id=company.id,
                    agency_id=agency.id,
                    product_id=product.id,
                    description="Ciment 50 kg",
                    quantity_ordered=2,
                    unit_price=5000,
                    subtotal=10000,
                )
            )
            order_out = SalesOrder(
                company_id=company.id,
                agency_id=agency.id,
                reference="COM-TEST-2",
                partner_id=partner.id,
                status="confirmed",
                fulfillment_mode="stock",
                amount_total=6000,
            )
            order_out.lines.append(
                SalesOrderLine(
                    company_id=company.id,
                    agency_id=agency.id,
                    product_id=product_out.id,
                    description="Fer 12",
                    quantity_ordered=1,
                    unit_price=6000,
                    subtotal=6000,
                )
            )
            session.add_all([order, order_out])
            await session.commit()
            order_id = order.id
            order_out_id = order_out.id

            set_current_company(company.id)
            set_current_agency(agency.id)

            # Réserve 2 sacs, puis livre le bon.
            reserved = await StockService(session).reserve_across_warehouses(
                product.id, 2, order_id=order_id
            )
            assert reserved == 2
            delivery = await DeliveryService(session).create_from_order(order_id)
            delivery_id = delivery.id
            delivered = await DeliveryService(session).update_status(
                delivery_id, DeliveryStatus.DELIVERED.value,
                credit_override=True,
            )
            assert delivered is not None
            assert delivered.stock_consumed_at is not None

            level = (
                await session.execute(
                    select(StockLevel).where(
                        StockLevel.product_id == product.id,
                        StockLevel.warehouse_id == warehouse.id,
                    )
                )
            ).scalar_one()
            assert float(level.quantity_on_hand) == 8
            assert float(level.quantity_reserved) == 0

            reservations = (
                await session.execute(
                    select(StockReservation).where(
                        StockReservation.order_id == order_id
                    )
                )
            ).scalars().all()
            assert reservations and all(r.status == "consumed" for r in reservations)

            movements = (
                await session.execute(
                    select(StockMovement).where(
                        StockMovement.reference_document == "delivery",
                        StockMovement.reference_id == delivery_id,
                    )
                )
            ).scalars().all()
            assert len(movements) == 1
            assert movements[0].movement_type == StockMovementType.OUTBOUND.value
            assert float(movements[0].quantity) == 2

            # Transition suivante : aucune seconde sortie.
            await DeliveryService(session).update_status(
                delivery_id, DeliveryStatus.COMPLETED.value,
                credit_override=True,
            )
            movements = (
                await session.execute(
                    select(StockMovement).where(
                        StockMovement.reference_document == "delivery",
                        StockMovement.reference_id == delivery_id,
                    )
                )
            ).scalars().all()
            assert len(movements) == 1

            # Remise en brouillon refusée après sortie de stock.
            try:
                await DeliveryService(session).back_to_draft(delivery_id)
            except ValueError as exc:
                assert "stock" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError(
                    "un BL livré avec sortie de stock ne doit pas redevenir brouillon"
                )

            # Retour total : le stock revient, puis la remise en brouillon devient
            # possible. Un second retour est refusé.
            returned = await DeliveryService(session).return_delivery(
                delivery_id, "Client absent"
            )
            assert returned.stock_returned_at is not None
            level = (
                await session.execute(
                    select(StockLevel).where(
                        StockLevel.product_id == product.id,
                        StockLevel.warehouse_id == warehouse.id,
                    )
                )
            ).scalar_one()
            assert float(level.quantity_on_hand) == 10
            return_movements = (
                await session.execute(
                    select(StockMovement).where(
                        StockMovement.reference_document == "delivery_return",
                        StockMovement.reference_id == delivery_id,
                    )
                )
            ).scalars().all()
            assert len(return_movements) == 1
            assert return_movements[0].movement_type == StockMovementType.RETURN.value

            try:
                await DeliveryService(session).return_delivery(delivery_id)
            except ValueError as exc:
                assert "déjà" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError("un second retour de stock doit être refusé")

            await DeliveryService(session).back_to_draft(delivery_id)

            # Le bon retourné peut repartir : la sortie de stock est rejouée.
            await DeliveryService(session).update_status(
                delivery_id, DeliveryStatus.PENDING.value
            )
            redelivered = await DeliveryService(session).update_status(
                delivery_id, DeliveryStatus.DELIVERED.value,
                credit_override=True,
            )
            assert redelivered.stock_consumed_at is not None
            level = (
                await session.execute(
                    select(StockLevel).where(
                        StockLevel.product_id == product_id,
                        StockLevel.warehouse_id == warehouse_id,
                    )
                )
            ).scalar_one()
            assert float(level.quantity_on_hand) == 8

            # Livraison sans stock : refus, statut inchangé.
            delivery_out = await DeliveryService(session).create_from_order(order_out_id)
            delivery_out_id = delivery_out.id
            try:
                await DeliveryService(session).update_status(
                    delivery_out_id, DeliveryStatus.DELIVERED.value,
                    credit_override=True,
                )
            except ValueError as exc:
                assert "stock insuffisant" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError("une livraison sans stock doit être refusée")
            refreshed = await session.get(DeliveryNote, delivery_out_id)
            assert refreshed is not None
            assert refreshed.status == DeliveryStatus.PENDING.value
            assert refreshed.stock_consumed_at is None
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()

