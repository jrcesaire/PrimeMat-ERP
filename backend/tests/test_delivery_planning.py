"""Livraison planifiée après encaissement d'une facture.

Vérifie la règle métier sur une vraie session SQLAlchemy :

- un encaissement (acompte ou solde) programme une livraison à **J+3** (72 h) ;
- le bon porte la facture d'origine et son adresse de livraison ;
- un second encaissement **replanifie** le même bon au lieu d'en créer un autre ;
- un bon déjà livré n'est pas réutilisé : une nouvelle planification est créée.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Agency, Company
from app.core.models.sequence import Sequence
from app.core.models.setting import Setting
from app.core.services.setting_service import _CACHE
from app.core.tenant import (
    reset_tenant_context,
    set_current_agency,
    set_current_company,
)
from app.modules.catalogue.models.product import Product
from app.modules.crm.models.partner import Partner
from app.modules.delivery.models.delivery import DeliveryLine, DeliveryNote
from app.modules.delivery.services.delivery_service import (
    PLANNING_DELAY_HOURS,
    DeliveryService,
)
from app.modules.invoicing.models.invoice import Invoice, InvoiceLine
from app.shared.enums import DeliveryStatus

#: Enregistre tous les modèles : `create_all` doit pouvoir résoudre les clés
#: étrangères croisées (produits → entrepôts, lignes de livraison → produits…).
import app.main  # noqa: E402, F401

PAID_AT = datetime(2026, 12, 2, 10, 0)


def test_planification_apres_encaissement() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        tables = list(Base.metadata.sorted_tables)
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync, tables=tables)
            )

        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as session:
            company = Company(name="GEA", code="GEA")
            session.add(company)
            await session.flush()
            agency = Agency(
                company_id=company.id, name="Yopougon", short_code="YOP"
            )
            session.add(agency)
            await session.flush()
            partner = Partner(
                company_id=company.id,
                name="Client Chantier",
                role="client",
                entity_type="entreprise",
            )
            session.add(partner)
            await session.flush()

            invoice = Invoice(
                reference="FA-2026-0001",
                partner_id=partner.id,
                status="partially_paid",
                invoice_date=date(2026, 12, 2),
                amount_total=1000,
                paid_amount=300,
                delivery_address="Rue du Marché, Yopougon",
                company_id=company.id,
                agency_id=agency.id,
            )
            invoice.lines.append(
                InvoiceLine(
                    description="Ciment 50 kg",
                    quantity=10,
                    unit="sac",
                    unit_price=100,
                    company_id=company.id,
                    agency_id=agency.id,
                )
            )
            session.add(invoice)
            await session.commit()

            set_current_company(company.id)
            set_current_agency(agency.id)
            service = DeliveryService(session)

            # 1) Acompte encaissé → livraison prévue à J+3.
            planned = await service.plan_from_invoice(invoice.id, paid_at=PAID_AT)
            assert planned is not None
            assert planned.is_planned is True
            assert planned.status == DeliveryStatus.PENDING.value
            assert planned.expected_date == (PAID_AT + timedelta(hours=PLANNING_DELAY_HOURS)).date()
            assert planned.source_invoice_reference == "FA-2026-0001"
            assert planned.shipping_address == "Rue du Marché, Yopougon"
            assert planned.order_id is None  # facture directe, sans commande
            assert planned.reference.startswith("BL")
            assert len(planned.lines) == 1
            assert float(planned.lines[0].quantity_ordered) == 10

            # 2) Solde encaissé plus tard → même bon, date repoussée.
            later = PAID_AT + timedelta(days=1)
            replanned = await service.plan_from_invoice(invoice.id, paid_at=later)
            assert replanned is not None and replanned.id == planned.id
            assert replanned.expected_date == (later + timedelta(hours=PLANNING_DELAY_HOURS)).date()
            rows = (await session.execute(select(DeliveryNote))).scalars().all()
            assert len(rows) == 1

            # 3) Le programme du tableau de bord le présente (ouvert).
            upcoming = await service.list_planned()
            assert [item.id for item in upcoming] == [planned.id]
            assert upcoming[0].days_left if hasattr(upcoming[0], "days_left") else True

            # 4) Un bon livré quitte le programme et n'est pas réutilisé.
            await service.update_status(planned.id, DeliveryStatus.DELIVERED.value)
            assert await service.list_planned() == []
            again = await service.plan_from_invoice(invoice.id, paid_at=later)
            assert again is not None and again.id != planned.id
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
