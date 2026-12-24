"""Listes de paie : lot rattaché à sa période, salarié nommé sur le bulletin.

L'écran « Périodes & lots » ne connaissait un lot que juste après l'avoir
généré : au rechargement, son état et les actions « Valider » / « Payer »
disparaissaient. La liste des périodes doit donc renvoyer un résumé du lot.
"""

from __future__ import annotations

import asyncio
from datetime import date

from fastapi import Response
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.core.services.setting_service import _CACHE
from app.core.tenant import reset_tenant_context, set_current_company
from app.modules.payroll.api.payslips import list_payslips
from app.modules.payroll.api.periods import list_periods
from app.modules.payroll.models.employee import Employee
from app.modules.payroll.models.payslip import Payslip
from app.modules.payroll.models.period import PayrollPeriod, PayrollRun

import app.main  # noqa: E402, F401


def test_periodes_avec_lot_et_bulletins_nommes() -> None:
    asyncio.run(_scenario())


async def _scenario() -> None:
    _CACHE.clear()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
        async with factory() as session:
            company = Company(name="GEA", code="GEA")
            session.add(company)
            await session.flush()
            november, december = (
                PayrollPeriod(
                    company_id=company.id,
                    name=name,
                    date_start=date(2026, month, 1),
                    date_end=date(2026, month, 30),
                )
                for name, month in (("Novembre", 11), ("Décembre", 12))
            )
            employee = Employee(
                company_id=company.id,
                reference="MAT-1",
                first_name="Awa",
                last_name="TRAORÉ",
                status="active",
            )
            session.add_all([november, december, employee])
            await session.flush()
            run = PayrollRun(
                company_id=company.id,
                period_id=november.id,
                reference="LPAIE-1",
                state="validated",
            )
            session.add(run)
            await session.flush()
            for index, net in enumerate((500, 700)):
                session.add(
                    Payslip(
                        company_id=company.id,
                        run_id=run.id,
                        period_id=november.id,
                        employee_id=employee.id,
                        number=f"P-{index}",
                        date_from=november.date_start,
                        date_to=november.date_end,
                        state="done",
                        gross=net,
                        total_deductions=0,
                        net_wage=net,
                        employer_cost=net,
                    )
                )
            await session.commit()
            set_current_company(company.id)

            first, second = await list_periods(session=session, _=None)
            assert first.name == "Décembre" and first.run is None
            assert second.run is not None
            assert (second.run.id, second.run.reference, second.run.state) == (
                run.id,
                "LPAIE-1",
                "validated",
            )
            assert second.run.payslip_count == 2
            assert second.run.total_net == 1200

            rows = await list_payslips(
                session=session, response=Response(), skip=0, limit=100,
                run_id=None, employee_id=None, sort=None, order="desc", _=None,
            )
            assert [row.employee_name for row in rows] == ["Awa TRAORÉ"] * 2
    finally:
        reset_tenant_context()
        await engine.dispose()
