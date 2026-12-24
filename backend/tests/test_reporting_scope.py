"""Consolidation multi-établissements des rapports (D-04).

Deux niveaux vérifiés :

1. ``resolve_report_scope`` — décision pure : qui a le droit d'agréger, et
   comment une sélection explicite est bornée par les droits ;
2. ``AnalyticsService`` — l'agrégation couvre bien la sélection demandée même
   lorsque le contexte est celui d'un autre site (cas d'un profil groupe).
"""

from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Agency, Company
from app.core.tenant import (
    reset_tenant_context,
    set_current_agency,
    set_current_company,
)
from app.modules.finance.models.expense import Expense
from app.modules.invoicing.models.invoice import Invoice
from app.modules.payments.models.payment import Payment
from app.modules.reporting.api import resolve_report_scope
from app.modules.reporting.services.analytics import AnalyticsService
from app.modules.sales.models.order import SalesOrder, SalesOrderLine


def test_resolve_report_scope() -> None:
    # Sans portée groupe, aucune agrégation n'est possible.
    assert (
        resolve_report_scope(
            sees_all=False, allowed_ids=[1], include_all=True, requested=[1]
        )
        is None
    )
    # La demande explicite prime sur l'agrégation totale.
    assert resolve_report_scope(sees_all=True, allowed_ids=[1, 2], requested=[2]) == [2]
    # Une sélection hors droits est ignorée, jamais élargie.
    assert resolve_report_scope(
        sees_all=True, allowed_ids=[1, 2], requested=[2, 99]
    ) == [2]
    assert resolve_report_scope(sees_all=True, allowed_ids=[1, 2], requested=[99]) == []
    # `include_all` agrège tous les établissements autorisés.
    assert resolve_report_scope(
        sees_all=True, allowed_ids=[1, 2], include_all=True
    ) == [1, 2]
    # Sans demande, on reste sur le site actif (``None``).
    assert resolve_report_scope(sees_all=True, allowed_ids=[1, 2]) is None


def test_agregation_par_etablissement() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        tables = [
            Company.__table__,
            Agency.__table__,
            Expense.__table__,
            Payment.__table__,
            Invoice.__table__,
            SalesOrder.__table__,
            SalesOrderLine.__table__,
        ]
        async with engine.begin() as connection:
            await connection.run_sync(
                lambda sync: Base.metadata.create_all(sync, tables=tables)
            )

        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company = Company(name="GEA", code="GEA")
            session.add(company)
            await session.flush()
            hq = Agency(
                company_id=company.id,
                name="Siège",
                short_code="AZG",
                is_headquarters=True,
            )
            yop = Agency(company_id=company.id, name="Yopougon", short_code="YOP")
            session.add_all([hq, yop])
            await session.flush()

            session.add_all(
                [
                    Expense(
                        reference="DEP-1",
                        label="Ciment",
                        amount=100,
                        expense_date=date.today(),
                        company_id=company.id,
                        agency_id=hq.id,
                    ),
                    Expense(
                        reference="DEP-2",
                        label="Sable",
                        amount=50,
                        expense_date=date.today(),
                        company_id=company.id,
                        agency_id=yop.id,
                    ),
                    Payment(
                        reference="REC-1",
                        direction="in",
                        amount=30,
                        payment_date=date.today(),
                        company_id=company.id,
                        agency_id=hq.id,
                    ),
                    Payment(
                        reference="REC-2",
                        direction="in",
                        amount=20,
                        payment_date=date.today(),
                        company_id=company.id,
                        agency_id=yop.id,
                    ),
                ]
            )
            await session.commit()

            set_current_company(company.id)

            # 1) Lecture historique : le site actif seulement.
            set_current_agency(hq.id)
            site = await AnalyticsService(session).kpis()
            assert site["total_expenses"] == 100
            assert site["total_collected"] == 30

            # 2) Agrégation demandée depuis un site : les deux établissements.
            group = await AnalyticsService(session, [hq.id, yop.id]).kpis()
            assert group["total_expenses"] == 150
            assert group["total_collected"] == 50

            # 3) Sélection d'un seul site, différent du contexte courant.
            other = await AnalyticsService(session, [yop.id]).kpis()
            assert other["total_expenses"] == 50
            assert other["total_collected"] == 20

            # 4) Sélection vide : aucun élargissement implicite.
            empty = await AnalyticsService(session, []).kpis()
            assert empty["total_expenses"] == 0
            assert empty["total_collected"] == 0

            # 5) Détail par établissement, siège en premier.
            summary = await AnalyticsService(
                session, [hq.id, yop.id]
            ).agencies_summary()
            assert [row["short_code"] for row in summary] == ["AZG", "YOP"]
            assert summary[0]["expenses"] == 100 and summary[0]["collected"] == 30
            assert summary[1]["expenses"] == 50 and summary[1]["collected"] == 20
            assert summary[1]["invoice_count"] == 0

            # 6) Une sélection restreinte ne renvoie que les sites demandés.
            partial = await AnalyticsService(session, [yop.id]).agencies_summary()
            assert [row["short_code"] for row in partial] == ["YOP"]
    finally:
        reset_tenant_context()
        await engine.dispose()
