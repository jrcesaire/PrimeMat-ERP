"""Trésorerie P1 — un seul relevé ouvert et clôture contrôlée."""

from __future__ import annotations

import asyncio
from datetime import date, datetime

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.database import Base
from app.core.models.company import Company
from app.modules.finance.schemas.treasury import (
    BankStatementCreate,
    BankStatementLineCreate,
    TreasuryAccountCreate,
)
from app.modules.finance.services.treasury_service import TreasuryService

import app.main  # noqa: E402, F401


def test_releve_ouvert_unique_et_cloture_controlee() -> None:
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

            service = TreasuryService(session)
            account = await service.create_account(
                company.id,
                TreasuryAccountCreate(
                    code="BQ1", name="Banque", account_code="512"
                ),
            )
            statement = await service.create_statement(
                company.id,
                account.id,
                BankStatementCreate(
                    label="Relevé décembre",
                    statement_date=date(2026, 12, 15),
                    opening_balance=1000,
                    closing_balance=1500,
                ),
            )

            try:
                await service.create_statement(
                    company.id,
                    account.id,
                    BankStatementCreate(
                        label="Doublon",
                        statement_date=date(2026, 12, 16),
                    ),
                )
            except ValueError as exc:
                assert "deja" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError("un second relevé ouvert doit être refusé")

            line = await service.add_line(
                company.id,
                statement.id,
                BankStatementLineCreate(
                    line_date=date(2026, 12, 15),
                    label="Virement client",
                    amount=500,
                ),
            )
            try:
                await service.close_statement(company.id, statement.id)
            except ValueError as exc:
                assert "non rapprochee" in str(exc)
            else:  # pragma: no cover
                raise AssertionError("un relevé avec ligne non rapprochée doit être refusé")

            # Rapprochement simulé : la clôture passe si le solde est justifié.
            line.entry_line_id = 1
            line.reconciled_at = datetime.utcnow()
            await session.commit()
            closed = await service.close_statement(company.id, statement.id)
            assert closed.status == "closed"

            # Un nouveau relevé est possible après clôture ; son solde est contrôlé.
            second = await service.create_statement(
                company.id,
                account.id,
                BankStatementCreate(
                    label="Relevé janvier",
                    statement_date=date(2026, 12, 16),
                    opening_balance=1500,
                    closing_balance=1400,
                ),
            )
            second_line = await service.add_line(
                company.id,
                second.id,
                BankStatementLineCreate(
                    line_date=date(2026, 12, 16),
                    label="Frais bancaires",
                    amount=-100,
                ),
            )
            second_line.entry_line_id = 2
            await session.commit()
            await service.close_statement(company.id, second.id)

            third = await service.create_statement(
                company.id,
                account.id,
                BankStatementCreate(
                    label="Relevé février",
                    statement_date=date(2026, 12, 17),
                    opening_balance=1400,
                    closing_balance=9999,
                ),
            )
            third_line = await service.add_line(
                company.id,
                third.id,
                BankStatementLineCreate(
                    line_date=date(2026, 12, 17),
                    label="Encaissement",
                    amount=100,
                ),
            )
            third_line.entry_line_id = 3
            await session.commit()
            try:
                await service.close_statement(company.id, third.id)
            except ValueError as exc:
                assert "solde" in str(exc).lower()
            else:  # pragma: no cover
                raise AssertionError("un solde de clôture incohérent doit être refusé")
    finally:
        await engine.dispose()
