"""Retours partiels de BL et avoirs clients (TVA / revenus / solde)."""

from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Agency, Company
from app.core.services.setting_service import _CACHE
from app.core.tenant import reset_tenant_context, set_current_agency, set_current_company
from app.modules.accounting.models.credit_note import CreditNote
from app.modules.accounting.models.journal_entry import JournalEntry
from app.modules.catalogue.models.product import Product
from app.modules.crm.models.partner import Partner
from app.modules.delivery.models.delivery import DeliveryReturn
from app.modules.delivery.schemas import DeliveryRead
from app.modules.delivery.services.delivery_service import DeliveryService
from app.modules.invoicing.models.invoice import Invoice, InvoiceLine
from app.modules.sales.models.order import SalesOrder, SalesOrderLine
from app.modules.stock.models.inventory import StockLevel, Warehouse
from app.shared.enums import DeliveryStatus

import app.main  # noqa: E402, F401


def test_retour_partiel_genere_avoir_et_solde_la_facture() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync)
            )

        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company = Company(name="GEA", code="GEA")
            session.add(company)
            await session.flush()
            agency = Agency(company_id=company.id, name="Yopougon", short_code="YOP")
            partner = Partner(
                company_id=company.id,
                name="Client Retour",
                role="client",
                entity_type="entreprise",
            )
            warehouse = Warehouse(company_id=company.id, name="Dépôt", code="DEP")
            product = Product(
                company_id=company.id,
                reference="CIM-RET",
                name="Ciment retour",
                sale_mode="unit",
                selling_price=1000,
            )
            session.add_all([agency, partner, warehouse, product])
            await session.flush()
            product_id = product.id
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
                reference="COM-RET-1",
                partner_id=partner.id,
                status="confirmed",
                fulfillment_mode="stock",
                amount_untaxed=4000,
                tax_amount=720,
                amount_total=4720,
            )
            order.lines.append(
                SalesOrderLine(
                    company_id=company.id,
                    agency_id=agency.id,
                    product_id=product.id,
                    description="Ciment retour",
                    quantity_ordered=4,
                    unit_price=1000,
                    subtotal=4000,
                )
            )
            invoice = Invoice(
                company_id=company.id,
                agency_id=agency.id,
                reference="FAC-RET-1",
                order_id=order.id,
                partner_id=partner.id,
                status="posted",
                invoice_date=date.today(),
                amount_untaxed=4000,
                tax_percent=18,
                tax_amount=720,
                amount_total=4720,
            )
            invoice.lines.append(
                InvoiceLine(
                    company_id=company.id,
                    agency_id=agency.id,
                    product_id=product.id,
                    description="Ciment retour",
                    quantity=4,
                    unit_price=1000,
                    subtotal=4000,
                )
            )
            session.add_all([order, invoice])
            await session.commit()
            order_id = order.id
            invoice_id = invoice.id

            set_current_company(company.id)
            set_current_agency(agency.id)
            delivery = await DeliveryService(session).create_from_order(order_id)
            delivery.source_invoice_id = invoice_id
            delivery.source_invoice_reference = "FAC-RET-1"
            await session.commit()
            delivery_id = delivery.id
            line_id = delivery.lines[0].id
            assert line_id is not None

            delivered = await DeliveryService(session).update_status(
                delivery_id, DeliveryStatus.DELIVERED.value,
                credit_override=True,
            )
            assert delivered is not None
            assert delivered.stock_consumed_at is not None

            # Premier retour : 1 sur 4, avoir 1 000 + 180 de TVA.
            partial = await DeliveryService(session).return_delivery(
                delivery_id,
                "Casse partielle",
                line_quantities={line_id: 1},
            )
            assert float(partial.lines[0].quantity_returned) == 1
            assert partial.stock_returned_at is None
            first_return = (
                await session.execute(
                    select(DeliveryReturn)
                    .where(DeliveryReturn.delivery_id == delivery_id)
                    .order_by(DeliveryReturn.id)
                )
            ).scalars().first()
            assert first_return is not None
            assert float(first_return.amount_untaxed) == 1000
            assert float(first_return.tax_amount) == 180
            assert float(first_return.amount_total) == 1180
            level = (
                await session.execute(
                    select(StockLevel).where(
                        StockLevel.product_id == product_id,
                        StockLevel.warehouse_id == warehouse_id,
                    )
                )
            ).scalar_one()
            assert float(level.quantity_on_hand) == 7
            first_note = await session.get(CreditNote, first_return.credit_note_id)
            assert first_note is not None
            assert first_note.status == "applied"
            refreshed_invoice = await session.get(Invoice, invoice_id)
            assert refreshed_invoice is not None
            assert float(refreshed_invoice.paid_amount) == 1180

            # Second retour : le reliquat (3), avoir 3 000 + 540, facture soldée.
            total = await DeliveryService(session).return_delivery(
                delivery_id,
                "Retour du reliquat",
                line_quantities={line_id: 3},
            )
            assert float(total.lines[0].quantity_returned) == 4
            assert total.stock_returned_at is not None
            level = (
                await session.execute(
                    select(StockLevel).where(
                        StockLevel.product_id == product_id,
                        StockLevel.warehouse_id == warehouse_id,
                    )
                )
            ).scalar_one()
            assert float(level.quantity_on_hand) == 10
            refreshed_invoice = await session.get(Invoice, invoice_id)
            assert refreshed_invoice is not None
            assert float(refreshed_invoice.paid_amount) == 4720
            assert refreshed_invoice.status == "paid"

            returns = (
                await session.execute(
                    select(DeliveryReturn).where(
                        DeliveryReturn.delivery_id == delivery_id
                    )
                )
            ).scalars().all()
            assert len(returns) == 2
            payload = DeliveryRead.model_validate(total)
            assert len(payload.returns) == 2
            assert payload.returns[0].credit_note_reference is not None
            assert float(payload.lines[0].quantity_returned) == 4

            try:
                await DeliveryService(session).back_to_draft(delivery_id)
            except ValueError as exc:
                assert "avoir" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError(
                    "un BL avec avoir ne doit pas être réutilisé"
                )
            entries = (
                await session.execute(
                    select(JournalEntry)
                    .where(JournalEntry.source_type == "credit_note")
                    .order_by(JournalEntry.id)
                )
            ).scalars().all()
            assert len(entries) == 2
            assert all(
                float(entry.total_debit) == float(entry.total_credit)
                and float(entry.total_debit) > 0
                for entry in entries
            )
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()

