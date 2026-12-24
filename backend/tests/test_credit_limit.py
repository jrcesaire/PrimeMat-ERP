"""Plafond de crédit client (P1)."""

from __future__ import annotations

import asyncio

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.modules.crm.models.partner import Partner
from app.modules.crm.services.credit_service import CreditService
from app.modules.invoicing.models.invoice import Invoice
from app.modules.sales.models.order import SalesOrder

import app.main  # noqa: E402, F401


def test_plafond_credit_bloque_la_confirmation() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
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
            partner = Partner(
                company_id=company.id,
                name="Client Plafonné",
                role="client",
                entity_type="entreprise",
                credit_limit=1000,
            )
            session.add(partner)
            await session.flush()

            delivered = SalesOrder(
                company_id=company.id,
                reference="COM-ENC-1",
                partner_id=partner.id,
                status="delivered",
                amount_total=800,
            )
            new_order = SalesOrder(
                company_id=company.id,
                reference="COM-ENC-2",
                partner_id=partner.id,
                status="draft",
                amount_total=500,
            )
            session.add_all([delivered, new_order])
            await session.commit()

            service = CreditService(session)
            assert await service.outstanding(partner.id) == 800.0
            try:
                await service.assert_order_allowed(new_order)
            except ValueError as exc:
                assert "plafond" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError("une commande au-delà du plafond doit être refusée")

            new_order.amount_total = 100
            await service.assert_order_allowed(new_order)

            # Une facture hors commande entre aussi dans l'encours.
            invoice = Invoice(
                company_id=company.id,
                reference="FAC-ENC-1",
                partner_id=partner.id,
                status="posted",
                amount_total=300,
                amount_untaxed=300,
            )
            session.add(invoice)
            await session.commit()
            assert await service.outstanding(partner.id) == 1100.0
    finally:
        await engine.dispose()
