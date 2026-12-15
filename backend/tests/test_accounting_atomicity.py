"""Atomicité métier / comptabilité (C-05).

Un échec de comptabilisation doit annuler le statut métier : jamais de facture
« posted » ni de bulletin « done » sans écriture.
"""

from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.core.services.setting_service import _CACHE
from app.core.tenant import reset_tenant_context, set_current_company
from app.modules.accounting.services.posting_service import PostingService
from app.modules.crm.models.partner import Partner
from app.modules.invoicing.models.invoice import Invoice
from app.modules.invoicing.services.invoice_service import InvoiceService
from app.modules.payroll.models.period import PayrollPeriod, PayrollRun
from app.modules.payroll.models.payslip import Payslip, PayslipLine
from app.modules.payroll.services.payslip_service import PayslipService

import app.main  # noqa: E402, F401


async def _new_session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(
            lambda sync: Base.metadata.create_all(
                sync, tables=list(Base.metadata.sorted_tables)
            )
        )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, factory


def test_echec_comptable_laisse_la_facture_brouillon(monkeypatch) -> None:
    asyncio.run(_scenario_invoice(monkeypatch))


async def _scenario_invoice(monkeypatch) -> None:
    _CACHE.clear()
    engine, factory = await _new_session()
    try:
        async def boom(self, invoice):  # noqa: ANN001
            raise RuntimeError("panne comptable simulée")

        monkeypatch.setattr(PostingService, "post_invoice", boom)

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
                reference="FAC-ATOMIC-1",
                partner_id=partner.id,
                status="draft",
                invoice_date=date(2026, 12, 14),
                amount_total=100,
                amount_untaxed=100,
            )
            session.add(invoice)
            await session.commit()
            invoice_id = invoice.id
            set_current_company(company.id)

            try:
                await InvoiceService(session).post_invoice(invoice_id)
            except RuntimeError as exc:
                assert "panne" in str(exc)
            else:  # pragma: no cover
                raise AssertionError("l'échec comptable doit être propagé")

            refreshed = await session.get(Invoice, invoice_id)
            assert refreshed is not None
            assert refreshed.status == "draft", (
                "aucune facture ne doit rester confirmée sans écriture"
            )
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()


def test_echec_comptable_laisse_le_bulletin_a_valider(monkeypatch) -> None:
    asyncio.run(_scenario_payslip(monkeypatch))


async def _scenario_payslip(monkeypatch) -> None:
    _CACHE.clear()
    engine, factory = await _new_session()
    try:
        async def boom(self, payslip):  # noqa: ANN001
            raise RuntimeError("panne paie simulée")

        monkeypatch.setattr(PostingService, "post_payslip", boom)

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
            run = PayrollRun(
                company_id=company.id,
                period=period,
                reference="LPAIE-ATOMIC-1",
                state="validated",
            )
            session.add_all([period, run])
            await session.flush()
            payslip = Payslip(
                company_id=company.id,
                run_id=run.id,
                period_id=period.id,
                number="PAIE-ATOMIC-1",
                employee_id=1,
                date_from=date(2026, 12, 1),
                date_to=date(2026, 12, 31),
                state="verify",
                gross=600,
                total_deductions=100,
                net_wage=500,
                employer_cost=700,
            )
            payslip.lines.append(
                PayslipLine(
                    company_id=company.id,
                    code="BASE",
                    name="Salaire de base",
                    category_code="BASE",
                    total=600,
                )
            )
            session.add(payslip)
            await session.commit()
            payslip_id = payslip.id
            set_current_company(company.id)

            try:
                await PayslipService(session).validate(payslip_id)
            except RuntimeError as exc:
                assert "panne" in str(exc)
            else:  # pragma: no cover
                raise AssertionError("l'échec comptable doit être propagé")

            refreshed = await session.get(Payslip, payslip_id)
            assert refreshed is not None
            assert refreshed.state == "verify", (
                "aucun bulletin ne doit rester validé sans écriture"
            )
    finally:
        reset_tenant_context()
        _CACHE.clear()
        await engine.dispose()
