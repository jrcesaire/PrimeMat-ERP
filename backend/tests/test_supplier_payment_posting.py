"""Règlements fournisseurs successifs et écritures distinctes (C-01).

Deux acomptes sur une même facture doivent produire deux écritures
``D 401 / C 521``, et non une seule écriture écrasée par l'idempotence.
"""

from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.core.services.setting_service import _CACHE
from app.core.tenant import reset_tenant_context, set_current_company
from app.modules.accounting.models.journal_entry import JournalEntry
from app.modules.crm.models.partner import Partner
from app.modules.purchases.models import SupplierInvoice, SupplierPayment
from app.modules.purchases.api.routes_invoices import pay_invoice
from app.modules.purchases.schemas import SupplierInvoicePay, SupplierInvoiceRead
from app.modules.purchases.services.supplier_invoice_service import (
    SupplierInvoiceService,
)

import app.main  # noqa: E402, F401


def test_deux_reglements_produisent_deux_ecritures() -> None:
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
            supplier = Partner(
                company_id=company.id,
                name="Fournisseur Ciment",
                role="supplier",
                entity_type="entreprise",
            )
            session.add(supplier)
            await session.flush()
            invoice = SupplierInvoice(
                company_id=company.id,
                reference="FAF-TEST-1",
                supplier_id=supplier.id,
                status="posted",
                invoice_date=date(2026, 12, 1),
                amount_untaxed=1000,
                tax_amount=0,
                amount_total=1000,
            )
            session.add(invoice)
            await session.commit()

            set_current_company(company.id)
            service = SupplierInvoiceService(session)
            await service.pay(invoice.id, 300, date(2026, 12, 5))
            await service.pay(invoice.id, 300, date(2026, 12, 10))

            refreshed = await session.get(SupplierInvoice, invoice.id)
            assert refreshed is not None
            assert float(refreshed.paid_amount) == 600
            assert float(refreshed.amount_due) == 400

            payments = (
                await session.execute(
                    select(SupplierPayment)
                    .where(SupplierPayment.supplier_invoice_id == invoice.id)
                    .order_by(SupplierPayment.id)
                )
            ).scalars().all()
            assert len(payments) == 2
            assert [float(p.amount) for p in payments] == [300.0, 300.0]

            entries = (
                await session.execute(
                    select(JournalEntry)
                    .where(JournalEntry.source_type == "supplier_disbursement")
                    .order_by(JournalEntry.id)
                )
            ).scalars().all()
            assert len(entries) == 2
            assert [float(e.total_debit) for e in entries] == [300.0, 300.0]
            for entry in entries:
                accounts = {line.account_code for line in entry.lines}
                assert accounts == {"401000", "521000"}

            await session.refresh(refreshed, ["payments"])
            payload = SupplierInvoiceRead.model_validate(refreshed)
            assert len(payload.payments) == 2
            assert [float(p.amount) for p in payload.payments] == [300.0, 300.0]

            # API : un règlement en espèces doit débiter la caisse (531), pas
            # la banque (521). Le mode transmis par le client ne doit pas être
            # ignoré par la route.
            cash_invoice = SupplierInvoice(
                company_id=company.id,
                reference="FAF-TEST-CASH",
                supplier_id=supplier.id,
                status="posted",
                invoice_date=date(2026, 12, 11),
                amount_untaxed=50,
                tax_amount=0,
                amount_total=50,
            )
            session.add(cash_invoice)
            await session.commit()

            class _User:
                id = 1
                company_id = company.id

            await pay_invoice(
                cash_invoice.id,
                SupplierInvoicePay(amount=50, method="cash"),
                session,
                _User(),
                None,
            )
            cash_payment = (
                await session.execute(
                    select(SupplierPayment).where(
                        SupplierPayment.supplier_invoice_id == cash_invoice.id
                    )
                )
            ).scalar_one()
            assert cash_payment.treasury == "cash"
            cash_entry = (
                await session.execute(
                    select(JournalEntry).where(
                        JournalEntry.source_type == "supplier_disbursement",
                        JournalEntry.source_id == cash_payment.id,
                    )
                )
            ).scalar_one()
            assert {line.account_code for line in cash_entry.lines} == {
                "401000",
                "571000",
            }
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
