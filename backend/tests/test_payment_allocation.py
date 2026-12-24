"""Lettrage P0 — allocation créée, retirée et recréée avec le paiement."""

from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.core.services.setting_service import _CACHE
from app.core.tenant import reset_tenant_context, set_current_company
from app.modules.accounting.models.invoice_allocation import InvoiceAllocation
from app.modules.accounting.services.posting_service import PostingService
from app.modules.crm.models.partner import Partner
from app.modules.invoicing.models.invoice import Invoice
from app.modules.payments.schemas import PaymentCreate
from app.modules.payments.services.payment_service import PaymentService

import app.main  # noqa: E402, F401


def test_lettrage_suit_le_cycle_du_paiement(monkeypatch) -> None:
    asyncio.run(_scenario(monkeypatch))


async def _scenario(monkeypatch) -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(
                    sync, tables=list(Base.metadata.sorted_tables)
                )
            )

        async def no_posting(self, payment):  # noqa: ANN001
            return None

        monkeypatch.setattr(PostingService, "post_payment", no_posting)

        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company = Company(name="GEA", code="GEA")
            session.add(company)
            await session.flush()
            partner = Partner(
                company_id=company.id,
                name="Client Test",
                role="client",
                entity_type="entreprise",
            )
            session.add(partner)
            await session.flush()
            invoice = Invoice(
                company_id=company.id,
                reference="FAC-LETTRAGE-1",
                partner_id=partner.id,
                status="posted",
                invoice_date=date(2026, 12, 15),
                amount_total=100,
                amount_untaxed=100,
            )
            session.add(invoice)
            await session.commit()
            set_current_company(company.id)

            payment = await PaymentService(session).create_payment(
                PaymentCreate(
                    partner_id=partner.id,
                    invoice_id=invoice.id,
                    amount=40,
                    method="cash",
                    direction="in",
                )
            )
            allocation = (
                await session.execute(
                    select(InvoiceAllocation).where(
                        InvoiceAllocation.payment_id == payment.id
                    )
                )
            ).scalar_one()
            assert float(allocation.allocated_amount) == 40
            assert float(invoice.paid_amount) == 40

            await PaymentService(session).back_to_draft(payment.id)
            remaining = (
                await session.execute(
                    select(InvoiceAllocation).where(
                        InvoiceAllocation.payment_id == payment.id
                    )
                )
            ).scalar_one_or_none()
            assert remaining is None
            await session.refresh(invoice)
            assert float(invoice.paid_amount) == 0

            await PaymentService(session).confirm(payment.id)
            recreated = (
                await session.execute(
                    select(InvoiceAllocation).where(
                        InvoiceAllocation.payment_id == payment.id
                    )
                )
            ).scalar_one()
            assert float(recreated.allocated_amount) == 40

            await PaymentService(session).back_to_draft(payment.id)
            await PaymentService(session).delete_payment(payment.id)
            assert (
                await session.execute(
                    select(InvoiceAllocation).where(
                        InvoiceAllocation.payment_id == payment.id
                    )
                )
            ).scalar_one_or_none() is None
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
