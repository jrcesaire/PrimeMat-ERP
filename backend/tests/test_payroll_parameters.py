"""Paramétrage versionné de la paie — reproductibilité et absence de constantes.

Vérifie que les taux sont lus depuis le jeu actif, qu'une modification crée une
nouvelle version, et qu'un bulletin ancien reste calculé avec son jeu d'origine.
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
from app.modules.payroll.models.contract import PayrollContract
from app.modules.payroll.models.payslip import Payslip
from app.modules.payroll.schemas import ContractInline, EmployeeCreate
from app.modules.payroll.seed.payroll_ci import seed_payroll_ci
from app.modules.payroll.services.employee_service import EmployeeService
from app.modules.payroll.services.payslip_service import PayslipService
from app.modules.payroll.services.settings_service import PayrollSettingsService

import app.main  # noqa: E402, F401


def test_parameter_versioning_and_reproducibility() -> None:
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
            company = Company(name="GEA", code="GEA", currency_code="XOF")
            session.add(company)
            await session.commit()
            set_current_company(company.id)

            await seed_payroll_ci(session, company.id)
            await session.commit()

            employee = await EmployeeService(session).create(
                EmployeeCreate(
                    reference="E-P08",
                    first_name="Awa",
                    last_name="Koné",
                    marital_status="married",
                    dependents=0,
                    contract=ContractInline(structure_id=1, wage=1_800_000),
                ),
                company.id,
            )
            contract = (
                await session.execute(
                    select(PayrollContract).where(
                        PayrollContract.employee_id == employee.id
                    )
                )
            ).scalars().one()

            settings_service = PayrollSettingsService(session)
            first_settings = await settings_service.get(company.id)
            first_version = first_settings["_meta"]["version"]
            assert first_settings["cmu_rate_per_person"] == 1000

            # Le taux AT est une donnée : 5 % puis 2 %.
            await settings_service.update({"cnps_at_rate": 5}, company.id)
            settings_at_5 = await settings_service.get(company.id)
            assert settings_at_5["_meta"]["version"] == first_version + 1
            assert settings_at_5["cnps_at_rate"] == 5

            payslip_5 = await PayslipService(session).create_payslip(
                contract.id, date.today(), date.today()
            )
            await session.commit()
            computed_5 = await PayslipService(session).compute_sheet(payslip_5.id)
            lines_5 = {line.code: float(line.total) for line in computed_5.lines}
            assert lines_5["CNPS_AT_PAT"] == 3750.0  # 75 000 × 5 %
            assert lines_5["CMU_SAL"] == 500.0
            assert lines_5["CMU_PAT"] == 500.0

            await settings_service.update({"cnps_at_rate": 2}, company.id)
            settings_at_2 = await settings_service.get(company.id)
            assert settings_at_2["cnps_at_rate"] == 2

            payslip_2 = await PayslipService(session).create_payslip(
                contract.id, date.today(), date.today()
            )
            await session.commit()
            computed_2 = await PayslipService(session).compute_sheet(payslip_2.id)
            lines_2 = {line.code: float(line.total) for line in computed_2.lines}
            assert lines_2["CNPS_AT_PAT"] == 1500.0  # 75 000 × 2 %

            # Le premier bulletin conserve son jeu d'origine (5 %).
            recomputed_5 = await PayslipService(session).compute_sheet(payslip_5.id)
            lines_recomputed = {
                line.code: float(line.total) for line in recomputed_5.lines
            }
            assert lines_recomputed["CNPS_AT_PAT"] == 3750.0
            assert recomputed_5.parameter_set_id == payslip_5.parameter_set_id

            history = await settings_service.history(company.id)
            assert len(history) >= 3
            assert any(item["version"] == first_version for item in history)

            # Les valeurs restent modifiables sans code : CMU à 2 000 F.
            await settings_service.update(
                {
                    "cmu_rate_per_person": 2000,
                    "cmu_employer_share": 1000,
                    "cmu_employee_share": 1000,
                },
                company.id,
            )
            payslip_cmu = await PayslipService(session).create_payslip(
                contract.id, date.today(), date.today()
            )
            await session.commit()
            computed_cmu = await PayslipService(session).compute_sheet(payslip_cmu.id)
            lines_cmu = {line.code: float(line.total) for line in computed_cmu.lines}
            assert lines_cmu["CMU_SAL"] == 1000.0
            assert lines_cmu["CMU_PAT"] == 1000.0

            payslips = (
                await session.execute(select(Payslip).order_by(Payslip.id))
            ).scalars().all()
            assert all(p.parameter_set_id for p in payslips)
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()

