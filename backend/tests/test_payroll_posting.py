"""Unicité des lots de paie (P-01) et comptabilisation du paiement (C-02).

Vérifie qu'une période ne peut produire qu'un lot, et que le paiement du lot
génère l'écriture D 422 / C 521 pour le net des bulletins payés.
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
from app.modules.payroll.models.period import PayrollPeriod, PayrollRun
from app.modules.payroll.models.payslip import Payslip
from app.modules.payroll.services.payslip_service import PayslipService

import app.main  # noqa: E402, F401


def test_lot_unique_et_paiement_comptabilise() -> None:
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
            period = PayrollPeriod(
                company_id=company.id,
                name="Décembre 2026",
                date_start=date(2026, 12, 1),
                date_end=date(2026, 12, 31),
            )
            session.add(period)
            await session.commit()

            set_current_company(company.id)
            service = PayslipService(session)

            run = await service.generate_run(period.id)
            assert run.state == "draft"

            # Deuxième génération : refusée, pas de doublon.
            try:
                await service.generate_run(period.id)
            except ValueError as exc:
                assert "lot" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError("un second lot pour la même période doit être refusé")

            rows = (
                await session.execute(
                    select(PayrollRun).where(PayrollRun.period_id == period.id)
                )
            ).scalars().all()
            assert len(rows) == 1

            # Un bulletin net de 500, puis paiement du lot.
            payslip = Payslip(
                run_id=run.id,
                period_id=period.id,
                number="PAIE-TEST-1",
                employee_id=1,
                date_from=period.date_start,
                date_to=period.date_end,
                state="done",
                gross=600,
                total_deductions=100,
                net_wage=500,
                employer_cost=700,
                company_id=company.id,
            )
            session.add(payslip)
            run.state = "validated"
            await session.commit()

            paid = await service.pay(run.id)
            assert paid.state == "paid"

            refreshed = await session.get(Payslip, payslip.id)
            assert refreshed is not None
            assert refreshed.state == "paid"

            entry = (
                await session.execute(
                    select(JournalEntry).where(
                        JournalEntry.source_type == "payroll_payment",
                        JournalEntry.source_id == run.id,
                    )
                )
            ).scalar_one()
            assert float(entry.total_debit) == 500
            assert {(l.account_code, float(l.debit), float(l.credit)) for l in entry.lines} == {
                ("422000", 500.0, 0.0),
                ("521000", 0.0, 500.0),
            }
            assert paid.entry_id == entry.id

            # Un lot payé ne peut pas repasser en validation (retour arrière
            # interdit, sous peine de permettre un second paiement).
            try:
                await service.validate_run(run.id)
            except ValueError as exc:
                assert "payé" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError("un lot payé ne doit pas être revalidé")
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
