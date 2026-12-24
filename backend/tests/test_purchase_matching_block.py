"""Lot 4 — le rapprochement achat doit bloquer la comptabilisation.

Une facture fournisseur liée à un BC non conforme ne doit pas passer ``posted``.
"""

from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.core.services.setting_service import _CACHE
from app.core.tenant import reset_tenant_context, set_current_company
from app.modules.crm.models.partner import Partner
from app.modules.purchases.models import PurchaseOrder, SupplierInvoice
from app.modules.purchases.schemas import (
    SupplierInvoiceCreate,
    SupplierInvoiceLineCreate,
)
from app.modules.purchases.services.supplier_invoice_service import (
    SupplierInvoiceService,
)

import app.main  # noqa: E402, F401


def test_post_refuses_invoice_without_valid_matching() -> None:
    asyncio.run(_post_scenario())


async def _post_scenario() -> None:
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
            supplier = Partner(
                company_id=company.id,
                name="Fournisseur",
                role="supplier",
                entity_type="entreprise",
            )
            session.add(supplier)
            await session.flush()
            set_current_company(company.id)

            invoice = SupplierInvoice(
                company_id=company.id,
                reference="FAF-MATCH-1",
                supplier_id=supplier.id,
                order_id=999999,
                status="draft",
                invoice_date=date(2026, 12, 15),
                amount_untaxed=1000,
                tax_amount=0,
                amount_total=1000,
            )
            session.add(invoice)
            await session.commit()
            invoice_id = invoice.id

            service = SupplierInvoiceService(session)
            try:
                await service.post(invoice_id)
            except ValueError as exc:
                assert "rapprochement" in str(exc)
            else:
                raise AssertionError("La facture non conforme doit être refusée.")

            await session.rollback()
            refreshed = await session.get(SupplierInvoice, invoice_id)
            assert refreshed is not None
            assert refreshed.status == "draft"
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()


def test_create_invoice_refuses_supplier_order_mismatch() -> None:
    asyncio.run(_create_scenario())


async def _create_scenario() -> None:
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
            supplier_a = Partner(
                company_id=company.id,
                name="Fournisseur A",
                role="supplier",
                entity_type="entreprise",
            )
            supplier_b = Partner(
                company_id=company.id,
                name="Fournisseur B",
                role="supplier",
                entity_type="entreprise",
            )
            session.add_all([supplier_a, supplier_b])
            await session.flush()
            order = PurchaseOrder(
                company_id=company.id,
                number="BC-MATCH-1",
                supplier_id=supplier_b.id,
                status="confirmed",
                order_date=date(2026, 12, 15),
            )
            session.add(order)
            await session.commit()
            set_current_company(company.id)

            data = SupplierInvoiceCreate(
                supplier_id=supplier_a.id,
                order_id=order.id,
                lines=[
                    SupplierInvoiceLineCreate(
                        description="Ciment", quantity=1, unit_price=1000
                    )
                ],
            )
            try:
                await SupplierInvoiceService(session).create_invoice(
                    data, company.id
                )
            except ValueError as exc:
                assert "fournisseur" in str(exc)
            else:
                raise AssertionError("Le BC d'un autre fournisseur doit être refusé.")
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
